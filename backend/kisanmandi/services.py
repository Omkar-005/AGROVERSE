"""kisanmandi business rules. All state changes happen here, inside transactions.

Other modules call into this file (never models). Cross-module effects go out through the
coordination outbox (`order.confirmed`, `order.completed`).
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import F, Sum
from django.utils import timezone

from coordination import geo, scoring
from coordination.outbox import emit
from core import access, payments
from core.constants import RoleCode
from core.models import Payable, Payment
from core.money import MONEY, money  # noqa: F401  (re-exported for callers)
from core.notifications import notify_users

from .models import (
    Delivery,
    Listing,
    Offer,
    OfferRevision,
    Order,
    OrderEvent,
    OrderLine,
    ProcurementRequirement,
    SaleLot,
    SaleLotContribution,
)

MAX_ROUNDS = 20


class _MarketError(Exception):
    """Carries an optional machine-readable `code` (+ `params`) so the UI can show the message in
    the user's language. `str(exc)` stays the English fallback."""

    def __init__(self, message, code=None, **params):
        super().__init__(message)
        self.code = code
        self.params = params


class MarketConflict(_MarketError):
    """The request is valid but conflicts with current state (HTTP 409)."""


class MarketRuleError(_MarketError):
    """The request breaks a business rule (HTTP 400)."""


class MarketForbidden(_MarketError):
    """The caller may not do this (HTTP 403)."""


# ---- listings -------------------------------------------------------------------------------


def publish_listing(listing: Listing) -> Listing:
    if listing.status != Listing.DRAFT:
        raise MarketConflict("Only a draft listing can be published.")
    if not listing.photos.exists():
        raise MarketRuleError(
            "Add at least one photo of the produce before opening the listing.",
            code="listing_needs_photo",
        )
    listing.status = Listing.OPEN
    listing.save(update_fields=["status", "updated_at"])
    return listing


def close_listing(listing: Listing) -> Listing:
    if listing.status == Listing.CLOSED:
        raise MarketConflict("Listing is already closed.")
    with transaction.atomic():
        listing = Listing.objects.select_for_update().get(pk=listing.pk)
        if SaleLotContribution.objects.filter(listing=listing, lot_open=True).exists():
            raise MarketConflict("Listing is part of an open sale lot.", code="listing_in_open_lot")
        listing.status = Listing.CLOSED
        listing.save(update_fields=["status", "updated_at"])
    return listing


# ---- order state machine --------------------------------------------------------------------

SELLER, BUYER, EITHER = "seller", "buyer", "either"

# action -> (allowed from, to, who)
TRANSITIONS = {
    "confirm": ({Order.PENDING}, Order.CONFIRMED, SELLER),
    "dispatch": ({Order.CONFIRMED}, Order.DISPATCHED, SELLER),
    "deliver": ({Order.DISPATCHED}, Order.DELIVERED, SELLER),
    "complete": ({Order.DELIVERED}, Order.COMPLETED, BUYER),
    "cancel": ({Order.PENDING, Order.CONFIRMED}, Order.CANCELLED, EITHER),
}
# Outbox events other modules consume (fasalmitra reads order.confirmed in Phase 4).
EVENT_NAMES = {
    "confirm": "order.confirmed",
    "complete": "order.completed",
    "cancel": "order.cancelled",
}
MAIN_PATH = [Order.PENDING, Order.CONFIRMED, Order.DISPATCHED, Order.DELIVERED, Order.COMPLETED]


def party_of(order: Order, user) -> set[str]:
    """Which side(s) of the order this user is on. Empty set = not a party."""
    parties: set[str] = set()
    if order.buyer_id == user.id:
        parties.add(BUYER)
    lines = list(order.lines.select_related("listing__farmer"))
    if lines and all(line.listing.farmer.user_id == user.id for line in lines):
        parties.add(SELLER)
    if order.sale_lot_id and order.sale_lot.fpo.admin_id == user.id:
        parties.add(SELLER)
    return parties


