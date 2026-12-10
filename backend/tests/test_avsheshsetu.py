"""Phase 5 gate: a residue batch traces back to the harvest operation and the farms it came from.

avsheshsetu learns of a finished harvest only from the outbox (`harvest.completed`, emitted by
fasalmitra), looks for collection vehicles through `khetisadhan.services`, and imports no other
module's models.
"""

from datetime import date, timedelta
from decimal import Decimal

from django.contrib.gis.geos import Point

from coordination import dispatcher
from coordination.models import CoordinationEvent
from coordination.tasks import drain_outbox
from core.models import Farm
from khetisadhan.models import Resource, ResourceCategory

from .conftest import client_for
from .factories import FarmerProfileFactory, UserFactory
from .test_kisanmandi import TXN

PLANS = "/api/v1/plans/"
BATCHES = "/api/v1/residue/batches/"


def setup_farmer(farm_names=("North plot", "River plot")):
    farmer = FarmerProfileFactory()
    farms = [
        Farm.objects.create(
            owner=farmer, name=n, location=Point(73.79 + i * 0.01, 19.99, srid=4326)
        )
        for i, n in enumerate(farm_names)
    ]
    return farmer, farms


def make_plan(client, crop="wheat"):
    res = client.post(
        PLANS,
        {
            "crop": crop,
            "harvest_date": (date.today() + timedelta(days=5)).isoformat(),
            "name": "Rabi",
        },
        format="json",
    )
    assert res.status_code == 201, res.content
    return res.json()


def complete(client, plan_id, farms, day=None):
    rows = [{"farm": str(f.pk), "quantity": q, "unit": "quintal"} for f, q in farms]
    return client.post(
        f"{PLANS}{plan_id}/complete-harvest/",
        {"completed_on": (day or date.today()).isoformat(), "farms": rows},
        format="json",
    )


def vehicle():
    return Resource.objects.create(
        owner=UserFactory(role_code="machinery_provider"),
        category=ResourceCategory.objects.get(code="transport_vehicle"),
        name="Pickup truck",
        location=Point(73.79, 19.99, srid=4326),
        rate=Decimal("900.00"),
        rate_unit="day",
    )


def register_handlers():
    from avsheshsetu import handlers as residue
    from fasalmitra import handlers as plans

    dispatcher.clear_handlers()
    plans.register()
    residue.register()


# ---- THE GATE ------------------------------------------------------------------------------


@TXN
def test_a_residue_batch_traces_to_the_harvest_operation_and_every_farm_it_came_from():
    register_handlers()
    farmer, (north, river) = setup_farmer()
    fc = client_for(farmer.user)
    plan = make_plan(fc)
    vehicle()
    done = complete(fc, plan["id"], [(north, "30"), (river, "12.5")])
    assert done.status_code == 201, done.content
    op = done.json()
    assert CoordinationEvent.objects.filter(event_type="harvest.completed").count() == 1

    assert drain_outbox() >= 1
    rows = fc.get(BATCHES).json()["results"]
    assert len(rows) == 1  # one operation, one batch, however many farms
    batch = rows[0]
    assert batch["crop"] == "wheat" and batch["status"] == "new" and batch["quantity"] is None

    trace = fc.get(f"{BATCHES}{batch['id']}/trace/").json()
    assert trace["harvest_operation"]["id"] == op["id"]
    assert trace["harvest_operation"]["plan_id"] == plan["id"]
    assert trace["harvest_operation"]["completed_on"] == date.today().isoformat()
    farms = {f["farm_id"]: f for f in trace["farms"]}
    assert set(farms) == {str(north.pk), str(river.pk)}
    assert farms[str(north.pk)]["name"] == "North plot"
    assert farms[str(north.pk)]["harvested_quantity"] == "30.000"
    assert farms[str(river.pk)]["harvested_quantity"] == "12.500"
    assert farms[str(river.pk)]["unit"] == "quintal"

    # collection vehicles come from khetisadhan.services, not a copy of its tables
    assert [v["category"] for v in batch["suggested_vehicles"]] == ["transport_vehicle"]

    # replaying the event does not create a second batch; a second harvest does
    drain_outbox()
    assert len(fc.get(BATCHES).json()["results"]) == 1
    second = complete(fc, plan["id"], [(north, "5")], day=date.today() + timedelta(days=1))
    assert second.status_code == 201
    drain_outbox()
    assert len(fc.get(BATCHES).json()["results"]) == 2


@TXN
def test_the_batch_keeps_its_source_even_when_the_plan_or_farm_changes_later():
    register_handlers()
    farmer, (north, river) = setup_farmer()
    fc = client_for(farmer.user)
    plan = make_plan(fc)
    complete(fc, plan["id"], [(north, "30"), (river, "10")])
    drain_outbox()
    batch = fc.get(BATCHES).json()["results"][0]
    Farm.objects.filter(pk=river.pk).update(name="Renamed later")
    trace = fc.get(f"{BATCHES}{batch['id']}/trace/").json()
    names = {f["farm_id"]: f["name"] for f in trace["farms"]}
    assert names[str(river.pk)] == "River plot"  # the name at harvest time is what was traced


@TXN
def test_only_the_owner_sees_a_batch_and_the_quantity_is_declared_by_an_action():
    register_handlers()
    farmer, (north, _river) = setup_farmer()
    other = FarmerProfileFactory()
    fc, oc = client_for(farmer.user), client_for(other.user)
    plan = make_plan(fc)
    complete(fc, plan["id"], [(north, "30")])
    drain_outbox()
    batch = fc.get(BATCHES).json()["results"][0]
    assert oc.get(f"{BATCHES}{batch['id']}/").status_code == 404
    assert oc.get(f"{BATCHES}{batch['id']}/trace/").status_code == 404
    assert client_for(UserFactory(role_code="agri_buyer")).get(BATCHES).status_code == 403
    # no invented residue ratio: the farmer declares the quantity
    res = fc.post(
        f"{BATCHES}{batch['id']}/declare-quantity/",
        {"quantity": "2.5", "unit": "tonne"},
        format="json",
    )
    assert (
        res.status_code == 200
        and res.json()["quantity"] == "2.500"
        and res.json()["unit"] == "tonne"
    )
    assert (
        oc.post(
            f"{BATCHES}{batch['id']}/declare-quantity/",
            {"quantity": "1", "unit": "tonne"},
            format="json",
        ).status_code
        == 404
    )
    patched = fc.patch(
        f"{BATCHES}{batch['id']}/", {"status": "collected", "quantity": "99"}, format="json"
    )
    assert patched.status_code in (400, 405)
    assert fc.get(f"{BATCHES}{batch['id']}/").json()["status"] == "new"


@TXN
def test_completing_a_harvest_is_owner_only_and_only_for_the_owners_farms():
    register_handlers()
    farmer, (north, _river) = setup_farmer()
    other, (theirs, _x) = setup_farmer(("Theirs", "Theirs 2"))
    fc, oc = client_for(farmer.user), client_for(other.user)
    plan = make_plan(fc)
    assert complete(oc, plan["id"], [(theirs, "5")]).status_code == 404
    bad = complete(fc, plan["id"], [(theirs, "5")])
    assert bad.status_code == 400 and bad.json()["code"] == "not_your_farm"
    assert complete(fc, plan["id"], []).status_code == 400
    assert CoordinationEvent.objects.filter(event_type="harvest.completed").count() == 0
