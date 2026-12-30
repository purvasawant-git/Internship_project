import logging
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
    ArrearStatus,
    ClaimStatus,
    DriverLoan,
    DriverSalaryPackage,
    ExpenseType,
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
from apps.payroll_inputs.services import (
    generate_loan_schedule,
    get_duplicate_tax_rule_branches,
    get_effective_salary_packages_map,
    parse_effective_month,
    upsert_effective_salary_package,
    upsert_effective_tax_rule,
    validate_pt_slabs,
)

logger = logging.getLogger(__name__)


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


def _serialize_tax_rule(r: TaxRegimeRule) -> dict:
    return {
        "id": r.id,
        "branch_id": r.branch_id,
        "branch_name": r.branch.name if r.branch_id else "",
        "branch_state": r.branch_state,
        "regime": r.regime,
        "pf": {
            "rate": float(r.pf_rate),
            "empr_rate": float(r.pf_empr_rate) if r.pf_empr_rate is not None else None,
            "wage_ceiling": float(r.pf_wage_ceiling) if r.pf_wage_ceiling is not None else None,
            "base": r.pf_base,
        },
        "esic": {
            "rate": float(r.esic_rate),
            "empr_rate": float(r.esic_empr_rate) if r.esic_empr_rate is not None else None,
            "wage_ceiling": float(r.esic_wage_ceiling) if r.esic_wage_ceiling is not None else None,
            "disabled_ceiling": float(r.esic_disabled_ceiling) if r.esic_disabled_ceiling is not None else None,
            "min_daily_wage_exempt": float(r.esic_min_daily_wage_exempt) if r.esic_min_daily_wage_exempt is not None else None,
            "base": r.esic_base,
        },
        "pt": r.pt_config or {"frequency": "Monthly", "extra_month": "February"},
        "pt_slabs": r.pt_slabs or [],
        "custom_cols": r.custom_cols or {},
        "effective_from": r.effective_from.isoformat(),
        "effective_to": r.effective_to.isoformat() if r.effective_to else None,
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
            rule.effective_from,
            user_id,
        )
    except Exception as exc:
        logger.warning("Failed to sync TaxRegimeRule to MongoDB for rule_id=%s: %s", rule.id, exc)