def _sellers(order: Order) -> list:
    """The users on the selling side. A sale-lot order is sold by the FPO admin."""
    if order.sale_lot_id:
        return [order.sale_lot.fpo.admin]
    seen, users = set(), []
    for line in order.lines.select_related("listing__farmer__user"):
        u = line.listing.farmer.user
        if u.pk not in seen:
            seen.add(u.pk)
            users.append(u)
    return users


def _name(user) -> str:
    return user.name or user.username


def _order_params(order: Order, actor) -> dict:
    """What a reader needs to recognise the order: who, what, how much. No contact details."""
    line = order.lines.select_related("listing__crop", "unit").first()
    params = {"actor": _name(actor), "amount": str(order.total_amount)}
    if line is not None:
        params |= {
            "crop": line.listing.crop.code,
            "quantity": str(line.quantity.normalize()),
            "unit": line.unit.code,
        }
    return params


def _tell(kind, recipients, order: Order, actor, **extra) -> None:
    notify_users(
        kind, recipients, source_module="kisanmandi", link_id=order.id,
        params=_order_params(order, actor) | extra,
    )  # fmt: skip


def available_transitions(order: Order, user) -> list[dict]:
    """What this user can do to this order right now. The UI renders exactly this list."""
    parties = party_of(order, user)
    out = []
    for action, (sources, target, who) in TRANSITIONS.items():
        if order.status not in sources:
            continue
        if who != EITHER and who not in parties:
            continue
        if who == EITHER and not parties:
            continue
        out.append({"action": action, "to_status": target, "actor": who})
    return out


def _record(order, action, from_status, actor):
    OrderEvent.objects.create(
        order=order, action=action, from_status=from_status, to_status=order.status, actor=actor
    )


def _recompute_total(order: Order) -> None:
    total = order.lines.aggregate(t=Sum("line_total"))["t"] or Decimal("0")
    order.total_amount = money(total)
    order.save(update_fields=["total_amount", "updated_at"])
    if order.payable_id:  # keep the amount due in step; the database refuses to go below paid
        payments.sync_total(order.payable_id, order.total_amount)


def _make_line(order, listing, quantity, price) -> OrderLine:
    quantity = Decimal(quantity)
    return OrderLine.objects.create(
        order=order,
        listing=listing,
        quantity=quantity,
        unit=listing.unit,
        price_per_unit=money(price),
        line_total=money(quantity * Decimal(price)),
    )


def place_order(buyer, listing_id, quantity) -> Order:
    """Direct purchase at the listing's price. Starts pending; the seller confirms."""
    quantity = Decimal(quantity)
    if quantity <= 0:
        raise MarketRuleError("Quantity must be greater than zero.", code="quantity_positive")
    with transaction.atomic():
        listing = Listing.objects.select_for_update().get(pk=listing_id)
        if listing.status != Listing.OPEN:
            raise MarketRuleError(
                "This listing is not open for orders.", code="listing_not_open_orders"
            )
        if quantity > listing.available_quantity:
            raise MarketConflict("Not enough quantity available.", code="not_enough_quantity")
        order = Order.objects.create(buyer=buyer)
        _make_line(order, listing, quantity, listing.price_per_unit)
        _recompute_total(order)
        _record(order, "create", "", buyer)
        _tell("order.placed", [listing.farmer.user], order, buyer)
    return order


def _commit_lines(order: Order) -> None:
    """Take the row lock on every listing (in pk order, so two orders cannot deadlock), check
    availability, then increment committed_quantity. The CHECK constraint
    listing_committed_lte_quantity is the backstop if any of this is ever bypassed."""
    lines = list(order.lines.all())
    by_listing: dict = {}
    for line in lines:
        by_listing[line.listing_id] = by_listing.get(line.listing_id, Decimal("0")) + line.quantity
    locked = {
        listing.pk: listing
        for listing in Listing.objects.select_for_update().filter(pk__in=by_listing).order_by("pk")
    }
    for listing_id, qty in by_listing.items():
        listing = locked[listing_id]
        if listing.status != Listing.OPEN:
            raise MarketConflict(
                "A listing in this order is no longer open.", code="listing_no_longer_open"
            )
        if qty > listing.available_quantity:
            raise MarketConflict(
                "Not enough quantity left to confirm this order.",
                code="not_enough_quantity_to_confirm",
            )
    try:
        with transaction.atomic():
            for listing_id, qty in by_listing.items():
                Listing.objects.filter(pk=listing_id).update(
                    committed_quantity=F("committed_quantity") + qty
                )
    except IntegrityError as exc:  # the database refused: committed would exceed quantity
        raise MarketConflict(
            "Not enough quantity left to confirm this order.", code="not_enough_quantity_to_confirm"
        ) from exc
    OrderLine.objects.filter(order=order).update(committed=True)


