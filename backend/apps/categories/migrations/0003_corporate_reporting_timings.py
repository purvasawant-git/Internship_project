from decimal import Decimal
from django.db import migrations


def _calc_reporting_to(reporting_from, duty_hours):
    if not reporting_from or duty_hours is None:
        return None
    try:
        hh, mm = map(int, str(reporting_from).strip().split(":"))
        total_mins = (hh * 60 + mm + int(round(float(duty_hours) * 60))) % (24 * 60)
        return f"{total_mins // 60:02d}:{total_mins % 60:02d}"
    except Exception:
        return None


def backfill_corporate_reporting_timings(apps, schema_editor):
    RideCategory = apps.get_model("categories", "RideCategory")
    for cat in RideCategory.objects.all():
        changed = False
        rep_from = (cat.reporting_from or "").strip()
        if not rep_from or rep_from == "—":
            cat.reporting_from = "09:00"
            changed = True
        if cat.duty_hours is None:
            cat.duty_hours = Decimal("9.50")
            if not cat.working_hours_display:
                cat.working_hours_display = "9 h 30 m"
            changed = True
        rep_to = (cat.reporting_to or "").strip()
        if not rep_to or rep_to == "—":
            computed = _calc_reporting_to(cat.reporting_from, cat.duty_hours)
            if computed:
                cat.reporting_to = computed
                changed = True
        if changed:
            cat.save(
                update_fields=[
                    "reporting_from",
                    "reporting_to",
                    "duty_hours",
                    "working_hours_display",
                ]
            )


class Migration(migrations.Migration):

    dependencies = [
        ("categories", "0002_ridecategory_deactivated_by_branch"),
    ]

    operations = [
        migrations.RunPython(backfill_corporate_reporting_timings, migrations.RunPython.noop),
    ]
