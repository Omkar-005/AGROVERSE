from coordination import dispatcher

from . import services

NAME = "fasalmitra.record_confirmed_order"


def on_order_confirmed(event) -> None:
    services.record_confirmed_order(event.payload["order_id"])


def register() -> None:
    """Idempotent: safe to call again after a test cleared the registry."""
    if not any(n == NAME for n, _ in dispatcher.handlers_for("order.confirmed")):
        dispatcher.register_handler("order.confirmed", NAME, on_order_confirmed)