def _release_lines(order: Order) -> None:
    committed = list(order.lines.filter(committed=True))
    if not committed:
        return
    ids = sorted({line.listing_id for line in committed})
    list(Listing.objects.select_for_update().filter(pk__in=ids).order_by("pk"))
    for line in committed:
        Listing.objects.filter(pk=line.listing_id).update(
            committed_quantity=F("committed_quantity") - line.quantity
        )
    OrderLine.objects.filter(order=order, committed=True).update(committed=False)


MAX_ADVANCE_PERCENT = 50
PHONE_VISIBLE_TO_BUYER = (Order.CONFIRMED, Order.DISPATCHED, Order.DELIVERED, Order.COMPLETED)


def advance_for(total, percent) -> Decimal:
    """The advance in rupees for a whole-number percentage of the total: DECIMAL, rounded once,
    half up, to the paisa. Never floats."""
    return money(Decimal(total) * Decimal(int(percent)) / Decimal(100))


def _set_advance(order: Order, percent) -> None:
    if isinstance(percent, bool) or int(percent) != percent:
        raise MarketRuleError("Advance must be a whole percentage.", code="advance_out_of_range")
    percent = int(percent)
    if not 0 <= percent <= MAX_ADVANCE_PERCENT:
        raise MarketRuleError(
            "Advance must be between 0 and 50 percent.", code="advance_out_of_range"
        )
    order.advance_percent = percent
    order.advance_amount = advance_for(order.total_amount, percent)
    order.save(update_fields=["advance_percent", "advance_amount", "updated_at"])


def ensure_advance_entry(order: Order, actor) -> tuple[Payment, bool]:
    """The advance as ONE entry in the shared payment ledger, so the order's paid total includes
    it. Safe to call again: the second call finds the first entry. Caller holds the order lock."""
    payable = _ensure_payable(order)
    try:
        return payments.record_advance(payable.pk, actor, order.advance_amount)
    except payments.PaymentExceedsTotal as exc:
        raise MarketConflict(str(exc), code=exc.code, **exc.params) from exc


def mark_advance_received(order_id, actor) -> Order:
    """The farmer says the advance reached them. Farmer only, once, and only if there is one."""
    with transaction.atomic():
        order = Order.objects.select_for_update(of=("self",)).get(pk=order_id)
        if SELLER not in party_of(order, actor) or actor.role_code != RoleCode.FARMER:
            raise MarketForbidden("Only the farmer selling this order can mark the advance.")
        if order.status not in (
            Order.CONFIRMED,
            Order.DISPATCHED,
            Order.DELIVERED,
            Order.COMPLETED,
        ):
            raise MarketConflict("The order is not confirmed.", code="advance_order_not_confirmed")
        if order.advance_amount <= 0:
            raise MarketRuleError("This order has no advance.", code="advance_none")
        if order.advance_received_at is not None:
            raise MarketConflict(
                "The advance is already marked as received.", code="advance_already_received"
            )
        order.advance_received_at = timezone.now()
        order.save(update_fields=["advance_received_at", "updated_at"])
        ensure_advance_entry(order, actor)  # same transaction: both happen or neither does
        OrderEvent.objects.create(
            order=order, action="advance_received", from_status=order.status,
            to_status=order.status, actor=actor,
        )  # fmt: skip
        _tell(
            "order.advance_received", [order.buyer], order, actor, amount=str(order.advance_amount)
        )
    return order


