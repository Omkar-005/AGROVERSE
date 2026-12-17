from decimal import Decimal

import factory
from django.contrib.gis.geos import Point
from factory.django import DjangoModelFactory

from core.models import FPO, Farm, FarmerProfile, FPOMembership, Role, Unit, User


class UserFactory(DjangoModelFactory):
    class Meta:
        model = User

    phone = factory.Sequence(lambda n: f"+91900{n:07d}")
    username = factory.Sequence(lambda n: f"user_{n}")
    name = factory.Sequence(lambda n: f"Test User {n}")

    class Params:
        role_code = "farmer"

    @factory.lazy_attribute
    def role(self):
        return Role.objects.get(code=self.role_code)


class FarmerProfileFactory(DjangoModelFactory):
    class Meta:
        model = FarmerProfile

    user = factory.SubFactory(UserFactory, role_code="farmer")


class FarmFactory(DjangoModelFactory):
    class Meta:
        model = Farm

    owner = factory.SubFactory(FarmerProfileFactory)
    name = factory.Sequence(lambda n: f"Farm {n}")
    location = factory.LazyFunction(lambda: Point(73.79, 19.99, srid=4326))
    area = Decimal("2.500")
    area_unit = factory.LazyFunction(lambda: Unit.objects.get(code="acre"))


class FPOFactory(DjangoModelFactory):
    class Meta:
        model = FPO

    name = factory.Sequence(lambda n: f"FPO {n}")
    registration_number = factory.Sequence(lambda n: f"REG-{n:05d}")
    admin = factory.SubFactory(UserFactory, role_code="fpo")


class MembershipFactory(DjangoModelFactory):
    class Meta:
        model = FPOMembership

    fpo = factory.SubFactory(FPOFactory)
    farmer = factory.SubFactory(FarmerProfileFactory)
