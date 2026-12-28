import hashlib
import os
import uuid
from decimal import Decimal, InvalidOperation
from django.conf import settings
from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import DriverJWTAuthentication
from apps.core.scoping import parse_iso_date
from apps.drivers.models import Driver
from apps.payroll_inputs.models import ClaimStatus, ExpenseType, OCRStatus, ReimbursementClaim
from apps.payroll_inputs.tasks import process_expense_ocr_task
from apps.shifts.models import ShiftPunch


def _normalize_expense_type(raw: str | None) -> str:
    val = (raw or "OTHER").strip().upper()
    if val in (ExpenseType.FUEL, ExpenseType.TOLL, ExpenseType.PARKING, ExpenseType.OTHER):
        return val
    if val == "OTHERS":
        return ExpenseType.OTHER
    return ExpenseType.OTHER


def _serialize_claim(claim: ReimbursementClaim) -> dict:
    return {
        "id": claim.id,
        "claim_code": claim.claim_code,
        "expense_type": claim.expense_type,
        "bill_date": claim.bill_date.isoformat(),
        "description": claim.description or "",
        "claimed_amount": float(claim.claimed_amount),
        "approved_amount": float(claim.approved_amount) if claim.approved_amount is not None else None,
        "status": claim.status,
        "receipt_object_key": claim.receipt_object_key,
        "payout_pay_month": claim.payout_pay_month,
    }


def _dispatch_ocr(claim_id: int) -> None:
    try:
        process_expense_ocr_task.delay(claim_id)
    except Exception:
        pass


class DriverExpenseListCreateView(APIView):
    """GET/POST /v1/driver/expenses — driver reimbursement claims with optional receipt upload."""

    authentication_classes = [DriverJWTAuthentication]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        driver = request.user.driver_profile
        claims = ReimbursementClaim.objects.filter(driver=driver).order_by("-bill_date", "-id")[:100]
        return Response([_serialize_claim(c) for c in claims])

    def post(self, request):
        driver = request.user.driver_profile

        bill_date = parse_iso_date(request.data.get("bill_date"))
        if not bill_date:
            return Response({"detail": "Valid bill_date (YYYY-MM-DD) is required."}, status=status.HTTP_400_BAD_REQUEST)

        raw_amount = request.data.get("claimed_amount") or request.data.get("amount")
        try:
            amount = Decimal(str(raw_amount))
            if amount <= 0:
                raise InvalidOperation()
        except (InvalidOperation, TypeError, ValueError):
            return Response({"detail": "claimed_amount must be a positive number."}, status=status.HTTP_400_BAD_REQUEST)

        expense_type = _normalize_expense_type(request.data.get("expense_type") or request.data.get("category"))
        description = (request.data.get("description") or "").strip()[:255] or None
        receipt_file = request.FILES.get("receipt")
        receipt_key = None
        image_sha256 = None

        if receipt_file is not None:
            hasher = hashlib.sha256()
            for chunk in receipt_file.chunks():
                hasher.update(chunk)
            image_sha256 = hasher.hexdigest()

            if ReimbursementClaim.objects.filter(image_sha256=image_sha256).exists():
                return Response(
                    {"detail": "This receipt has already been submitted."},
                    status=status.HTTP_409_CONFLICT,
                )

            ext = os.path.splitext(receipt_file.name or "")[1][:10] or ".bin"
            rel_path = f"receipts/{driver.id}/{uuid.uuid4().hex}{ext}"
            receipt_file.seek(0)
            receipt_key = default_storage.save(rel_path, receipt_file)
        elif request.data.get("receipt_name"):
            receipt_key = str(request.data.get("receipt_name"))[:255]

        shift = ShiftPunch.objects.filter(driver=driver, business_date=bill_date).order_by("-shift_no").first()
        claim_code = f"CLM-{bill_date.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        pay_month = bill_date.year * 100 + bill_date.month

        try:
            claim = ReimbursementClaim.objects.create(
                claim_code=claim_code,
                driver=driver,
                shift=shift,
                expense_type=expense_type,
                bill_date=bill_date,
                description=description,
                claimed_amount=amount,
                ocr_status=OCRStatus.PENDING,
                receipt_object_key=receipt_key,
                image_sha256=image_sha256,
                payout_pay_month=pay_month,
                status=ClaimStatus.PENDING,
            )
            transaction.on_commit(lambda cid=claim.id: _dispatch_ocr(cid))
        except IntegrityError:
            if receipt_key and default_storage.exists(receipt_key):
                default_storage.delete(receipt_key)
            return Response(
                {"detail": "Duplicate claim or receipt detected."},
                status=status.HTTP_409_CONFLICT,
            )

        return Response(_serialize_claim(claim), status=status.HTTP_201_CREATED)