def transition(order_id, action: str, actor, **details) -> Order:
    """Apply one named action to an order. The only way an order's status changes."""
    if action not in TRANSITIONS:
        raise MarketRuleError(f"Unknown action {action}.")
    sources, target, who = TRANSITIONS[action]
    with transaction.atomic():
        order = (
            Order.objects.select_for_update(of=("self",))
            .select_related("sale_lot__fpo")
            .get(pk=order_id)
        )
        parties = party_of(order, actor) | ({"admin"} if access.is_admin(actor) else set())
        if not parties:
            raise MarketForbidden("You are not a party to this order.")
        if who != EITHER and who not in parties:
            raise MarketForbidden(f"Only the {who} can {action} this order.")
        if order.status not in sources:
            raise MarketConflict(f"Cannot {action} an order that is {order.status}.")
        previous = order.status
        if action == "confirm":
            _commit_lines(order)
            _set_advance(order, details.get("advance_percent", 0))
        elif action == "cancel":
            _release_lines(order)
        elif action == "dispatch":
            transporter = str(details.get("transporter", "")).strip()
            vehicle = str(details.get("vehicle_number", "")).strip()
            if not transporter or not vehicle:
                raise MarketRuleError(
                    "Enter the transporter and the vehicle number before marking it dispatched.",
                    code="dispatch_details_required",
                )
            details = {**details, "transporter": transporter, "vehicle_number": vehicle}
            Delivery.objects.update_or_create(
                order=order,
                defaults={
                    "transporter": details.get("transporter", ""),
                    "vehicle_number": details.get("vehicle_number", ""),
                    "notes": details.get("notes", ""),
                    "dispatched_at": timezone.now(),
                },
            )
        elif action == "deliver":
            Delivery.objects.update_or_create(
                order=order, defaults={"delivered_at": timezone.now()}
            )
        order.status = target
        order.save(update_fields=["status", "updated_at"])
        _record(order, action, previous, actor)
        if action in EVENT_NAMES:
            emit(
                EVENT_NAMES[action],
                "kisanmandi",
                {"order_id": str(order.id), "buyer_id": str(order.buyer_id)},
                aggregate_type="Order",
                aggregate_id=order.id,
            )
        # Tell the other side. The buyer hears about the seller's steps; the seller hears that
        # the buyer received it; on a cancel it is whoever did not cancel.
        kind = {
            "confirm": "order.confirmed", "dispatch": "order.dispatched",
            "deliver": "order.delivered", "complete": "order.completed",
            "cancel": "order.cancelled",
        }[action]  # fmt: skip
        if actor.id == order.buyer_id:
            audience = _sellers(order)
        else:
            audience = [order.buyer]
        _tell(kind, [u for u in audience if u.pk != actor.pk], order, actor)
    return order


# ---- offers ---------------------------------------------------------------------------------


def _offer_party(offer: Offer, user) -> str | None:
    if offer.buyer_id == user.id:
        return OfferRevision.BUYER
    if offer.listing.farmer.user_id == user.id:
        return OfferRevision.SELLER
    return None


def _offer_params(offer: Offer, actor) -> dict:
    listing = offer.listing
    return {
        "actor": _name(actor), "crop": listing.crop.code, "unit": listing.unit.code,
    }  # fmt: skip


def open_offer(buyer, listing_id, quantity, price, note="") -> Offer:
    quantity, price = Decimal(quantity), Decimal(price)
    if quantity <= 0 or price < 0:
        raise MarketRuleError("Quantity must be positive and price cannot be negative.")
    with transaction.atomic():
        listing = Listing.objects.select_for_update().get(pk=listing_id)
        if listing.status != Listing.OPEN:
            raise MarketRuleError(
                "This listing is not open for offers.", code="listing_not_open_offers"
            )
        if quantity > listing.available_quantity:
            raise MarketConflict(
                "Offer quantity exceeds what is available.", code="offer_exceeds_available"
            )
        try:
            with transaction.atomic():
                offer = Offer.objects.create(listing=listing, buyer=buyer)
        except IntegrityError as exc:
            raise MarketConflict(
                "You already have an open offer on this listing.", code="duplicate_open_offer"
            ) from exc
        OfferRevision.objects.create(
            offer=offer, round=1, by=OfferRevision.BUYER, quantity=quantity,
            price_per_unit=money(price), note=note,
        )  # fmt: skip
        notify_users(
            "offer.received", [listing.farmer.user], source_module="kisanmandi",
            link_id=offer.id, params=_offer_params(offer, buyer),
        )  # fmt: skip
    return offer


