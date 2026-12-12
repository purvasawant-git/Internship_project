from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.accounts.authentication import invalidate_admin_cache, invalidate_driver_cache
from apps.accounts.models import AdminUser
from apps.attendance.models import AttendanceConfig, DriverLeave, HolidayList
from apps.attendance.rulebook import evaluate_driver_day_attendance, invalidate_attendance_config_cache
from apps.categories.models import RideCategory
from apps.drivers.models import Driver


@receiver(post_save, sender=Driver)
def _on_driver_saved(sender, instance: Driver, **kwargs):
    invalidate_driver_cache(instance.id)


@receiver(post_save, sender=AdminUser)
def _on_admin_saved(sender, instance: AdminUser, **kwargs):
    invalidate_admin_cache(instance.id)


@receiver(post_save, sender=AttendanceConfig)
@receiver(post_delete, sender=AttendanceConfig)
def _on_config_changed(sender, instance: AttendanceConfig, **kwargs):
    invalidate_attendance_config_cache()


@receiver(post_save, sender=RideCategory)
def _on_category_saved(sender, instance: RideCategory, **kwargs):
    """Keep Driver denormalized category names synced & invalidate driver caches."""
    affected_ids = list(Driver.objects.filter(category=instance).values_list("id", flat=True))
    if affected_ids:
        Driver.objects.filter(id__in=affected_ids).update(
            ride_category=instance.name,
            default_category=instance.name,
        )
        for did in affected_ids:
            invalidate_driver_cache(did)


@receiver(post_save, sender=DriverLeave)
def _on_leave_saved(sender, instance: DriverLeave, **kwargs):
    """When a leave is created/approved, keep AttendanceMaster in sync automatically."""
    if instance.status == "approved":
        evaluate_driver_day_attendance(instance.driver, instance.date, force_reevaluate=False)


@receiver(post_save, sender=HolidayList)
def _on_holiday_saved(sender, instance: HolidayList, **kwargs):
    """When a holiday is added, re-evaluate active drivers in that branch (or all if global)."""
    qs = Driver.objects.select_related("category", "branch").filter(is_active=True)
    if instance.branch_id:
        qs = qs.filter(branch_id=instance.branch_id)
    for drv in qs.iterator(chunk_size=200):
        evaluate_driver_day_attendance(drv, instance.date, force_reevaluate=False)