class MongoTaxRuleView(APIView):
    """GET/POST /v1/admin/payroll/tax-rules — PostgreSQL effective-dated statutory rules."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        eff = parse_effective_month(request.query_params.get("effective_from"))
        settings_obj, _ = TaxRegimeSettings.objects.get_or_create(id=1)

        if not TaxRegimeRule.objects.filter(is_active=True).exists():
            branches = list(Branch.objects.filter(is_active=True).order_by("name"))
            for b in branches:
                label = f"{b.name} ({b.state})" if b.state else b.name
                TaxRegimeRule.objects.create(
                    branch=b,
                    branch_state=label,
                    effective_from=date(2025, 1, 1),
                    pt_config={"operator": "Greater than", "threshold": 7500, "rate": 2.0, "gender": "Male"},
                )

        qs = (
            TaxRegimeRule.objects.select_related("branch")
            .filter(is_active=True, effective_from__lte=eff)
            .filter(Q(effective_to__isnull=True) | Q(effective_to__gt=eff))
            .order_by("id")
        )
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(Q(branch_id__in=allowed) | Q(branch_id__isnull=True))

        net_base_rules = [
            {"id": r.id, "branch_id": r.branch_id, "branch_state": r.branch_state, "pf_base": r.pf_base, "esic_base": r.esic_base}
            for r in qs
            if r.pf_base not in ("Gross", "Basic") or r.esic_base not in ("Gross", "Basic")
        ]
        return Response({
            "effective_from": eff.isoformat(),
            "settings": {
                "pf_header": settings_obj.pf_header,
                "esic_header": settings_obj.esic_header,
                "pt_header": settings_obj.pt_header,
                "custom_columns": settings_obj.custom_columns or [],
            },
            "items": [_serialize_tax_rule(r) for r in qs],
            "duplicate_branches": get_duplicate_tax_rule_branches(eff),
            "net_base_rules": net_base_rules,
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

        eff = parse_effective_month(request.data.get("effective_from"))
        pf = request.data.get("pf") or {}
        esic = request.data.get("esic") or {}
        pt = request.data.get("pt") or {"frequency": "Monthly", "extra_month": "February"}
        pf_base = str(pf.get("base", "Basic")).strip().title()
        esic_base = str(esic.get("base", "Gross")).strip().title()
        if pf_base not in ("Gross", "Basic") or esic_base not in ("Gross", "Basic"):
            return Response({"detail": "PF and ESIC base must be Gross or Basic."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            pt_slabs = validate_pt_slabs(request.data.get("pt_slabs") or [])
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        try:
            rule = upsert_effective_tax_rule(
                None,
                eff,
                {
                    "branch_id": branch_obj.id if branch_obj else None,
                    "branch_state": branch_state,
                    "regime": str(request.data.get("regime") or "New Regime (Sec 115BAC)")[:120],
                    "pf_rate": Decimal(str(pf.get("rate", 12.0))),
                    "pf_empr_rate": Decimal(str(pf["empr_rate"])) if pf.get("empr_rate") not in (None, "") else None,
                    "pf_wage_ceiling": Decimal(str(pf["wage_ceiling"])) if pf.get("wage_ceiling") not in (None, "") else None,
                    "pf_base": pf_base[:20],
                    "esic_rate": Decimal(str(esic.get("rate", 0.75))),
                    "esic_empr_rate": Decimal(str(esic["empr_rate"])) if esic.get("empr_rate") not in (None, "") else None,
                    "esic_wage_ceiling": Decimal(str(esic["wage_ceiling"])) if esic.get("wage_ceiling") not in (None, "") else Decimal("21000.00"),
                    "esic_disabled_ceiling": Decimal(str(esic["disabled_ceiling"])) if esic.get("disabled_ceiling") not in (None, "") else None,
                    "esic_min_daily_wage_exempt": Decimal(str(esic["min_daily_wage_exempt"])) if esic.get("min_daily_wage_exempt") not in (None, "") else Decimal("176.00"),
                    "esic_base": esic_base[:20],
                    "pt_config": pt,
                    "pt_slabs": pt_slabs,
                    "custom_cols": request.data.get("custom_cols") or {},
                },
                request.user,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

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

        rule = TaxRegimeRule.objects.select_related("branch").filter(id=rule_id, is_active=True).first()
        if not rule or (rule.branch_id and not is_branch_allowed(request.user, rule.branch_id)):
            return Response({"detail": "Tax rule not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)

        updates: dict = {}
        if "branch_id" in request.data:
            bid = request.data.get("branch_id")
            if bid and not is_branch_allowed(request.user, int(bid)):
                return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
            updates["branch_id"] = int(bid) if bid else None
        if "branch_state" in request.data:
            updates["branch_state"] = str(request.data["branch_state"]).strip()[:120]
        if "regime" in request.data:
            updates["regime"] = str(request.data["regime"]).strip()[:120]
        if "pf" in request.data and isinstance(request.data["pf"], dict):
            if "rate" in request.data["pf"]:
                updates["pf_rate"] = Decimal(str(request.data["pf"]["rate"]))
            if "empr_rate" in request.data["pf"]:
                v = request.data["pf"]["empr_rate"]
                updates["pf_empr_rate"] = Decimal(str(v)) if v not in (None, "") else None
            if "wage_ceiling" in request.data["pf"]:
                v = request.data["pf"]["wage_ceiling"]
                updates["pf_wage_ceiling"] = Decimal(str(v)) if v not in (None, "") else None
            if "base" in request.data["pf"]:
                b = str(request.data["pf"]["base"]).strip().title()
                if b not in ("Gross", "Basic"):
                    return Response({"detail": "PF base must be Gross or Basic."}, status=status.HTTP_400_BAD_REQUEST)
                updates["pf_base"] = b[:20]
        if "esic" in request.data and isinstance(request.data["esic"], dict):
            if "rate" in request.data["esic"]:
                updates["esic_rate"] = Decimal(str(request.data["esic"]["rate"]))
            if "empr_rate" in request.data["esic"]:
                v = request.data["esic"]["empr_rate"]
                updates["esic_empr_rate"] = Decimal(str(v)) if v not in (None, "") else None
            if "wage_ceiling" in request.data["esic"]:
                v = request.data["esic"]["wage_ceiling"]
                updates["esic_wage_ceiling"] = Decimal(str(v)) if v not in (None, "") else None
            if "disabled_ceiling" in request.data["esic"]:
                v = request.data["esic"]["disabled_ceiling"]
                updates["esic_disabled_ceiling"] = Decimal(str(v)) if v not in (None, "") else None
            if "min_daily_wage_exempt" in request.data["esic"]:
                v = request.data["esic"]["min_daily_wage_exempt"]
                updates["esic_min_daily_wage_exempt"] = Decimal(str(v)) if v not in (None, "") else None
            if "base" in request.data["esic"]:
                b = str(request.data["esic"]["base"]).strip().title()
                if b not in ("Gross", "Basic"):
                    return Response({"detail": "ESIC base must be Gross or Basic."}, status=status.HTTP_400_BAD_REQUEST)
                updates["esic_base"] = b[:20]
        if "pt_slabs" in request.data:
            try:
                updates["pt_slabs"] = validate_pt_slabs(request.data["pt_slabs"] or [])
            except ValueError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        if "pt" in request.data and isinstance(request.data["pt"], dict):
            updates["pt_config"] = request.data["pt"]
        if "custom_cols" in request.data and isinstance(request.data["custom_cols"], dict):
            updates["custom_cols"] = request.data["custom_cols"]

        eff = parse_effective_month(request.data.get("effective_from"), default_today=rule.effective_from)
        try:
            saved = upsert_effective_tax_rule(
                rule,
                eff,
                updates,
                request.user,
                client_version=request.data.get("version"),
            )
        except PermissionError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

        _sync_tax_rule_to_mongo(saved, request.user.id)
        return Response(_serialize_tax_rule(saved), status=status.HTTP_200_OK)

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


def _sync_salary_package_to_mongo(d: Driver, pkg: DriverSalaryPackage, user_id: int | None) -> None:
    """Best-effort one-way sync to MongoDB salary_configs (logged on failure, never fails save)."""
    if not is_mongo_available():
        return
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
                    },
                    "overtime": {
                        "ot_rate_per_hour": float(pkg.overtime_rate),
                    },
                },
            },
            pkg.effective_from,
            user_id,
        )
    except Exception as exc:
        logger.warning("Failed to sync DriverSalaryPackage to MongoDB for driver_id=%s: %s", d.id, exc)


def _serialize_driver_salary(d: Driver, pkg: DriverSalaryPackage | None) -> dict:
    if pkg is not None:
        basic = float(pkg.basic)
        hra = float(pkg.hra)
        convenience = float(pkg.convenience)
        other_allowance = float(pkg.other_allowance)
        overtime_rate = float(pkg.overtime_rate)
        salary_missing = Decimal(str(pkg.basic or "0")) <= Decimal("0")
        eff_from = pkg.effective_from.isoformat()
        eff_to = pkg.effective_to.isoformat() if pkg.effective_to else None
    else:
        basic, hra, convenience, other_allowance, overtime_rate = 0.0, 0.0, 0.0, 0.0, 0.0
        salary_missing = True
        eff_from = None
        eff_to = None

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
        "overtime_rate": overtime_rate,
        "total_package": total,
        "salary_missing": salary_missing,
        "effective_from": eff_from,
        "effective_to": eff_to,
    }


class DriverSalaryListView(APIView):
    """GET /v1/admin/payroll/salaries — RBAC-scoped effective-dated driver salary packages."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        eff = parse_effective_month(request.query_params.get("effective_from"))
        qs = apply_branch_and_category_scope(
            Driver.objects.select_related("branch", "ride_category")
            .only("id", "name", "mobile", "branch_id", "ride_category_id", "branch__name", "ride_category__name")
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
        pkg_by_driver = get_effective_salary_packages_map([d.id for d in drivers], eff)
        items = [_serialize_driver_salary(d, pkg_by_driver.get(d.id)) for d in drivers]
        return Response({"effective_from": eff.isoformat(), "items": items, "total": len(items)})


class DriverSalaryDetailView(APIView):
    """PUT/PATCH /v1/admin/payroll/salaries/<driver_id> — create/update effective-dated salary version."""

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
            Driver.objects.select_related("branch", "ride_category")
            .only("id", "name", "mobile", "branch_id", "ride_category_id", "branch__name", "ride_category__name")
            .filter(id=driver_id)
            .first()
        )
        if (
            not d
            or not is_branch_allowed(request.user, d.branch_id)
            or not is_category_allowed(request.user, d.ride_category_id)
        ):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)

        eff = parse_effective_month(request.data.get("effective_from"))
        updates: dict = {}
        for field_name in ("basic", "hra", "convenience", "other_allowance", "overtime_rate"):
            if field_name in request.data:
                try:
                    val = Decimal(str(request.data[field_name]))
                except (InvalidOperation, TypeError, ValueError):
                    return Response({"detail": f"Invalid {field_name} amount."}, status=status.HTTP_400_BAD_REQUEST)
                if val < Decimal("0"):
                    return Response({"detail": f"{field_name} cannot be negative."}, status=status.HTTP_400_BAD_REQUEST)
                updates[field_name] = val

        try:
            pkg = upsert_effective_salary_package(d, eff, updates, request.user)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

        _sync_salary_package_to_mongo(d, pkg, request.user.id)
        return Response(_serialize_driver_salary(d, pkg), status=status.HTTP_200_OK)