def counter_offer(offer_id, actor, quantity, price, note="") -> Offer:
    quantity, price = Decimal(quantity), Decimal(price)
    if quantity <= 0 or price < 0:
        raise MarketRuleError("Quantity must be positive and price cannot be negative.")
    with transaction.atomic():
        offer = (
            Offer.objects.select_for_update(of=("self",))
            .select_related("listing__farmer")
            .get(pk=offer_id)
        )
        side = _offer_party(offer, actor)
        if side is None:
            raise MarketForbidden("You are not a party to this offer.")
        if offer.status != Offer.OPEN:
            raise MarketConflict("This offer is closed.", code="offer_closed")
        last = offer.revisions.order_by("-round").first()
        if last.by == side:
            raise MarketConflict(
                "Wait for the other party to respond.", code="wait_for_other_party"
            )
        if last.round >= MAX_ROUNDS:
            raise MarketConflict("Negotiation round limit reached.", code="round_limit")
        if quantity > offer.listing.available_quantity:
            raise MarketConflict(
                "Quantity exceeds what is available.", code="offer_exceeds_available"
            )
        OfferRevision.objects.create(
            offer=offer, round=last.round + 1, by=side, quantity=quantity,
            price_per_unit=money(price), note=note,
        )  # fmt: skip
        target = offer.buyer if side == OfferRevision.SELLER else offer.listing.farmer.user
        notify_users(
            "offer.countered", [target], source_module="kisanmandi", link_id=offer.id,
            params=_offer_params(offer, actor),
        )  # fmt: skip
    return offer


def accept_offer(offer_id, actor) -> Order:
    """Only the party who did NOT make the latest revision can accept. Creates a pending order."""
    with transaction.atomic():
        offer = (
            Offer.objects.select_for_update(of=("self",))
            .select_related("listing__farmer")
            .get(pk=offer_id)
        )
        side = _offer_party(offer, actor)
        if side is None:
            raise MarketForbidden("You are not a party to this offer.")
        if offer.status != Offer.OPEN:
            raise MarketConflict("This offer is closed.", code="offer_closed")
        last = offer.revisions.order_by("-round").first()
        if last.by == side:
            raise MarketConflict("You cannot accept your own proposal.", code="cannot_accept_own")
        listing = Listing.objects.select_for_update().get(pk=offer.listing_id)
        if listing.status != Listing.OPEN or last.quantity > listing.available_quantity:
            raise MarketConflict(
                "The listing can no longer supply this quantity.", code="listing_cannot_supply"
            )
        order = Order.objects.create(buyer=offer.buyer, offer=offer)
        _make_line(order, listing, last.quantity, last.price_per_unit)
        _recompute_total(order)
        _record(order, "create", "", actor)
        offer.status = Offer.ACCEPTED
        offer.save(update_fields=["status", "updated_at"])
        notify_users(
            "offer.accepted",
            [offer.buyer if side == OfferRevision.SELLER else listing.farmer.user],
            source_module="kisanmandi", link_id=order.id,
            params=_order_params(order, actor),
        )  # fmt: skip
    return order


def close_offer(offer_id, actor, outcome: str) -> Offer:
    """outcome: 'reject' (either party) or 'withdraw' (buyer only)."""
    with transaction.atomic():
        offer = (
            Offer.objects.select_for_update(of=("self",))
            .select_related("listing__farmer")
            .get(pk=offer_id)
        )
        side = _offer_party(offer, actor)
        if side is None:
            raise MarketForbidden("You are not a party to this offer.")
        if offer.status != Offer.OPEN:
            raise MarketConflict("This offer is already closed.", code="offer_closed")
        if outcome == "withdraw":
            if side != OfferRevision.BUYER:
                raise MarketForbidden("Only the buyer can withdraw an offer.")
            offer.status = Offer.WITHDRAWN
        else:
            offer.status = Offer.REJECTED
        offer.save(update_fields=["status", "updated_at"])
        notify_users(
            "offer.withdrawn" if outcome == "withdraw" else "offer.rejected",
            [offer.listing.farmer.user if side == OfferRevision.BUYER else offer.buyer],
            source_module="kisanmandi", link_id=offer.id, params=_offer_params(offer, actor),
        )  # fmt: skip
    return offer


