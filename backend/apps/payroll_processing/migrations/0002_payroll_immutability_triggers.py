from django.db import migrations


TRIGGER_SQL = """
-- 1. payroll_runs immutability trigger
CREATE OR REPLACE FUNCTION fn_guard_payroll_run() RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.status IN ('LOCKED', 'PUBLISHED', 'PAID') THEN
            RAISE EXCEPTION 'Cannot delete % payroll run %', OLD.status, OLD.id;
        END IF;
        RETURN OLD;
    END IF;

    IF OLD.status IN ('LOCKED', 'PUBLISHED', 'PAID') THEN
        IF NOT (
            (OLD.status = 'LOCKED' AND NEW.status = 'PUBLISHED') OR
            (OLD.status = 'PUBLISHED' AND NEW.status = 'PAID') OR
            (OLD.status = NEW.status)
        ) THEN
            RAISE EXCEPTION 'Invalid status transition from % to % on payroll_run %', OLD.status, NEW.status, OLD.id;
        END IF;

        IF (NEW.pay_month IS DISTINCT FROM OLD.pay_month)
            OR (NEW.branch_id IS DISTINCT FROM OLD.branch_id)
            OR (NEW.payroll_group_id IS DISTINCT FROM OLD.payroll_group_id)
            OR (NEW.total_drivers IS DISTINCT FROM OLD.total_drivers)
            OR (NEW.total_gross IS DISTINCT FROM OLD.total_gross)
            OR (NEW.total_deductions IS DISTINCT FROM OLD.total_deductions)
            OR (NEW.total_net_pay IS DISTINCT FROM OLD.total_net_pay)
            OR (NEW.locked_by IS DISTINCT FROM OLD.locked_by)
            OR (NEW.locked_at IS DISTINCT FROM OLD.locked_at)
            OR (NEW.created_by IS DISTINCT FROM OLD.created_by) THEN
            RAISE EXCEPTION 'Cannot modify totals or metadata on % payroll run %', OLD.status, OLD.id;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_guard_payroll_run
    BEFORE UPDATE OR DELETE ON payroll_runs
    FOR EACH ROW EXECUTE FUNCTION fn_guard_payroll_run();


-- 2. payroll_lines immutability trigger
CREATE OR REPLACE FUNCTION fn_guard_payroll_line() RETURNS TRIGGER AS $$
DECLARE
    v_status VARCHAR(20);
BEGIN
    SELECT status INTO v_status FROM payroll_runs WHERE id = COALESCE(NEW.run_id, OLD.run_id);

    IF v_status IN ('LOCKED', 'PUBLISHED', 'PAID') THEN
        IF TG_OP IN ('INSERT', 'DELETE') THEN
            RAISE EXCEPTION 'Cannot % payroll_line for % payroll run', TG_OP, v_status;
        END IF;

        IF (NEW.run_id IS DISTINCT FROM OLD.run_id)
            OR (NEW.pay_month IS DISTINCT FROM OLD.pay_month)
            OR (NEW.driver_id IS DISTINCT FROM OLD.driver_id)
            OR (NEW.branch_id IS DISTINCT FROM OLD.branch_id)
            OR (NEW.ride_category_id IS DISTINCT FROM OLD.ride_category_id)
            OR (NEW.days_pay IS DISTINCT FROM OLD.days_pay)
            OR (NEW.att_gross_pay IS DISTINCT FROM OLD.att_gross_pay)
            OR (NEW.extra_allowances_total IS DISTINCT FROM OLD.extra_allowances_total)
            OR (NEW.total_ot IS DISTINCT FROM OLD.total_ot)
            OR (NEW.total_gross_payout IS DISTINCT FROM OLD.total_gross_payout)
            OR (NEW.total_deductions IS DISTINCT FROM OLD.total_deductions)
            OR (NEW.net_pay IS DISTINCT FROM OLD.net_pay)
            OR (NEW.package_snapshot IS DISTINCT FROM OLD.package_snapshot)
            OR (NEW.attendance_snapshot IS DISTINCT FROM OLD.attendance_snapshot)
            OR (NEW.is_stopped IS DISTINCT FROM OLD.is_stopped)
            OR (NEW.is_manually_edited IS DISTINCT FROM OLD.is_manually_edited) THEN
            RAISE EXCEPTION 'Only payment_status and utr_reference may change on % payroll_line %', v_status, OLD.id;
        END IF;
    END IF;
    RETURN COALESCE(NEW, OLD);
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_guard_payroll_line
    BEFORE INSERT OR UPDATE OR DELETE ON payroll_lines
    FOR EACH ROW EXECUTE FUNCTION fn_guard_payroll_line();


-- 3. Child tables (payroll_extra_allowances, payroll_deduction_entries)
CREATE OR REPLACE FUNCTION fn_guard_payroll_child() RETURNS TRIGGER AS $$
DECLARE
    v_status VARCHAR(20);
BEGIN
    SELECT status INTO v_status FROM payroll_runs WHERE id = COALESCE(NEW.run_id, OLD.run_id);
    IF v_status IN ('LOCKED', 'PUBLISHED', 'PAID') THEN
        RAISE EXCEPTION 'Cannot % child row on % payroll run', TG_OP, v_status;
    END IF;
    RETURN COALESCE(NEW, OLD);
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_guard_payroll_extra_allowances
    BEFORE INSERT OR UPDATE OR DELETE ON payroll_extra_allowances
    FOR EACH ROW EXECUTE FUNCTION fn_guard_payroll_child();

CREATE TRIGGER trg_guard_payroll_deduction_entries
    BEFORE INSERT OR UPDATE OR DELETE ON payroll_deduction_entries
    FOR EACH ROW EXECUTE FUNCTION fn_guard_payroll_child();


-- 4. loan_repayment_schedule tied to a locked run
CREATE OR REPLACE FUNCTION fn_guard_loan_schedule() RETURNS TRIGGER AS $$
DECLARE
    v_run_id BIGINT;
    v_status VARCHAR(20);
BEGIN
    v_run_id := COALESCE(NEW.payroll_run_id, OLD.payroll_run_id);
    IF v_run_id IS NOT NULL THEN
        SELECT status INTO v_status FROM payroll_runs WHERE id = v_run_id;
        IF v_status IN ('LOCKED', 'PUBLISHED', 'PAID') THEN
            RAISE EXCEPTION 'Cannot % loan_repayment_schedule tied to % payroll run %', TG_OP, v_status, v_run_id;
        END IF;
    END IF;
    RETURN COALESCE(NEW, OLD);
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_guard_loan_schedule
    BEFORE INSERT OR UPDATE OR DELETE ON loan_repayment_schedule
    FOR EACH ROW EXECUTE FUNCTION fn_guard_loan_schedule();


-- 5. payroll_stage_log append-only trigger
CREATE OR REPLACE FUNCTION fn_guard_payroll_stage_log() RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'payroll_stage_log is append-only (% blocked)', TG_OP;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_guard_payroll_stage_log
    BEFORE UPDATE OR DELETE ON payroll_stage_log
    FOR EACH ROW EXECUTE FUNCTION fn_guard_payroll_stage_log();
"""

