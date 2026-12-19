from datetime import date
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import Branch
from apps.chauffeur_management.attendance.models import HolidayList


class HolidayConstraintPostgresTests(TestCase):
    def setUp(self):
        self.b1 = Branch.objects.create(name="Mumbai", state="Maharashtra")

    def test_nulls_distinct_false_blocks_duplicate_national_and_branch_holidays(self):
        HolidayList.objects.create(date=date(2026, 1, 26), name="Republic Day", is_national=True)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                HolidayList.objects.create(date=date(2026, 1, 26), name="Duplicate Republic Day", is_national=True)

        HolidayList.objects.create(date=date(2026, 5, 1), name="Maharashtra Day", branch=self.b1, is_national=False)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                HolidayList.objects.create(date=date(2026, 5, 1), name="Dup MH Day", branch=self.b1, is_national=False)

    def test_is_national_requires_null_branch_and_category(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                HolidayList.objects.create(date=date(2026, 8, 15), name="Bad National", branch=self.b1, is_national=True)