# ---- sale lots ------------------------------------------------------------------------------


def create_lot(fpo, crop, unit, title, price) -> SaleLot:
    return SaleLot.objects.create(
        fpo=fpo, crop=crop, unit=unit, title=title, price_per_unit=money(price)
    )


def contribute_to_lot(lot_id, listing_id, quantity, actor) -> SaleLotContribution:
    quantity = Decimal(quantity)
    if quantity <= 0:
        raise MarketRuleError("Quantity must be greater than zero.", code="quantity_positive")
    with transaction.atomic():
        lot = SaleLot.objects.select_for_update(of=("self",)).select_related("fpo").get(pk=lot_id)
        if lot.fpo.admin_id != actor.id:
            raise MarketForbidden("Only the FPO that owns this lot can add to it.")
        if lot.status != SaleLot.OPEN:
            raise MarketConflict("This lot is not open.", code="lot_not_open")
        listing = (
            Listing.objects.select_for_update(of=("self",))
            .select_related("farmer")
            .get(pk=listing_id)
        )
        if not access.can_manage_farmer(actor, listing.farmer):
            raise MarketForbidden(
                "The farmer has not given you consent to manage their listings.",
                code="no_manage_consent",
            )
        if listing.crop_id != lot.crop_id or listing.unit_id != lot.unit_id:
            raise MarketRuleError("Listing crop and unit must match the lot.")
        if listing.status != Listing.OPEN:
            raise MarketRuleError("Only open listings can be added to a lot.")
        if quantity > listing.available_quantity:
            raise MarketConflict(
                "Contribution exceeds the listing's available quantity.",
                code="contribution_exceeds_available",
            )
        try:
            with transaction.atomic():
                return SaleLotContribution.objects.create(
                    lot=lot, listing=listing, quantity=quantity
                )
        except IntegrityError as exc:  # unique partial index: invariant 3
            raise MarketConflict(
                "This listing is already in an open sale lot.", code="listing_in_open_lot"
            ) from exc


def _end_lot(lot: SaleLot, status: str) -> None:
    lot.status = status
    lot.save(update_fields=["status", "updated_at"])
    # Same transaction: the partial unique index only sees lots that are really open.
    lot.contributions.update(lot_open=False)


def close_lot(lot_id, actor, cancel=False) -> SaleLot:
    with transaction.atomic():
        lot = SaleLot.objects.select_for_update(of=("self",)).select_related("fpo").get(pk=lot_id)
        if lot.fpo.admin_id != actor.id:
            raise MarketForbidden("Only the FPO that owns this lot can close it.")
        if lot.status != SaleLot.OPEN:
            raise MarketConflict("This lot is not open.", code="lot_not_open")
        _end_lot(lot, SaleLot.CANCELLED if cancel else SaleLot.CLOSED)
    return lot


def buy_lot(lot_id, buyer) -> Order:
    """A buyer takes the whole lot at the lot price: one order, one line per contribution."""
    with transaction.atomic():
        lot = SaleLot.objects.select_for_update(of=("self",)).select_related("fpo").get(pk=lot_id)
        if lot.status != SaleLot.OPEN:
            raise MarketConflict("This lot is no longer available.", code="lot_unavailable")
        contributions = list(lot.contributions.select_related("listing"))
        if not contributions:
            raise MarketRuleError("This lot has no contributions yet.", code="lot_empty")
        order = Order.objects.create(buyer=buyer, sale_lot=lot)
        for c in contributions:
            _make_line(order, c.listing, c.quantity, lot.price_per_unit)
        _recompute_total(order)
        _record(order, "create", "", buyer)
        _end_lot(lot, SaleLot.ORDERED)
        _tell("order.placed", [lot.fpo.admin], order, buyer)
    return order


# ---- payments (records only; no gateway) -----------------------------------------------------
# The ledger itself (Payable, Payment, the amount_paid trigger and the CHECK) lives in core and is
# shared with bookings. This module decides who may pay, who may acknowledge and when.


