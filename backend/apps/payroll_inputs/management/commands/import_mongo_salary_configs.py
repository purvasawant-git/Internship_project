from decimal import Decimal, InvalidOperation
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.core.mongo import get_mongo_db, is_mongo_available
from apps.drivers.models import Driver
from apps.payroll_inputs.models import DriverSalaryPackage


def _dec(val, default="0.00") -> Decimal:
    if val is None or val == "":
        return Decimal(default)
    try:
        d = Decimal(str(val))
        return d if d >= Decimal("0") else Decimal(default)
    except (InvalidOperation, TypeError, ValueError):
        return Decimal(default)


def _extract_mongo_salary_fields(doc: dict) -> dict[str, Decimal]:
    comps = doc.get("components") or {}
    earnings = comps.get("earnings") or {}
    overtime = comps.get("overtime") or {}
    conv_raw = earnings.get("conveyance")
    if conv_raw is None:
        conv_raw = earnings.get("convenience")
    return {
        "basic": _dec(earnings.get("basic")),
        "hra": _dec(earnings.get("hra")),
        "convenience": _dec(conv_raw),
        "other_allowance": _dec(earnings.get("other_allowance")),
        "overtime_rate": _dec(overtime.get("ot_rate_per_hour")),
    }


class Command(BaseCommand):
    help = "One-time idempotent import of MongoDB salary_configs (scope='driver') into PostgreSQL DriverSalaryPackage."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview changes, mismatches, and category-only fallback drivers without writing to PostgreSQL.",
        )

    def handle(self, *args, **options):
        dry_run = bool(options.get("dry_run"))
        if not is_mongo_available():
            self.stderr.write(self.style.ERROR("MongoDB is not reachable. Aborting."))
            return

        col = get_mongo_db()["salary_configs"]
        driver_docs_raw = list(
            col.find({"scope": "driver", "is_active": True}).sort("effective_from", -1)
        )
        # Keep most recent active doc per driver scope_id
        driver_docs: dict[int, dict] = {}
        for doc in driver_docs_raw:
            sid = doc.get("scope_id")
            if sid is not None and int(sid) not in driver_docs:
                driver_docs[int(sid)] = doc

        cat_docs_raw = list(
            col.find({"scope": "category", "is_active": True}).sort("effective_from", -1)
        )
        category_docs: dict[int, dict] = {}
        for doc in cat_docs_raw:
            sid = doc.get("scope_id")
            if sid is not None and int(sid) not in category_docs:
                category_docs[int(sid)] = doc

        existing_pkgs = {
            p.driver_id: p
            for p in DriverSalaryPackage.objects.select_related("driver").filter(effective_to__isnull=True)
        }
        active_drivers = {
            d.id: d
            for d in Driver.objects.select_related("ride_category", "branch").filter(is_active=True)
        }

        created_count = 0
        updated_count = 0
        skipped_missing_driver = 0
        mismatches: list[str] = []

        fields = ("basic", "hra", "convenience", "other_allowance", "overtime_rate")

        with transaction.atomic():
            for driver_id, doc in sorted(driver_docs.items()):
                drv = Driver.objects.filter(id=driver_id).first()
                if not drv:
                    skipped_missing_driver += 1
                    self.stdout.write(f"SKIP missing driver_id={driver_id}")
                    continue

                mongo_vals = _extract_mongo_salary_fields(doc)
                pkg = existing_pkgs.get(driver_id)

                if pkg is None:
                    created_count += 1
                    self.stdout.write(
                        f"{'[DRY-RUN] ' if dry_run else ''}CREATE Driver {driver_id} ({drv.name}): {mongo_vals}"
                    )
                    if not dry_run:
                        DriverSalaryPackage.objects.create(driver=drv, **mongo_vals)
                    continue

                changed_fields: list[str] = []
                for f in fields:
                    pg_val = Decimal(str(getattr(pkg, f) or "0"))
                    m_val = mongo_vals[f]
                    if pg_val <= Decimal("0") and m_val > Decimal("0"):
                        setattr(pkg, f, m_val)
                        changed_fields.append(f"{f}: 0 -> {m_val}")
                    elif pg_val > Decimal("0") and m_val != pg_val:
                        mismatches.append(
                            f"MISMATCH Driver {driver_id} ({drv.name}) {f}: PG={pg_val} vs Mongo={m_val} (kept PG)"
                        )

                if changed_fields:
                    updated_count += 1
                    self.stdout.write(
                        f"{'[DRY-RUN] ' if dry_run else ''}FILL Driver {driver_id} ({drv.name}): {', '.join(changed_fields)}"
                    )
                    if not dry_run:
                        pkg.save(update_fields=[f.split(":")[0] for f in changed_fields] + ["updated_at"])

            if dry_run:
                transaction.set_rollback(True)

        # Report active drivers who currently get salary ONLY through a scope="category" doc
        category_only_drivers: list[str] = []
        for did, drv in sorted(active_drivers.items()):
            if did not in driver_docs and drv.ride_category_id and drv.ride_category_id in category_docs:
                cat_vals = _extract_mongo_salary_fields(category_docs[drv.ride_category_id])
                cat_name = drv.ride_category.name if drv.ride_category else str(drv.ride_category_id)
                category_only_drivers.append(
                    f"CATEGORY-ONLY Driver {did} ({drv.name}) | Category={cat_name} ({drv.ride_category_id}) | "
                    f"basic={cat_vals['basic']}, hra={cat_vals['hra']}, conveyance={cat_vals['convenience']}, "
                    f"other_allowance={cat_vals['other_allowance']}, ot_rate={cat_vals['overtime_rate']}"
                )

        self.stdout.write("\n=== IMPORT SUMMARY ===")
        self.stdout.write(f"Mode: {'DRY-RUN (no writes)' if dry_run else 'LIVE'}")
        self.stdout.write(f"Created packages: {created_count}")
        self.stdout.write(f"Filled zero/missing fields: {updated_count}")
        self.stdout.write(f"Skipped (no Driver row): {skipped_missing_driver}")
        self.stdout.write(f"Mismatches (kept PostgreSQL): {len(mismatches)}")
        for m in mismatches:
            self.stdout.write(self.style.WARNING(m))

        self.stdout.write(
            f"Active drivers relying ONLY on scope='category' in Mongo: {len(category_only_drivers)}"
        )
        for line in category_only_drivers:
            self.stdout.write(self.style.WARNING(line))
