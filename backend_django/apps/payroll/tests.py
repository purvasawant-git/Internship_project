from datetime import date
from decimal import Decimal
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import AdminRole, AdminUser, Branch
from apps.accounts.security import hash_password
from apps.attendance.models import AttendanceMaster
from apps.drivers.models import Driver
from apps.payroll.models import Loan, LoanStatus
from apps.payroll.services import calculate_pt


class FlexiblePayrollAndLoanTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="Mumbai")
        self.driver = Driver.objects.create(
            name="Ramesh",
            mobile="9876543210",
            password_hash=hash_password("Driver@123"),
            branch=self.b1,
            must_change_password=False,
        )
        self.admin = AdminUser.objects.create(
            name="Super",
            email="super@autoriders.in",
            password_hash=hash_password("Super@123"),
            role=AdminRole.SUPER_ADMIN,
        )
        res = self.client.post("/v1/admin/auth/login", {"email": "super@autoriders.in", "password": "Super@123"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

    def test_pt_slabs_including_maharashtra_february(self):
        self.assertEqual(calculate_pt(Decimal("22000"), "Maharashtra", "Female", 1), Decimal("0.00"))
        self.assertEqual(calculate_pt(Decimal("26000"), "Maharashtra", "Male", 1), Decimal("200.00"))
        self.assertEqual(calculate_pt(Decimal("26000"), "Maharashtra", "Male", 2), Decimal("300.00"))

    def test_custom_salary_components_loan_deduction_and_auto_close(self):
        # 1. Add custom earning & percent-of-basic components
        c_basic = self.client.post(
            "/v1/admin/payroll/components",
            {"name": "Basic", "code": "BASIC", "component_type": "EARNING", "calc_type": "FIXED"},
            format="json",
        ).json()
        c_hra = self.client.post(
            "/v1/admin/payroll/components",
            {"name": "HRA", "code": "HRA", "component_type": "EARNING", "calc_type": "PERCENT_OF_BASIC"},
            format="json",
        ).json()

        # Assign Basic = 30000, HRA = 20% of Basic (6000)
        res_sal = self.client.put(
            f"/v1/admin/payroll/drivers/{self.driver.id}/salary",
            {
                "state": "Maharashtra",
                "gender": "Male",
                "components": [
                    {"component_id": c_basic["id"], "amount": "30000.00"},
                    {"component_id": c_hra["id"], "amount": "20.00"},
                ],
            },
            format="json",
        )
        self.assertEqual(res_sal.status_code, 200)

        # 2. Create a 1-installment loan with 12% FLAT interest -> principal 10000 + 100 interest = 10100
        res_loan = self.client.post(
            "/v1/admin/payroll/loans",
            {
                "driver_id": self.driver.id,
                "principal": "10000.00",
                "interest_rate": "12.00",
                "interest_type": "FLAT",
                "installments": 1,
                "disbursed_date": "2026-09-15",
            },
            format="json",
        )
        self.assertEqual(res_loan.status_code, 201)
        loan_id = res_loan.json()["id"]
        self.assertEqual(res_loan.json()["monthly_emi"], 10100.0)

        # 3. Mark full 31 days present in Oct 2026
        for day in range(1, 32):
            AttendanceMaster.objects.create(driver=self.driver, date=date(2026, 10, day), status="present")

        # 4. Run October 2026 payroll
        res_run = self.client.post("/v1/admin/payroll/runs", {"month": "2026-10", "branch_id": self.b1.id}, format="json")
        self.assertEqual(res_run.status_code, 201)
        run_id = res_run.json()["id"]

        detail = self.client.get(f"/v1/admin/payroll/runs/{run_id}").json()
        li = detail["line_items"][0]
        self.assertEqual(li["gross_pay"], 36000.0)
        self.assertEqual(li["pf_employee"], 3600.0)
        self.assertEqual(li["professional_tax"], 200.0)
        self.assertEqual(li["loan_deduction"], 10100.0)
        self.assertEqual(li["net_pay"], 22100.0)  # 36000 - (3600 + 200 + 10100)

        # Loan must auto-close when balance hits 0
        loan = Loan.objects.get(id=loan_id)
        self.assertEqual(loan.status, LoanStatus.CLOSED)
        self.assertEqual(loan.balance, Decimal("0.00"))

        # Lock payroll and verify reprocessing is blocked
        self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run_id}/lock").status_code, 200)
        self.assertEqual(
            self.client.post("/v1/admin/payroll/runs", {"month": "2026-10", "branch_id": self.b1.id}, format="json").status_code,
            409,
        )
