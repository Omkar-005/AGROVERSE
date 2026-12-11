"""`Payable.amount_paid` is maintained by the database, from the payment rows, on insert, update and
delete. It is adjusted incrementally (not recomputed with a SUM) so that two concurrent payments on
one payable cannot both read the same stale total: the UPDATE takes the row lock and applies its
delta to the latest committed value. The CHECK `payable_not_overpaid` then rejects any change that
would take the paid amount above the amount due, whatever code path made it."""

from django.db import migrations

FORWARD = """
CREATE FUNCTION core_payment_sync_paid() RETURNS trigger AS $$
BEGIN
  IF TG_OP IN ('UPDATE', 'DELETE') THEN
    UPDATE core_payable SET amount_paid = amount_paid - OLD.amount WHERE id = OLD.payable_id;
  END IF;
  IF TG_OP IN ('INSERT', 'UPDATE') THEN
    UPDATE core_payable SET amount_paid = amount_paid + NEW.amount WHERE id = NEW.payable_id;
  END IF;
  RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER core_payment_sync_paid
AFTER INSERT OR UPDATE OF amount, payable_id OR DELETE ON core_payment
FOR EACH ROW EXECUTE FUNCTION core_payment_sync_paid();
"""
BACKWARD = """
DROP TRIGGER IF EXISTS core_payment_sync_paid ON core_payment;
DROP FUNCTION IF EXISTS core_payment_sync_paid();
"""


class Migration(migrations.Migration):
    dependencies = [("core", "0005_payable_payment")]
    operations = [migrations.RunSQL(FORWARD, BACKWARD)]