DROP_TRIGGER_SQL = """
DROP TRIGGER IF EXISTS trg_guard_payroll_run ON payroll_runs;
DROP FUNCTION IF EXISTS fn_guard_payroll_run();
DROP TRIGGER IF EXISTS trg_guard_payroll_line ON payroll_lines;
DROP FUNCTION IF EXISTS fn_guard_payroll_line();
DROP TRIGGER IF EXISTS trg_guard_payroll_extra_allowances ON payroll_extra_allowances;
DROP TRIGGER IF EXISTS trg_guard_payroll_deduction_entries ON payroll_deduction_entries;
DROP FUNCTION IF EXISTS fn_guard_payroll_child();
DROP TRIGGER IF EXISTS trg_guard_loan_schedule ON loan_repayment_schedule;
DROP FUNCTION IF EXISTS fn_guard_loan_schedule();
DROP TRIGGER IF EXISTS trg_guard_payroll_stage_log ON payroll_stage_log;
DROP FUNCTION IF EXISTS fn_guard_payroll_stage_log();
"""


def apply_triggers(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(TRIGGER_SQL, params=None)


def remove_triggers(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(DROP_TRIGGER_SQL, params=None)


class Migration(migrations.Migration):

    dependencies = [
        ("payroll_processing", "0001_initial"),
        ("payroll_inputs", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(apply_triggers, reverse_code=remove_triggers),
    ]
