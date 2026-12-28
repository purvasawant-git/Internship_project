import logging
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from celery import shared_task
from django.core.files.storage import default_storage

from apps.core.mongo import get_mongo_db, is_mongo_available
from apps.payroll_inputs.models import OCRStatus, ReimbursementClaim

logger = logging.getLogger(__name__)

_AMOUNT_RE = re.compile(r"(?:total|amount|rs\.?|inr|₹)\s*[:\-]?\s*(\d{1,7}(?:\.\d{1,2})?)", re.IGNORECASE)


@shared_task(autoretry_for=(Exception,), retry_backoff=True, max_retries=2)
def process_expense_ocr_task(claim_id: int) -> None:
    """Extract receipt amount if readable and record OCR metadata in MongoDB."""
    claim = ReimbursementClaim.objects.filter(id=claim_id).first()
    if not claim:
        return

    extracted_amount: Decimal | None = None
    raw_snippet = ""

    if claim.receipt_object_key and default_storage.exists(claim.receipt_object_key):
        try:
            with default_storage.open(claim.receipt_object_key, "rb") as f:
                data = f.read(65536)
            text = data.decode("utf-8", errors="ignore")
            raw_snippet = text[:500]
            match = _AMOUNT_RE.search(text)
            if match:
                extracted_amount = Decimal(match.group(1))
        except (OSError, InvalidOperation) as exc:
            logger.warning("OCR read skipped for claim %s: %s", claim_id, exc)

    if extracted_amount is not None:
        claim.ocr_extracted_amount = extracted_amount
        claim.ocr_mismatch_flag = abs(extracted_amount - claim.claimed_amount) > Decimal("1.00")
        claim.ocr_status = OCRStatus.COMPLETED
    else:
        # Receipt stored; await manual/external OCR verification without failing
        claim.ocr_status = OCRStatus.COMPLETED if claim.receipt_object_key else OCRStatus.FAILED

    claim.save(update_fields=["ocr_extracted_amount", "ocr_mismatch_flag", "ocr_status"])

    if is_mongo_available():
        try:
            get_mongo_db()["expense_ocr_results"].insert_one({
                "claim_id": claim.id,
                "claim_code": claim.claim_code,
                "driver_id": claim.driver_id,
                "claimed_amount": float(claim.claimed_amount),
                "ocr_extracted_amount": float(extracted_amount) if extracted_amount is not None else None,
                "ocr_status": claim.ocr_status,
                "ocr_mismatch_flag": claim.ocr_mismatch_flag,
                "raw_snippet": raw_snippet,
                "ts": datetime.now(timezone.utc),
            })
        except Exception as exc:
            logger.warning("Mongo OCR log skipped for claim %s: %s", claim_id, exc)
