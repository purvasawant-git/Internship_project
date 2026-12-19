from datetime import date
from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Branch
from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, get_allowed_branches, has_perm, is_branch_allowed, is_category_allowed, is_super_admin
from apps.core.mongo import get_mongo_db, is_mongo_available, upsert_versioned_rule
from apps.core.scoping import apply_branch_and_category_scope, parse_iso_date
from apps.drivers.models import Driver
from apps.payroll_inputs.models import (
    AllowanceType,
    DriverLoan,
    DriverSalaryPackage,
    FinalSettlement,
    HoldStatus,
    InstallmentStatus,
    LoanRepaymentSchedule,
    LoanStatus,
    PayrollArrear,
    PayrollGroup,
    ReimbursementClaim,
    SalaryHold,
    TaxRegimeRule,
    TaxRegimeSettings,
)
from apps.payroll_inputs.services import generate_loan_schedule


class PayrollGroupListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = apply_branch_and_category_scope(
            PayrollGroup.objects.select_related("branch", "category").filter(is_active=True),
            request.user,
            allow_null_branch=True,
        )
        return Response([
            {"id": g.id, "name": g.name, "branch_id": g.branch_id, "category_id": g.category_id, "pay_cycle_day": g.pay_cycle_day}
            for g in qs
        ])

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip()
        if not name:
            return Response({"detail": "name is required."}, status=status.HTTP_400_BAD_REQUEST)
        branch_id = request.data.get("branch_id")
        if branch_id and not is_branch_allowed(request.user, int(branch_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        g = PayrollGroup.objects.create(
            name=name,
            branch_id=int(branch_id) if branch_id else None,
            category_id=request.data.get("category_id"),
            pay_cycle_day=int(request.data.get("pay_cycle_day", 1)),
        )
        return Response({"id": g.id, "name": g.name}, status=status.HTTP_201_CREATED)


class AllowanceTypeListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        return Response([
            {"id": a.id, "code": a.code, "name": a.name, "is_taxable": a.is_taxable}
            for a in AllowanceType.objects.filter(is_active=True).order_by("name")
        ])

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip()
        code = (request.data.get("code") or name.upper().replace(" ", "_")).strip()
        if not name or not code:
            return Response({"detail": "name and code are required."}, status=status.HTTP_400_BAD_REQUEST)
        a = AllowanceType.objects.create(code=code, name=name, is_taxable=bool(request.data.get("is_taxable", True)))
        return Response({"id": a.id, "code": a.code, "name": a.name}, status=status.HTTP_201_CREATED)


class MongoSalaryConfigView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        docs = list(get_mongo_db()["salary_configs"].find({"is_active": True}, {"_id": 0}))
        return Response(docs)

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        scope = (request.data.get("scope") or "driver").strip()
        scope_id = request.data.get("scope_id")
        eff = parse_iso_date(request.data.get("effective_from"), "effective_from") or date.today()
        try:
            doc = upsert_versioned_rule("salary_configs", scope, scope_id, request.data, eff, request.user.id)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(doc, status=status.HTTP_201_CREATED)


def _serialize_driver_salary(d: Driver, pkg: DriverSalaryPackage | None, mongo_doc: dict | None = None) -> dict:
    if pkg is not None:
        basic = float(pkg.basic)
        hra = float(pkg.hra)
        convenience = float(pkg.convenience)
        other_allowance = float(pkg.other_allowance)
    elif mongo_doc:
        earnings = (mongo_doc.get("components") or {}).get("earnings") or {}
        basic = float(earnings.get("basic", 12000))
        hra = float(earnings.get("hra", 2500))
        convenience = float(earnings.get("conveyance", earnings.get("convenience", 1600)))
        other_allowance = float(earnings.get("other_allowance", 5500))
    else:
        basic, hra, convenience, other_allowance = 12000.0, 2500.0, 1600.0, 5500.0

    total = round(basic + hra + convenience + other_allowance, 2)
    return {
        "driver_id": d.id,
        "emp_code": f"DRV-{d.id}",
        "name": d.name,
        "mobile": d.mobile,
        "branch_id": d.branch_id,
        "branch_name": d.branch.name if d.branch_id else "",
        "category_id": d.ride_category_id,
        "category_name": d.ride_category.name if d.ride_category_id else "",
        "basic": basic,
        "hra": hra,
        "convenience": convenience,
        "other_allowance": other_allowance,
        "total_package": total,
    }


class DriverSalaryListView(APIView):
    """GET /v1/admin/payroll/salaries — RBAC-scoped driver salary packages."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        qs = apply_branch_and_category_scope(
            Driver.objects.select_related("branch", "ride_category", "salary_package")
            .only(
                "id",
                "name",
                "mobile",
                "branch_id",
                "ride_category_id",
                "branch__name",
                "ride_category__name",
                "salary_package__basic",
                "salary_package__hra",
                "salary_package__convenience",
                "salary_package__other_allowance",
            )
            .filter(is_active=True),
            request.user,
            branch_field="branch_id",
            category_field="ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        )
        req_cat = request.query_params.get("category_id")
        if req_cat and str(req_cat).isdigit():
            qs = qs.filter(ride_category_id=int(req_cat))

        search = (request.query_params.get("search") or "").strip()
        if search:
            q_filter = Q(name__icontains=search) | Q(mobile__icontains=search)
            if search.upper().startswith("DRV-") and search[4:].isdigit():
                q_filter = q_filter | Q(id=int(search[4:]))
            elif search.isdigit():
                q_filter = q_filter | Q(id=int(search))
            qs = qs.filter(q_filter)

        drivers = list(qs.order_by("name", "id"))

        mongo_by_driver: dict[int, dict] = {}
        needs_mongo_fallback = any(getattr(d, "salary_package", None) is None for d in drivers)
        if needs_mongo_fallback and is_mongo_available():
            try:
                docs = list(get_mongo_db()["salary_configs"].find({"is_active": True, "scope": "driver"}, {"_id": 0}))
                for doc in docs:
                    if doc.get("scope_id") is not None:
                        mongo_by_driver[int(doc["scope_id"])] = doc
            except Exception:
                pass

        items = []
        for d in drivers:
            pkg = getattr(d, "salary_package", None)
            items.append(_serialize_driver_salary(d, pkg, mongo_by_driver.get(d.id)))
        return Response({"items": items, "total": len(items)})


class DriverSalaryDetailView(APIView):
    """PUT/PATCH /v1/admin/payroll/salaries/<driver_id> — update driver salary package."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request, driver_id: int):
        return self._update(request, driver_id)

    def patch(self, request, driver_id: int):
        return self._update(request, driver_id)

    def _update(self, request, driver_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        d = (
            Driver.objects.select_related("branch", "ride_category", "salary_package")
            .only(
                "id",
                "name",
                "mobile",
                "branch_id",
                "ride_category_id",
                "branch__name",
                "ride_category__name",
                "salary_package__id",
                "salary_package__basic",
                "salary_package__hra",
                "salary_package__convenience",
                "salary_package__other_allowance",
            )
            .filter(id=driver_id)
            .first()
        )
        if (
            not d
            or not is_branch_allowed(request.user, d.branch_id)
            or not is_category_allowed(request.user, d.ride_category_id)
        ):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)

        pkg = getattr(d, "salary_package", None)
        if pkg is None:
            pkg = DriverSalaryPackage(driver=d)
        for field_name in ("basic", "hra", "convenience", "other_allowance"):
            if field_name in request.data:
                try:
                    val = Decimal(str(request.data[field_name]))
                except (InvalidOperation, TypeError, ValueError):
                    return Response({"detail": f"Invalid {field_name} amount."}, status=status.HTTP_400_BAD_REQUEST)
                if val < Decimal("0"):
                    return Response({"detail": f"{field_name} cannot be negative."}, status=status.HTTP_400_BAD_REQUEST)
                setattr(pkg, field_name, val)

        pkg.updated_by = request.user
        pkg.save()

        # Best-effort mirror to MongoDB salary_configs when Mongo is online
        if is_mongo_available():
            try:
                total_ctc = float(pkg.basic + pkg.hra + pkg.convenience + pkg.other_allowance)
                upsert_versioned_rule(
                    "salary_configs",
                    "driver",
                    d.id,
                    {
                        "branch_id": d.branch_id,
                        "monthly_gross_ctc": total_ctc,
                        "components": {
                            "earnings": {
                                "basic": float(pkg.basic),
                                "hra": float(pkg.hra),
                                "conveyance": float(pkg.convenience),
                                "other_allowance": float(pkg.other_allowance),
                            }
                        },
                    },
                    date.today(),
                    request.user.id,
                )
            except Exception:
                pass

        return Response(_serialize_driver_salary(d, pkg), status=status.HTTP_200_OK)


def _serialize_tax_rule(r: TaxRegimeRule) -> dict:
    return {
        "id": r.id,
        "branch_id": r.branch_id,
        "branch_name": r.branch.name if r.branch_id else "",
        "branch_state": r.branch_state,
        "regime": r.regime,
        "pf": {"rate": float(r.pf_rate), "base": r.pf_base},
        "esic": {"rate": float(r.esic_rate), "base": r.esic_base},
        "pt": r.pt_config or {"operator": "Greater than", "threshold": 7500, "rate": 2.0, "gender": "Male"},
        "custom_cols": r.custom_cols or {},
        "version": r.version,
        "is_active": r.is_active,
    }


def _sync_tax_rule_to_mongo(rule: TaxRegimeRule, user_id: int | None) -> None:
    if not is_mongo_available():
        return
    try:
        upsert_versioned_rule(
            "tax_regime_rules",
            "branch" if rule.branch_id else "global",
            rule.branch_id,
            _serialize_tax_rule(rule),
            date.today(),
            user_id,
        )
    except Exception:
        pass


class MongoTaxRuleView(APIView):
    """GET/POST /v1/admin/payroll/tax-rules — PostgreSQL-backed statutory rules + Mongo sync."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        settings_obj, _ = TaxRegimeSettings.objects.get_or_create(id=1)

        if not TaxRegimeRule.objects.filter(is_active=True).exists():
            branches = list(Branch.objects.filter(is_active=True).order_by("name"))
            for b in branches:
                label = f"{b.name} ({b.state})" if b.state else b.name
                TaxRegimeRule.objects.create(
                    branch=b,
                    branch_state=label,
                    pt_config={"operator": "Greater than", "threshold": 7500, "rate": 2.0, "gender": "Male"},
                )

        qs = TaxRegimeRule.objects.select_related("branch").filter(is_active=True).order_by("id")
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(Q(branch_id__in=allowed) | Q(branch_id__isnull=True))

        return Response({
            "settings": {
                "pf_header": settings_obj.pf_header,
                "esic_header": settings_obj.esic_header,
                "pt_header": settings_obj.pt_header,
                "custom_columns": settings_obj.custom_columns or [],
            },
            "items": [_serialize_tax_rule(r) for r in qs],
        })

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        if request.data.get("action") == "update_settings":
            with transaction.atomic():
                settings_obj, _ = TaxRegimeSettings.objects.select_for_update().get_or_create(id=1)
                if "pf_header" in request.data:
                    settings_obj.pf_header = str(request.data["pf_header"] or "PF (Provident Fund)")[:100]
                if "esic_header" in request.data:
                    settings_obj.esic_header = str(request.data["esic_header"] or "ESIC")[:100]
                if "pt_header" in request.data:
                    settings_obj.pt_header = str(request.data["pt_header"] or "PT (Professional Tax)")[:100]
                if "custom_columns" in request.data and isinstance(request.data["custom_columns"], list):
                    settings_obj.custom_columns = request.data["custom_columns"]
                settings_obj.save()
            return Response({
                "pf_header": settings_obj.pf_header,
                "esic_header": settings_obj.esic_header,
                "pt_header": settings_obj.pt_header,
                "custom_columns": settings_obj.custom_columns or [],
            })

        branch_id = request.data.get("branch_id")
        if branch_id and not is_branch_allowed(request.user, int(branch_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        if not branch_id and not is_super_admin(request.user):
            return Response({"detail": "Only super_admin can create global tax rules."}, status=status.HTTP_403_FORBIDDEN)

        branch_obj = Branch.objects.filter(id=int(branch_id)).first() if branch_id else None
        branch_state = (request.data.get("branch_state") or (
            f"{branch_obj.name} ({branch_obj.state})" if branch_obj and branch_obj.state else (branch_obj.name if branch_obj else "")
        )).strip()
        if not branch_state:
            return Response({"detail": "branch_state is required."}, status=status.HTTP_400_BAD_REQUEST)

        pf = request.data.get("pf") or {}
        esic = request.data.get("esic") or {}
        pt = request.data.get("pt") or {"operator": "Greater than", "threshold": 7500, "rate": 2.0, "gender": "Male"}

        rule = TaxRegimeRule.objects.create(
            branch=branch_obj,
            branch_state=branch_state,
            regime=str(request.data.get("regime") or "New Regime (Sec 115BAC)")[:120],
            pf_rate=Decimal(str(pf.get("rate", 12.0))),
            pf_base=str(pf.get("base", "Gross"))[:20],
            esic_rate=Decimal(str(esic.get("rate", 0.75))),
            esic_base=str(esic.get("base", "Gross"))[:20],
            pt_config=pt,
            custom_cols=request.data.get("custom_cols") or {},
            updated_by=request.user,
        )
        _sync_tax_rule_to_mongo(rule, request.user.id)
        return Response(_serialize_tax_rule(rule), status=status.HTTP_201_CREATED)


class TaxRuleDetailView(APIView):
    """PUT/PATCH/DELETE /v1/admin/payroll/tax-rules/<rule_id>."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request, rule_id: int):
        return self._update(request, rule_id)

    def patch(self, request, rule_id: int):
        return self._update(request, rule_id)

    def _update(self, request, rule_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        with transaction.atomic():
            rule = TaxRegimeRule.objects.select_for_update(of=("self",)).select_related("branch").filter(id=rule_id, is_active=True).first()
            if not rule or (rule.branch_id and not is_branch_allowed(request.user, rule.branch_id)):
                return Response({"detail": "Tax rule not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)

            client_ver = request.data.get("version")
            if client_ver is not None and int(client_ver) != rule.version:
                return Response(
                    {"detail": "This rule was updated by another session. Refresh and try again."},
                    status=status.HTTP_409_CONFLICT,
                )

            if "branch_id" in request.data:
                bid = request.data.get("branch_id")
                if bid and not is_branch_allowed(request.user, int(bid)):
                    return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
                rule.branch = Branch.objects.filter(id=int(bid)).first() if bid else None
            if "branch_state" in request.data:
                rule.branch_state = str(request.data["branch_state"]).strip()[:120]
            if "regime" in request.data:
                rule.regime = str(request.data["regime"]).strip()[:120]
            if "pf" in request.data and isinstance(request.data["pf"], dict):
                if "rate" in request.data["pf"]:
                    rule.pf_rate = Decimal(str(request.data["pf"]["rate"]))
                if "base" in request.data["pf"]:
                    rule.pf_base = str(request.data["pf"]["base"])[:20]
            if "esic" in request.data and isinstance(request.data["esic"], dict):
                if "rate" in request.data["esic"]:
                    rule.esic_rate = Decimal(str(request.data["esic"]["rate"]))
                if "base" in request.data["esic"]:
                    rule.esic_base = str(request.data["esic"]["base"])[:20]
            if "pt" in request.data and isinstance(request.data["pt"], dict):
                rule.pt_config = request.data["pt"]
            if "custom_cols" in request.data and isinstance(request.data["custom_cols"], dict):
                rule.custom_cols = request.data["custom_cols"]

            rule.version += 1
            rule.updated_by = request.user
            rule.save()

        _sync_tax_rule_to_mongo(rule, request.user.id)
        return Response(_serialize_tax_rule(rule), status=status.HTTP_200_OK)

    def delete(self, request, rule_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        with transaction.atomic():
            rule = TaxRegimeRule.objects.select_for_update().filter(id=rule_id, is_active=True).first()
            if not rule or (rule.branch_id and not is_branch_allowed(request.user, rule.branch_id)):
                return Response({"detail": "Tax rule not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)
            rule.is_active = False
            rule.updated_by = request.user
            rule.save(update_fields=["is_active", "updated_by", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


def _serialize_driver_salary(d: Driver, pkg: DriverSalaryPackage | None, mongo_doc: dict | None = None) -> dict:
    if pkg is not None:
        basic = float(pkg.basic)
        hra = float(pkg.hra)
        convenience = float(pkg.convenience)
        other_allowance = float(pkg.other_allowance)
    elif mongo_doc:
        earnings = (mongo_doc.get("components") or {}).get("earnings") or {}
        basic = float(earnings.get("basic", 12000))
        hra = float(earnings.get("hra", 2500))
        convenience = float(earnings.get("conveyance", earnings.get("convenience", 1600)))
        other_allowance = float(earnings.get("other_allowance", 5500))
    else:
        basic, hra, convenience, other_allowance = 12000.0, 2500.0, 1600.0, 5500.0

    total = round(basic + hra + convenience + other_allowance, 2)
    return {
        "driver_id": d.id,
        "emp_code": f"DRV-{d.id}",
        "name": d.name,
        "mobile": d.mobile,
        "branch_id": d.branch_id,
        "branch_name": d.branch.name if d.branch_id else "",
        "category_id": d.ride_category_id,
        "category_name": d.ride_category.name if d.ride_category_id else "",
        "basic": basic,
        "hra": hra,
        "convenience": convenience,
        "other_allowance": other_allowance,
        "total_package": total,
    }


class DriverSalaryListView(APIView):
    """GET /v1/admin/payroll/salaries — RBAC-scoped driver salary packages."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        qs = apply_branch_and_category_scope(
            Driver.objects.select_related("branch", "ride_category", "salary_package")
            .only(
                "id",
                "name",
                "mobile",
                "branch_id",
                "ride_category_id",
                "branch__name",
                "ride_category__name",
                "salary_package__basic",
                "salary_package__hra",
                "salary_package__convenience",
                "salary_package__other_allowance",
            )
            .filter(is_active=True),
            request.user,
            branch_field="branch_id",
            category_field="ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        )
        req_cat = request.query_params.get("category_id")
        if req_cat and str(req_cat).isdigit():
            qs = qs.filter(ride_category_id=int(req_cat))

        search = (request.query_params.get("search") or "").strip()
        if search:
            q_filter = Q(name__icontains=search) | Q(mobile__icontains=search)
            if search.upper().startswith("DRV-") and search[4:].isdigit():
                q_filter = q_filter | Q(id=int(search[4:]))
            elif search.isdigit():
                q_filter = q_filter | Q(id=int(search))
            qs = qs.filter(q_filter)

        drivers = list(qs.order_by("name", "id"))

        mongo_by_driver: dict[int, dict] = {}
        needs_mongo_fallback = any(getattr(d, "salary_package", None) is None for d in drivers)
        if needs_mongo_fallback and is_mongo_available():
            try:
                docs = list(get_mongo_db()["salary_configs"].find({"is_active": True, "scope": "driver"}, {"_id": 0}))
                for doc in docs:
                    if doc.get("scope_id") is not None:
                        mongo_by_driver[int(doc["scope_id"])] = doc
            except Exception:
                pass

        items = []
        for d in drivers:
            pkg = getattr(d, "salary_package", None)
            items.append(_serialize_driver_salary(d, pkg, mongo_by_driver.get(d.id)))
        return Response({"items": items, "total": len(items)})


class DriverSalaryDetailView(APIView):
    """PUT/PATCH /v1/admin/payroll/salaries/<driver_id> — update driver salary package."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request, driver_id: int):
        return self._update(request, driver_id)

    def patch(self, request, driver_id: int):
        return self._update(request, driver_id)

    def _update(self, request, driver_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        d = (
            Driver.objects.select_related("branch", "ride_category", "salary_package")
            .only(
                "id",
                "name",
                "mobile",
                "branch_id",
                "ride_category_id",
                "branch__name",
                "ride_category__name",
                "salary_package__id",
                "salary_package__basic",
                "salary_package__hra",
                "salary_package__convenience",
                "salary_package__other_allowance",
            )
            .filter(id=driver_id)
            .first()
        )
        if (
            not d
            or not is_branch_allowed(request.user, d.branch_id)
            or not is_category_allowed(request.user, d.ride_category_id)
        ):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)

        pkg = getattr(d, "salary_package", None)
        if pkg is None:
            pkg = DriverSalaryPackage(driver=d)
        for field_name in ("basic", "hra", "convenience", "other_allowance"):
            if field_name in request.data:
                try:
                    val = Decimal(str(request.data[field_name]))
                except (InvalidOperation, TypeError, ValueError):
                    return Response({"detail": f"Invalid {field_name} amount."}, status=status.HTTP_400_BAD_REQUEST)
                if val < Decimal("0"):
                    return Response({"detail": f"{field_name} cannot be negative."}, status=status.HTTP_400_BAD_REQUEST)
                setattr(pkg, field_name, val)

        pkg.updated_by = request.user
        pkg.save()

        # Best-effort mirror to MongoDB salary_configs when Mongo is online
        if is_mongo_available():
            try:
                total_ctc = float(pkg.basic + pkg.hra + pkg.convenience + pkg.other_allowance)
                upsert_versioned_rule(
                    "salary_configs",
                    "driver",
                    d.id,
                    {
                        "branch_id": d.branch_id,
                        "monthly_gross_ctc": total_ctc,
                        "components": {
                            "earnings": {
                                "basic": float(pkg.basic),
                                "hra": float(pkg.hra),
                                "conveyance": float(pkg.convenience),
                                "other_allowance": float(pkg.other_allowance),
                            }
                        },
                    },
                    date.today(),
                    request.user.id,
                )
            except Exception:
                pass

        return Response(_serialize_driver_salary(d, pkg), status=status.HTTP_200_OK)


def _serialize_loan(l: DriverLoan) -> dict:
    return {
        "id": l.id,
        "loan_code": l.loan_code,
        "driver_id": l.driver_id,
        "driver_name": l.driver.name,
        "branch_id": l.driver.branch_id,
        "branch_name": l.driver.branch.name if l.driver.branch_id else "",
        "category_id": l.driver.ride_category_id,
        "category_name": l.driver.ride_category.name if l.driver.ride_category_id else "",
        "principal": float(l.principal),
        "interest_rate": float(l.interest_rate),
        "installments": l.installments,
        "monthly_emi": float(l.monthly_emi),
        "repaid_amount": float(l.repaid_amount),
        "balance_amount": float(l.balance_amount),
        "granter_1_driver_id": l.granter_1_driver_id,
        "granter_1_name": l.granter_1_driver.name if l.granter_1_driver_id else "",
        "granter_2_driver_id": l.granter_2_driver_id,
        "granter_2_name": l.granter_2_driver.name if l.granter_2_driver_id else "",
        "status": l.status,
        "disbursed_at": l.disbursed_at.isoformat(),
    }


class LoanListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = apply_branch_and_category_scope(
            DriverLoan.objects.select_related(
                "driver",
                "driver__branch",
                "driver__ride_category",
                "granter_1_driver",
                "granter_2_driver",
            ).all(),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        )
        return Response([_serialize_loan(l) for l in qs])

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        try:
            driver_id = int(request.data["driver_id"])
            principal = Decimal(str(request.data["principal"]))
            rate = Decimal(str(request.data.get("interest_rate", "0")))
            installments = int(request.data["installments"])
        except (KeyError, TypeError, ValueError, InvalidOperation):
            return Response({"detail": "Valid driver_id, principal, and installments are required."}, status=status.HTTP_400_BAD_REQUEST)

        if principal <= Decimal("0") or installments < 1 or rate < Decimal("0"):
            return Response({"detail": "Principal must be > 0, installments >= 1, and interest_rate >= 0."}, status=status.HTTP_400_BAD_REQUEST)

        drv = Driver.objects.select_related("branch", "ride_category").filter(id=driver_id).first()
        if not drv or not is_branch_allowed(request.user, drv.branch_id) or not is_category_allowed(request.user, drv.ride_category_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)

        g1_id = request.data.get("granter_1_driver_id") or None
        g2_id = request.data.get("granter_2_driver_id") or None
        g1 = Driver.objects.filter(id=int(g1_id)).first() if g1_id else None
        g2 = Driver.objects.filter(id=int(g2_id)).first() if g2_id else None
        if (g1 and g1.id == drv.id) or (g2 and g2.id == drv.id):
            return Response({"detail": "Driver cannot be their own loan granter."}, status=status.HTTP_400_BAD_REQUEST)

        disbursed = parse_iso_date(request.data.get("disbursed_at") or request.data.get("disbursed_date"), "disbursed_at") or date.today()
        code = (request.data.get("loan_code") or "").strip() or f"LN-{drv.id}-{int(timezone.now().timestamp()) % 100000}"

        with transaction.atomic():
            loan = DriverLoan.objects.create(
                loan_code=code,
                driver=drv,
                principal=principal,
                interest_rate=rate,
                installments=installments,
                monthly_emi=Decimal("0.00"),
                balance_amount=principal,
                granter_1_driver=g1,
                granter_2_driver=g2,
                status=LoanStatus.ACTIVE,
                disbursed_at=disbursed,
            )
            generate_loan_schedule(loan)
        loan.refresh_from_db()
        return Response(_serialize_loan(loan), status=status.HTTP_201_CREATED)


class LoanDetailView(APIView):
    """PUT/PATCH/DELETE /v1/admin/payroll/loans/<loan_id> with repayment protection."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request, loan_id: int):
        return self._update(request, loan_id)

    def patch(self, request, loan_id: int):
        return self._update(request, loan_id)

    def _update(self, request, loan_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        with transaction.atomic():
            loan = (
                DriverLoan.objects.select_for_update(of=("self",))
                .select_related("driver", "driver__branch", "driver__ride_category", "granter_1_driver", "granter_2_driver")
                .filter(id=loan_id)
                .first()
            )
            if not loan or not is_branch_allowed(request.user, loan.driver.branch_id) or not is_category_allowed(request.user, loan.driver.ride_category_id):
                return Response({"detail": "Loan not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)

            has_repayments = loan.repaid_amount > Decimal("0") or LoanRepaymentSchedule.objects.filter(
                loan=loan, status=InstallmentStatus.DEDUCTED
            ).exists()

            recalc_schedule = False
            for field, attr in (("principal", "principal"), ("interest_rate", "interest_rate"), ("installments", "installments")):
                if field in request.data:
                    new_val = int(request.data[field]) if field == "installments" else Decimal(str(request.data[field]))
                    if new_val != getattr(loan, attr):
                        if has_repayments:
                            return Response(
                                {"detail": "Cannot overwrite principal/terms on a loan with existing repayments."},
                                status=status.HTTP_400_BAD_REQUEST,
                            )
                        setattr(loan, attr, new_val)
                        recalc_schedule = True

            if "granter_1_driver_id" in request.data:
                g1_id = request.data.get("granter_1_driver_id") or None
                loan.granter_1_driver = Driver.objects.filter(id=int(g1_id)).first() if g1_id else None
            if "granter_2_driver_id" in request.data:
                g2_id = request.data.get("granter_2_driver_id") or None
                loan.granter_2_driver = Driver.objects.filter(id=int(g2_id)).first() if g2_id else None
            if "status" in request.data:
                st = str(request.data["status"]).upper()
                if st in (LoanStatus.ACTIVE, LoanStatus.CLOSED):
                    loan.status = st

            if recalc_schedule:
                loan.balance_amount = loan.principal
                loan.save()
                generate_loan_schedule(loan)
            else:
                loan.save()

        loan.refresh_from_db()
        return Response(_serialize_loan(loan), status=status.HTTP_200_OK)

    def delete(self, request, loan_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        with transaction.atomic():
            loan = DriverLoan.objects.select_for_update().select_related("driver").filter(id=loan_id).first()
            if not loan or not is_branch_allowed(request.user, loan.driver.branch_id) or not is_category_allowed(request.user, loan.driver.ride_category_id):
                return Response({"detail": "Loan not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)

            has_repayments = loan.repaid_amount > Decimal("0") or LoanRepaymentSchedule.objects.filter(
                loan=loan, status=InstallmentStatus.DEDUCTED
            ).exists()
            if has_repayments:
                return Response(
                    {"detail": "Cannot delete a loan with existing repayments. Close it instead."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            LoanRepaymentSchedule.objects.filter(loan=loan).delete()
            loan.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class LoanScheduleView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, loan_id: int):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        loan = DriverLoan.objects.select_related("driver").filter(id=loan_id).first()
        if not loan or not is_branch_allowed(request.user, loan.driver.branch_id):
            return Response({"detail": "Loan not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            "loan_code": loan.loan_code,
            "status": loan.status,
            "balance_amount": float(loan.balance_amount),
            "schedule": [
                {
                    "installment_no": s.installment_no,
                    "due_month": s.due_month,
                    "principal_paid": float(s.principal_paid),
                    "interest_paid": float(s.interest_paid),
                    "total_emi": float(s.total_emi),
                    "remaining_balance": float(s.remaining_balance),
                    "status": s.status,
                }
                for s in loan.schedule.all()
            ],
        })


class SalaryHoldListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = apply_branch_and_category_scope(
            SalaryHold.objects.select_related("driver").all(),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
        )
        return Response([
            {"id": h.id, "driver_id": h.driver_id, "driver_name": h.driver.name, "effective_pay_month": h.effective_pay_month, "reason": h.reason, "status": h.status}
            for h in qs
        ])

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        drv = Driver.objects.filter(id=int(request.data["driver_id"])).first()
        if not drv or not is_branch_allowed(request.user, drv.branch_id):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)
        hold = SalaryHold.objects.create(
            driver=drv,
            effective_pay_month=int(request.data["effective_pay_month"]),
            reason=request.data.get("reason", "Hold"),
            status=HoldStatus.HELD,
            added_by=request.user,
        )
        return Response({"id": hold.id, "status": hold.status}, status=status.HTTP_201_CREATED)