def declared_total(order: Order) -> Decimal:
    return payments.declared_total(order.payable)


def acknowledged_total(order: Order) -> Decimal:
    return payments.acknowledged_total(order.payable)


def payment_status(order: Order) -> str:
    return payments.status(order.payable, order.total_amount)


def _ensure_payable(order: Order):
    if order.payable_id is None:
        order.payable = payments.create_payable(Payable.ORDER, order.total_amount)
        order.save(update_fields=["payable", "updated_at"])
    return order.payable


def declare_payment(order_id, actor, amount, method, upi_reference="") -> Payment:
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)
        if order.buyer_id != actor.id:
            raise MarketForbidden("Only the buyer declares a payment.")
        if order.status in (Order.PENDING, Order.CANCELLED):
            raise MarketConflict(
                "Payments can be recorded once the order is confirmed.",
                code="payment_needs_confirmed",
            )
        payable = _ensure_payable(order)
        try:
            payment = payments.declare(payable.pk, actor, amount, method, upi_reference)
            _tell(
                "order.payment_recorded", _sellers(order), order, actor,
                amount=str(payment.amount),
            )  # fmt: skip
            return payment
        except payments.PaymentExceedsTotal as exc:
            raise MarketConflict(str(exc), code=exc.code, **exc.params) from exc
        except payments.PaymentError as exc:
            raise MarketRuleError(str(exc), code=exc.code) from exc


def acknowledge_payment(payment_id, actor) -> Payment:
    with transaction.atomic():
        payment = Payment.objects.select_related("payable__order").get(pk=payment_id)
        order = payment.payable.order
        if SELLER not in party_of(order, actor):
            raise MarketForbidden("Only the seller acknowledges a payment.")
        first_time = payment.acknowledged_at is None
        acknowledged = payments.acknowledge(payment.pk, actor)
        if first_time:  # acknowledging twice must not tell the buyer twice
            _tell(
                "order.payment_acknowledged", [order.buyer], order, actor,
                amount=str(acknowledged.amount),
            )  # fmt: skip
        return acknowledged


# ---- matching -------------------------------------------------------------------------------

GRADE_RANK = {"A": 3, "B": 2, "C": 1}
WEIGHTS = {"price": 0.30, "distance": 0.25, "quantity": 0.20, "timing": 0.15, "grade": 0.10}


@dataclass
class Explanation:
    key: str
    params: dict
    text: str  # English fallback; clients translate by key


def _component(name, score, explanation: Explanation):
    return scoring.Component(name, score, WEIGHTS[name], explanation)


def score_listing_for_requirement(
    req: ProcurementRequirement, listing: Listing, distance_km: float
):
    """Score, components and per-component explanation sentences for one pairing."""
    comps = []

    price, cap = float(listing.price_per_unit), float(req.max_price_per_unit)
    if cap <= 0:
        ratio = 0.0 if price > 0 else 1.0
    else:
        ratio = price / cap
    s_price = scoring.linear_falloff(ratio, 0.9, 1.0)
    comps.append(_component("price", s_price, Explanation(
        "match.price.within" if price <= cap else "match.price.over",
        {"price": f"{listing.price_per_unit}", "max": f"{req.max_price_per_unit}"},
        f"Asking {listing.price_per_unit} per unit; your maximum is {req.max_price_per_unit}.",
    )))  # fmt: skip

    s_dist = scoring.linear_falloff(distance_km, 10.0, float(max(req.radius_km, 11)))
    comps.append(_component("distance", s_dist, Explanation(
        "match.distance", {"km": f"{distance_km:.0f}"},
        f"About {distance_km:.0f} km from the delivery location.",
    )))  # fmt: skip

    need, have = float(req.quantity), float(listing.available_quantity)
    s_qty = scoring.clamp(100.0 * min(have / need, 1.0)) if need > 0 else 0.0
    comps.append(_component("quantity", s_qty, Explanation(
        "match.quantity.full" if have >= need else "match.quantity.partial",
        {"have": f"{listing.available_quantity}", "need": f"{req.quantity}"},
        f"{listing.available_quantity} available of the {req.quantity} you need.",
    )))  # fmt: skip

    ready = listing.harvest_date or listing.available_from
    late_days = max((ready - req.needed_by).days, 0) if isinstance(ready, date) else 0
    s_time = scoring.linear_falloff(float(late_days), 0.0, 14.0)
    comps.append(_component("timing", s_time, Explanation(
        "match.timing.ontime" if late_days == 0 else "match.timing.late",
        {"days": str(late_days)},
        "Ready in time." if late_days == 0 else f"Ready {late_days} day(s) after you need it.",
    )))  # fmt: skip

    meets = GRADE_RANK[listing.grade] >= GRADE_RANK[req.min_grade]
    s_grade = {"A": 100.0, "B": 75.0, "C": 50.0}[listing.grade] if meets else 0.0
    comps.append(_component("grade", s_grade, Explanation(
        "match.grade.ok" if meets else "match.grade.below",
        {"grade": listing.grade, "min": req.min_grade},
        f"Grade {listing.grade} ({'meets' if meets else 'below'} your minimum of {req.min_grade}).",
    )))  # fmt: skip

    result = scoring.weighted_score(comps)
    result["explanations"] = [
        {"key": c.explanation.key, "params": c.explanation.params, "text": c.explanation.text}
        for c in comps
    ]
    return result


