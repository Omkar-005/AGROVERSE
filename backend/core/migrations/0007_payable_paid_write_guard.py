"""`amount_paid` is trigger-maintained; never write it directly.

The payment trigger (0006) is only correct while it is the sole writer of `core_payable.amount_paid`.
A backfill or a data fix that set it by hand would break the invariant silently, so the database
refuses: a row may be inserted only with amount_paid = 0, and an UPDATE that changes amount_paid is
rejected unless it is issued from inside another trigger (`pg_trigger_depth() >= 2`: the payment
trigger is depth 1, and the guard it fires is depth 2). A stale in-memory object saved back with an
old amount_paid is caught the same way."""

from django.db import migrations

FORWARD = """
CREATE FUNCTION core_payable_guard_paid() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.amount_paid <> 0 THEN
      RAISE EXCEPTION 'amount_paid is trigger-maintained; never write it directly'
        USING ERRCODE = '23000';
    END IF;
  ELSIF NEW.amount_paid IS DISTINCT FROM OLD.amount_paid AND pg_trigger_depth() < 2 THEN
    RAISE EXCEPTION 'amount_paid is trigger-maintained; never write it directly'
      USING ERRCODE = '23000';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER core_payable_guard_paid
BEFORE INSERT OR UPDATE ON core_payable
FOR EACH ROW EXECUTE FUNCTION core_payable_guard_paid();

COMMENT ON COLUMN core_payable.amount_paid IS
  'Trigger-maintained from core_payment rows. Never write it directly.';
"""
BACKWARD = """
DROP TRIGGER IF EXISTS core_payable_guard_paid ON core_payable;
DROP FUNCTION IF EXISTS core_payable_guard_paid();
COMMENT ON COLUMN core_payable.amount_paid IS NULL;
"""


class Migration(migrations.Migration):
    dependencies = [("core", "0006_payment_trigger")]
    operations = [migrations.RunSQL(FORWARD, BACKWARD)]