_MAX_OT_RATE = Decimal("999999.99")


def _serialize_driver_overtime_rate(d: Driver, pkg: DriverSalaryPackage | None) -> dict:
    salary_missing = pkg is None or Decimal(str(pkg.basic or "0")) <= Decimal("0")
    prof = getattr(d, "sensitive_profile", None)
    doj_val = prof.doj if (prof and prof.doj) else (d.created_at.date() if d.created_at else None)
    return {
        "driver_id": d.id,
        "emp_code": f"DRV-{d.id}",
        "name": d.name,
        "mobile": d.mobile,
        "branch_id": d.branch_id,
        "branch_name": d.branch.name if d.branch_id else "",
        "category_id": d.ride_category_id,
        "category_name": d.ride_category.name if d.ride_category_id else "",
        "doj": doj_val.isoformat() if doj_val else None,
        "salary_missing": salary_missing,
        "overtime_rate": None if salary_missing else float(pkg.overtime_rate),
        "effective_from": pkg.effective_from.isoformat() if pkg else None,
        "effective_to": pkg.effective_to.isoformat() if (pkg and pkg.effective_to) else None,
    }


class DriverOvertimeRateListView(APIView):
    """GET /v1/admin/payroll/overtime-rates — RBAC-scoped active drivers and their effective OT rates."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        eff = parse_effective_month(request.query_params.get("effective_from"))
        qs = apply_branch_and_category_scope(
            Driver.objects.select_related("branch", "ride_category", "sensitive_profile")
            .only("id", "name", "mobile", "created_at", "branch_id", "ride_category_id", "branch__name", "ride_category__name", "sensitive_profile__doj")
            .filter(is_active=True),
            request.user,
            branch_field="branch_id",
            category_field="ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        )
        req_cat = request.query_params.get("category_id")
        if req_cat and str(req_cat).isdigit():
            qs = qs.filter(ride_category_id=int(req_cat))

        drivers = list(qs.order_by("name", "id"))
        pkg_by_driver = get_effective_salary_packages_map([d.id for d in drivers], eff)
        items = [_serialize_driver_overtime_rate(d, pkg_by_driver.get(d.id)) for d in drivers]
        return Response({"effective_from": eff.isoformat(), "items": items, "total": len(items)})


class DriverOvertimeRateDetailView(APIView):
    """PUT/PATCH /v1/admin/payroll/overtime-rates/<driver_id> — update effective-dated OT rate only."""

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
            Driver.objects.select_related("branch", "ride_category")
            .only("id", "name", "mobile", "created_at", "branch_id", "ride_category_id", "branch__name", "ride_category__name")
            .filter(id=driver_id, is_active=True)
            .first()
        )
        if (
            not d
            or not is_branch_allowed(request.user, d.branch_id)
            or not is_category_allowed(request.user, d.ride_category_id)
        ):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)

        eff = parse_effective_month(request.data.get("effective_from"))
        pkg = get_effective_salary_packages_map([d.id], eff).get(d.id)
        if pkg is None or Decimal(str(pkg.basic or "0")) <= Decimal("0"):
            return Response(
                {"detail": "Salary package missing. Configure driver salary before setting an overtime rate."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if "overtime_rate" not in request.data or request.data["overtime_rate"] is None or isinstance(request.data["overtime_rate"], bool):
            return Response({"detail": "Valid overtime_rate is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            rate = Decimal(str(request.data["overtime_rate"]).strip())
        except (InvalidOperation, TypeError, ValueError):
            return Response({"detail": "Invalid overtime_rate amount."}, status=status.HTTP_400_BAD_REQUEST)

        if not rate.is_finite() or rate < Decimal("0") or rate > _MAX_OT_RATE:
            return Response(
                {"detail": "overtime_rate must be between 0 and 999999.99."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            saved_pkg = upsert_effective_salary_package(
                d,
                eff,
                {"overtime_rate": rate.quantize(Decimal("0.01"))},
                request.user,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

        _sync_salary_package_to_mongo(d, saved_pkg, request.user.id)
        return Response(_serialize_driver_overtime_rate(d, saved_pkg), status=status.HTTP_200_OK)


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
        start_pay_month = request.data.get("start_pay_month")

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
            rows = generate_loan_schedule(loan)
            if start_pay_month:
                try:
                    sy, sm = int(start_pay_month) // 100, int(start_pay_month) % 100
                    if 1 <= sm <= 12:
                        from apps.payroll_inputs.services import add_months
                        base_dt = date(sy, sm, 1)
                        for idx_row, inst_row in enumerate(rows):
                            dt = add_months(base_dt, idx_row)
                            inst_row.due_month = dt.year * 100 + dt.month
                            inst_row.save(update_fields=["due_month"])
                except (TypeError, ValueError):
                    pass
        try:
            from apps.payroll_processing.services import recompute_unlocked_payroll_for_driver
            recompute_unlocked_payroll_for_driver(drv.id)
        except Exception:
            pass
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


class LoanSkipMonthView(APIView):
    """POST /v1/admin/payroll/loans/<loan_id>/skip-month — pause or resume an installment for a given YYYYMM."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request, loan_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        try:
            pay_month = int(request.data["pay_month"])
        except (KeyError, TypeError, ValueError):
            return Response({"detail": "pay_month (YYYYMM) is required."}, status=status.HTTP_400_BAD_REQUEST)
        action = str(request.data.get("action") or "skip").strip().lower()
        if action not in ("skip", "resume"):
            return Response({"detail": "action must be 'skip' or 'resume'."}, status=status.HTTP_400_BAD_REQUEST)

        from apps.payroll_inputs.services import add_months
        from apps.payroll_processing.models import PayrollRun, PayrollRunStatus

        with transaction.atomic():
            loan = (
                DriverLoan.objects.select_for_update(of=("self",))
                .select_related("driver")
                .filter(id=loan_id)
                .first()
            )
            if not loan or not is_branch_allowed(request.user, loan.driver.branch_id) or not is_category_allowed(request.user, loan.driver.ride_category_id):
                return Response({"detail": "Loan not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)
            if loan.status != LoanStatus.ACTIVE:
                return Response({"detail": "Only ACTIVE loans can be paused or resumed."}, status=status.HTTP_409_CONFLICT)

            locked_exists = PayrollRun.objects.filter(
                pay_month=pay_month,
                status__in=[PayrollRunStatus.LOCKED, PayrollRunStatus.PUBLISHED, PayrollRunStatus.PAID],
                lines__driver_id=loan.driver_id,
            ).exists()
            if locked_exists:
                return Response({"detail": f"Payroll for {pay_month} is already locked."}, status=status.HTTP_409_CONFLICT)

            if action == "skip":
                inst = (
                    LoanRepaymentSchedule.objects.select_for_update()
                    .filter(loan=loan, due_month=pay_month, status=InstallmentStatus.SCHEDULED)
                    .order_by("installment_no")
                    .first()
                )
                if not inst:
                    return Response({"detail": f"No scheduled installment found for {pay_month}."}, status=status.HTTP_404_NOT_FOUND)
                inst.status = InstallmentStatus.SKIPPED
                inst.save(update_fields=["status"])

                last_inst = LoanRepaymentSchedule.objects.filter(loan=loan).order_by("-installment_no").first()
                last_ym = last_inst.due_month if last_inst else pay_month
                ly, lm = last_ym // 100, last_ym % 100
                next_dt = add_months(date(ly, lm, 1), 1)
                LoanRepaymentSchedule.objects.create(
                    loan=loan,
                    installment_no=(last_inst.installment_no + 1) if last_inst else 1,
                    due_month=next_dt.year * 100 + next_dt.month,
                    principal_paid=inst.principal_paid,
                    interest_paid=inst.interest_paid,
                    total_emi=inst.total_emi,
                    remaining_balance=Decimal("0.00"),
                    status=InstallmentStatus.SCHEDULED,
                )
            else:
                inst = (
                    LoanRepaymentSchedule.objects.select_for_update()
                    .filter(loan=loan, due_month=pay_month, status=InstallmentStatus.SKIPPED)
                    .order_by("installment_no")
                    .first()
                )
                if not inst:
                    return Response({"detail": f"No skipped installment found for {pay_month}."}, status=status.HTTP_404_NOT_FOUND)
                inst.status = InstallmentStatus.SCHEDULED
                inst.save(update_fields=["status"])
                extra = (
                    LoanRepaymentSchedule.objects.filter(
                        loan=loan,
                        status=InstallmentStatus.SCHEDULED,
                        installment_no__gt=loan.installments,
                    )
                    .order_by("-installment_no")
                    .first()
                )
                if extra:
                    extra.delete()

        try:
            from apps.payroll_processing.services import recompute_unlocked_payroll_for_driver
            recompute_unlocked_payroll_for_driver(loan.driver_id)
        except Exception:
            pass

        return Response({"loan_id": loan.id, "pay_month": pay_month, "action": action})


def _serialize_hold(h: SalaryHold) -> dict:
    return {
        "id": h.id,
        "driver_id": h.driver_id,
        "emp_code": f"DRV-{h.driver_id}",
        "driver_name": h.driver.name,
        "branch_id": h.driver.branch_id,
        "branch_name": h.driver.branch.name if h.driver.branch_id else "",
        "category_id": h.driver.ride_category_id,
        "category_name": h.driver.ride_category.name if h.driver.ride_category_id else "",
        "effective_pay_month": h.effective_pay_month,
        "reason": h.reason,
        "status": h.status,
        "added_at": h.added_at.isoformat() if h.added_at else None,
    }


class SalaryHoldListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = apply_branch_and_category_scope(
            SalaryHold.objects.select_related("driver", "driver__branch", "driver__ride_category").order_by("-id"),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        )
        return Response([_serialize_hold(h) for h in qs])

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        try:
            driver_id = int(request.data["driver_id"])
            eff_month = int(request.data["effective_pay_month"])
        except (KeyError, TypeError, ValueError):
            return Response({"detail": "Valid driver_id and effective_pay_month are required."}, status=status.HTTP_400_BAD_REQUEST)
        drv = Driver.objects.select_related("branch", "ride_category").filter(id=driver_id).first()
        if not drv or not is_branch_allowed(request.user, drv.branch_id) or not is_category_allowed(request.user, drv.ride_category_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)
        hold = SalaryHold.objects.create(
            driver=drv,
            effective_pay_month=eff_month,
            reason=(request.data.get("reason") or "Hold").strip(),
            status=HoldStatus.HELD,
            added_by=request.user,
        )
        return Response(_serialize_hold(hold), status=status.HTTP_201_CREATED)


class SalaryHoldDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def patch(self, request, hold_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        hold = SalaryHold.objects.select_related("driver", "driver__branch", "driver__ride_category").filter(id=hold_id).first()
        if not hold or not is_branch_allowed(request.user, hold.driver.branch_id) or not is_category_allowed(request.user, hold.driver.ride_category_id):
            return Response({"detail": "Salary hold not found."}, status=status.HTTP_404_NOT_FOUND)
        if "effective_pay_month" in request.data:
            hold.effective_pay_month = int(request.data["effective_pay_month"])
        if "reason" in request.data:
            hold.reason = (request.data.get("reason") or "").strip() or hold.reason
        if "status" in request.data and request.data["status"] in dict(HoldStatus.choices):
            hold.status = request.data["status"]
            if hold.status == HoldStatus.RESUMED:
                hold.resumed_by = request.user
                hold.resumed_at = timezone.now()
        hold.save()
        return Response(_serialize_hold(hold))

    def delete(self, request, hold_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        hold = SalaryHold.objects.select_related("driver").filter(id=hold_id).first()
        if not hold or not is_branch_allowed(request.user, hold.driver.branch_id) or not is_category_allowed(request.user, hold.driver.ride_category_id):
            return Response({"detail": "Salary hold not found."}, status=status.HTTP_404_NOT_FOUND)
        hold.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _serialize_arrear(a: PayrollArrear) -> dict:
    return {
        "id": a.id,
        "driver_id": a.driver_id,
        "emp_code": f"DRV-{a.driver_id}",
        "driver_name": a.driver.name,
        "branch_id": a.driver.branch_id,
        "branch_name": a.driver.branch.name if a.driver.branch_id else "",
        "category_id": a.driver.ride_category_id,
        "category_name": a.driver.ride_category.name if a.driver.ride_category_id else "",
        "arrear_for_month": a.arrear_for_month,
        "payout_pay_month": a.payout_pay_month,
        "basic_diff": float(a.basic_diff),
        "hra_diff": float(a.hra_diff),
        "conv_diff": float(a.conv_diff),
        "other_diff": float(a.other_diff),
        "grand_total": float(a.grand_total),
        "status": a.status,
    }


class PayrollArrearListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = apply_branch_and_category_scope(
            PayrollArrear.objects.select_related("driver", "driver__branch", "driver__ride_category").order_by("-id"),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        )
        return Response([_serialize_arrear(a) for a in qs])

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        try:
            driver_id = int(request.data["driver_id"])
            arrear_for_month = int(request.data["arrear_for_month"])
            payout_pay_month = int(request.data.get("payout_pay_month") or arrear_for_month)
            basic_diff = Decimal(str(request.data.get("basic_diff", 0)))
            hra_diff = Decimal(str(request.data.get("hra_diff", 0)))
            conv_diff = Decimal(str(request.data.get("conv_diff", 0)))
            other_diff = Decimal(str(request.data.get("other_diff", 0)))
        except (KeyError, TypeError, ValueError, InvalidOperation):
            return Response({"detail": "Valid driver_id, arrear_for_month, and amounts are required."}, status=status.HTTP_400_BAD_REQUEST)
        drv = Driver.objects.select_related("branch", "ride_category").filter(id=driver_id).first()
        if not drv or not is_branch_allowed(request.user, drv.branch_id) or not is_category_allowed(request.user, drv.ride_category_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)
        grand_total = basic_diff + hra_diff + conv_diff + other_diff
        raw_status = str(request.data.get("status") or ArrearStatus.PENDING).upper()
        st = raw_status if raw_status in dict(ArrearStatus.choices) else ArrearStatus.PENDING
        arr = PayrollArrear.objects.create(
            driver=drv,
            arrear_for_month=arrear_for_month,
            payout_pay_month=payout_pay_month,
            basic_diff=basic_diff,
            hra_diff=hra_diff,
            conv_diff=conv_diff,
            other_diff=other_diff,
            grand_total=grand_total,
            status=st,
        )
        return Response(_serialize_arrear(arr), status=status.HTTP_201_CREATED)


class PayrollArrearDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def patch(self, request, arrear_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        arr = PayrollArrear.objects.select_related("driver", "driver__branch", "driver__ride_category").filter(id=arrear_id).first()
        if not arr or not is_branch_allowed(request.user, arr.driver.branch_id) or not is_category_allowed(request.user, arr.driver.ride_category_id):
            return Response({"detail": "Arrear not found."}, status=status.HTTP_404_NOT_FOUND)
        if arr.status == ArrearStatus.DISBURSED:
            return Response({"detail": "Disbursed arrears cannot be modified."}, status=status.HTTP_409_CONFLICT)
        for fld in ("arrear_for_month", "payout_pay_month"):
            if fld in request.data:
                setattr(arr, fld, int(request.data[fld]))
        for fld in ("basic_diff", "hra_diff", "conv_diff", "other_diff"):
            if fld in request.data:
                setattr(arr, fld, Decimal(str(request.data[fld])))
        arr.grand_total = arr.basic_diff + arr.hra_diff + arr.conv_diff + arr.other_diff
        if "status" in request.data and str(request.data["status"]).upper() in dict(ArrearStatus.choices):
            arr.status = str(request.data["status"]).upper()
        arr.save()
        return Response(_serialize_arrear(arr))

    def delete(self, request, arrear_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        arr = PayrollArrear.objects.select_related("driver").filter(id=arrear_id).first()
        if not arr or not is_branch_allowed(request.user, arr.driver.branch_id) or not is_category_allowed(request.user, arr.driver.ride_category_id):
            return Response({"detail": "Arrear not found."}, status=status.HTTP_404_NOT_FOUND)
        if arr.status == ArrearStatus.DISBURSED:
            return Response({"detail": "Disbursed arrears cannot be deleted."}, status=status.HTTP_409_CONFLICT)
        arr.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _serialize_reimbursement(c: ReimbursementClaim) -> dict:
    return {
        "id": c.id,
        "claim_code": c.claim_code,
        "driver_id": c.driver_id,
        "emp_code": f"DRV-{c.driver_id}",
        "driver_name": c.driver.name,
        "branch_id": c.driver.branch_id,
        "branch_name": c.driver.branch.name if c.driver.branch_id else "",
        "category_id": c.driver.ride_category_id,
        "category_name": c.driver.ride_category.name if c.driver.ride_category_id else "",
        "expense_type": c.expense_type,
        "bill_date": c.bill_date.isoformat() if c.bill_date else None,
        "description": c.description or "",
        "claimed_amount": float(c.claimed_amount),
        "approved_amount": float(c.approved_amount if c.approved_amount is not None else c.claimed_amount),
        "receipt_object_key": c.receipt_object_key or "",
        "has_receipt": bool(c.receipt_object_key),
        "payout_pay_month": c.payout_pay_month,
        "status": c.status,
    }


class ReimbursementListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = apply_branch_and_category_scope(
            ReimbursementClaim.objects.select_related("driver", "driver__branch", "driver__ride_category").order_by("-id"),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        )
        return Response([_serialize_reimbursement(c) for c in qs])

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        try:
            driver_id = int(request.data["driver_id"])
            claimed = Decimal(str(request.data["claimed_amount"]))
            payout_pay_month = int(request.data["payout_pay_month"])
        except (KeyError, TypeError, ValueError, InvalidOperation):
            return Response({"detail": "Valid driver_id, claimed_amount, and payout_pay_month are required."}, status=status.HTTP_400_BAD_REQUEST)
        drv = Driver.objects.select_related("branch", "ride_category").filter(id=driver_id).first()
        if not drv or not is_branch_allowed(request.user, drv.branch_id) or not is_category_allowed(request.user, drv.ride_category_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)
        bill_date = parse_iso_date(request.data.get("bill_date"), "bill_date") or date.today()
        raw_type = str(request.data.get("expense_type") or ExpenseType.OTHER).upper()
        exp_type = raw_type if raw_type in dict(ExpenseType.choices) else ExpenseType.OTHER
        approved = Decimal(str(request.data.get("approved_amount", claimed)))
        raw_status = str(request.data.get("status") or ClaimStatus.APPROVED).upper()
        st = raw_status if raw_status in dict(ClaimStatus.choices) else ClaimStatus.APPROVED
        code = (request.data.get("claim_code") or "").strip() or f"CLM-{drv.id}-{int(timezone.now().timestamp()) % 100000}"
        claim = ReimbursementClaim.objects.create(
            claim_code=code,
            driver=drv,
            expense_type=exp_type,
            bill_date=bill_date,
            claimed_amount=claimed,
            approved_amount=approved,
            receipt_object_key=(request.data.get("receipt_object_key") or "").strip() or None,
            payout_pay_month=payout_pay_month,
            status=st,
            approved_by=request.user if st == ClaimStatus.APPROVED else None,
        )
        try:
            from apps.payroll_processing.services import recompute_unlocked_payroll_for_driver
            recompute_unlocked_payroll_for_driver(drv.id)
        except Exception:
            pass
        return Response(_serialize_reimbursement(claim), status=status.HTTP_201_CREATED)


class ReimbursementDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def patch(self, request, claim_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        claim = ReimbursementClaim.objects.select_related("driver", "driver__branch", "driver__ride_category").filter(id=claim_id).first()
        if not claim or not is_branch_allowed(request.user, claim.driver.branch_id) or not is_category_allowed(request.user, claim.driver.ride_category_id):
            return Response({"detail": "Reimbursement claim not found."}, status=status.HTTP_404_NOT_FOUND)
        if claim.status == ClaimStatus.PAID:
            return Response({"detail": "Paid claims cannot be modified."}, status=status.HTTP_409_CONFLICT)
        if "expense_type" in request.data:
            raw_type = str(request.data["expense_type"]).upper()
            if raw_type in dict(ExpenseType.choices):
                claim.expense_type = raw_type
        if "bill_date" in request.data:
            parsed = parse_iso_date(request.data["bill_date"], "bill_date")
            if parsed:
                claim.bill_date = parsed
        if "claimed_amount" in request.data:
            claim.claimed_amount = Decimal(str(request.data["claimed_amount"]))
            if "approved_amount" not in request.data:
                claim.approved_amount = claim.claimed_amount
        if "approved_amount" in request.data:
            claim.approved_amount = Decimal(str(request.data["approved_amount"]))
        if "payout_pay_month" in request.data:
            claim.payout_pay_month = int(request.data["payout_pay_month"])
        if "status" in request.data and str(request.data["status"]).upper() in dict(ClaimStatus.choices):
            new_st = str(request.data["status"]).upper()
            claim.status = new_st
            if new_st == ClaimStatus.APPROVED:
                claim.approved_by = request.user
                if claim.approved_amount is None:
                    claim.approved_amount = claim.claimed_amount
        claim.save()
        try:
            from apps.payroll_processing.services import recompute_unlocked_payroll_for_driver
            recompute_unlocked_payroll_for_driver(claim.driver_id)
        except Exception:
            pass
        return Response(_serialize_reimbursement(claim))

    def delete(self, request, claim_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        claim = ReimbursementClaim.objects.select_related("driver").filter(id=claim_id).first()
        if not claim or not is_branch_allowed(request.user, claim.driver.branch_id) or not is_category_allowed(request.user, claim.driver.ride_category_id):
            return Response({"detail": "Reimbursement claim not found."}, status=status.HTTP_404_NOT_FOUND)
        if claim.status == ClaimStatus.PAID:
            return Response({"detail": "Paid claims cannot be deleted."}, status=status.HTTP_409_CONFLICT)
        drv_id = claim.driver_id
        claim.delete()
        try:
            from apps.payroll_processing.services import recompute_unlocked_payroll_for_driver
            recompute_unlocked_payroll_for_driver(drv_id)
        except Exception:
            pass
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReimbursementReceiptView(APIView):
    """GET /v1/admin/payroll/reimbursements/<claim_id>/receipt — stream stored receipt file to scoped admin."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, claim_id: int):
        if not (has_perm(request.user, "view_payroll_inputs") or has_perm(request.user, "edit_payroll_inputs")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        claim = ReimbursementClaim.objects.select_related("driver").filter(id=claim_id).first()
        if not claim or not is_branch_allowed(request.user, claim.driver.branch_id) or not is_category_allowed(request.user, claim.driver.ride_category_id):
            return Response({"detail": "Reimbursement claim not found."}, status=status.HTTP_404_NOT_FOUND)
        if not claim.receipt_object_key:
            return Response({"detail": "No receipt attached to this claim."}, status=status.HTTP_404_NOT_FOUND)

        from django.core.files.storage import default_storage
        from django.http import FileResponse
        import mimetypes

        if not default_storage.exists(claim.receipt_object_key):
            return Response({"detail": "Receipt file not found in storage."}, status=status.HTTP_404_NOT_FOUND)

        ctype, _ = mimetypes.guess_type(claim.receipt_object_key)
        return FileResponse(
            default_storage.open(claim.receipt_object_key, "rb"),
            content_type=ctype or "application/octet-stream",
        )


def _serialize_settlement(s: FinalSettlement) -> dict:
    return {
        "id": s.id,
        "driver_id": s.driver_id,
        "emp_code": f"DRV-{s.driver_id}",
        "driver_name": s.driver.name,
        "branch_id": s.driver.branch_id,
        "branch_name": s.driver.branch.name if s.driver.branch_id else "",
        "category_id": s.driver.ride_category_id,
        "category_name": s.driver.ride_category.name if s.driver.ride_category_id else "",
        "leaving_date": s.leaving_date.isoformat() if s.leaving_date else None,
        "settlement_date": s.settlement_date.isoformat() if s.settlement_date else None,
        "earned_salary": float(s.earned_salary),
        "gratuity": float(s.gratuity),
        "leave_encashment": float(s.leave_encashment),
        "deductions": float(s.deductions),
        "net_pay": float(s.net_pay),
        "is_locked": s.is_locked,
        "processed_at": s.processed_at.isoformat() if s.processed_at else None,
    }


class FinalSettlementListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = apply_branch_and_category_scope(
            FinalSettlement.objects.select_related("driver", "driver__branch", "driver__ride_category").order_by("-id"),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
            requested_branch_id=request.query_params.get("branch_id"),
        )
        return Response([_serialize_settlement(s) for s in qs])

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        try:
            driver_id = int(request.data["driver_id"])
            earned = Decimal(str(request.data.get("earned_salary", 0)))
            gratuity = Decimal(str(request.data.get("gratuity", 0)))
            leave_enc = Decimal(str(request.data.get("leave_encashment", 0)))
            deductions = Decimal(str(request.data.get("deductions", 0)))
        except (KeyError, TypeError, ValueError, InvalidOperation):
            return Response({"detail": "Valid driver_id and amounts are required."}, status=status.HTTP_400_BAD_REQUEST)
        drv = Driver.objects.select_related("branch", "ride_category").filter(id=driver_id).first()
        if not drv or not is_branch_allowed(request.user, drv.branch_id) or not is_category_allowed(request.user, drv.ride_category_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)
        if FinalSettlement.objects.filter(driver=drv).exists():
            return Response({"detail": "Final settlement already exists for this driver."}, status=status.HTTP_409_CONFLICT)
        leaving_date = parse_iso_date(request.data.get("leaving_date"), "leaving_date") or date.today()
        settlement_date = parse_iso_date(request.data.get("settlement_date"), "settlement_date")
        net_pay = earned + gratuity + leave_enc - deductions
        s = FinalSettlement.objects.create(
            driver=drv,
            leaving_date=leaving_date,
            settlement_date=settlement_date,
            earned_salary=earned,
            gratuity=gratuity,
            leave_encashment=leave_enc,
            deductions=deductions,
            net_pay=net_pay,
            is_locked=bool(request.data.get("is_locked", False)),
            processed_by=request.user,
            processed_at=timezone.now(),
        )
        return Response(_serialize_settlement(s), status=status.HTTP_201_CREATED)


class FinalSettlementDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def patch(self, request, settlement_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        s = FinalSettlement.objects.select_related("driver", "driver__branch", "driver__ride_category").filter(id=settlement_id).first()
        if not s or not is_branch_allowed(request.user, s.driver.branch_id) or not is_category_allowed(request.user, s.driver.ride_category_id):
            return Response({"detail": "Settlement not found."}, status=status.HTTP_404_NOT_FOUND)
        if s.is_locked:
            return Response({"detail": "Locked settlements cannot be modified."}, status=status.HTTP_409_CONFLICT)
        if "leaving_date" in request.data:
            d = parse_iso_date(request.data["leaving_date"], "leaving_date")
            if d:
                s.leaving_date = d
        if "settlement_date" in request.data:
            s.settlement_date = parse_iso_date(request.data["settlement_date"], "settlement_date")
        for fld in ("earned_salary", "gratuity", "leave_encashment", "deductions"):
            if fld in request.data:
                setattr(s, fld, Decimal(str(request.data[fld])))
        s.net_pay = s.earned_salary + s.gratuity + s.leave_encashment - s.deductions
        if "is_locked" in request.data:
            s.is_locked = bool(request.data["is_locked"])
        s.save()
        return Response(_serialize_settlement(s))

    def delete(self, request, settlement_id: int):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        s = FinalSettlement.objects.select_related("driver").filter(id=settlement_id).first()
        if not s or not is_branch_allowed(request.user, s.driver.branch_id) or not is_category_allowed(request.user, s.driver.ride_category_id):
            return Response({"detail": "Settlement not found."}, status=status.HTTP_404_NOT_FOUND)
        if s.is_locked:
            return Response({"detail": "Locked settlements cannot be deleted."}, status=status.HTTP_409_CONFLICT)
        s.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