def match_listings(req: ProcurementRequirement, limit: int = 20) -> list[dict]:
    """Open listings of the same crop within the requirement's radius, best score first."""
    qs = Listing.objects.filter(
        crop=req.crop, status=Listing.OPEN, unit=req.unit, committed_quantity__lt=F("quantity")
    ).select_related("farmer__user", "crop", "unit")
    qs = geo.within_km(qs, "location", req.location, float(req.radius_km))
    out = []
    for listing in qs:
        km = listing.distance_m.m / 1000.0
        scored = score_listing_for_requirement(req, listing, km)
        scored["listing"] = listing
        scored["distance_km"] = round(km, 1)
        out.append(scored)
    out.sort(key=lambda r: r["score"], reverse=True)
    return out[:limit]


def match_requirements(listing: Listing, limit: int = 20) -> list[dict]:
    """Open requirements this listing could serve (farmer-side view of the same scoring)."""
    out = []
    reqs = ProcurementRequirement.objects.filter(
        crop=listing.crop, status=ProcurementRequirement.OPEN, unit=listing.unit
    ).select_related("buyer", "crop", "unit")
    for req in reqs:
        km = geo.haversine_km(
            req.location.x, req.location.y, listing.location.x, listing.location.y
        )
        if km > req.radius_km:
            continue
        scored = score_listing_for_requirement(req, listing, km)
        scored["requirement"] = req
        scored["distance_km"] = round(km, 1)
        out.append(scored)
    out.sort(key=lambda r: r["score"], reverse=True)
    return out[:limit]


def is_buyer(user) -> bool:
    return user.role_code == RoleCode.AGRI_BUYER


# ---- cross-module reads (fasalmitra uses these; it never imports kisanmandi models) -------------


def order_supply(order_id) -> list[dict]:
    """What a confirmed order obliges each farmer to deliver: a row per farmer, farm, crop, unit."""
    rows: dict[tuple, dict] = {}
    lines = OrderLine.objects.filter(order_id=order_id).select_related(
        "listing__crop", "listing__farmer", "unit"
    )
    for line in lines:
        listing = line.listing
        key = (listing.farmer_id, listing.farm_id, listing.crop.code, line.unit.code)
        row = rows.setdefault(
            key,
            {
                "farmer_id": str(listing.farmer_id),
                "farm_id": str(listing.farm_id) if listing.farm_id else None,
                "crop_code": listing.crop.code,
                "unit_code": line.unit.code,
                "quantity": Decimal("0"),
                "harvest_date": listing.harvest_date,
            },
        )
        row["quantity"] += line.quantity
        if listing.harvest_date and (
            row["harvest_date"] is None or listing.harvest_date < row["harvest_date"]
        ):
            row["harvest_date"] = listing.harvest_date  # plan for the earliest harvest
    return list(rows.values())
