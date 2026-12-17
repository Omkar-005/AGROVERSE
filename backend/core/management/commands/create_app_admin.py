"""Create (or re-key) a platform admin who signs in to the app with a username and PIN.

    python manage.py create_app_admin <username>      (asks for the PIN, nothing is echoed)

This is not a Django staff or superuser: staff accounts cannot use PIN sign-in. A platform admin
can issue temporary PINs to people who forgot theirs.
"""

import getpass

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core import pin
from core.models import Role, User


class Command(BaseCommand):
    help = "Create or update a platform admin (username + PIN sign-in)."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--name", default="Platform admin")

    @transaction.atomic
    def handle(self, *args, **opts):
        username = pin.normalize_username(opts["username"])
        problem = pin.username_problem(username)
        if problem:
            raise CommandError(f"Invalid username ({problem}).")
        first = getpass.getpass("PIN (6 digits): ")
        if first != getpass.getpass("Repeat PIN: "):
            raise CommandError("The two PINs differ.")
        problem = pin.pin_problem(first)
        if problem:
            raise CommandError(f"That PIN is not acceptable ({problem}).")
        user = User.objects.filter(username=username).first()
        if user is None:
            role = Role.objects.get(code="platform_admin")
            user = User(username=username, role=role, name=opts["name"])
        elif user.role.code != "platform_admin" or user.is_staff:
            raise CommandError("That username belongs to a different kind of account.")
        pin.set_pin(user, first)
        user.save()
        self.stdout.write(self.style.SUCCESS(f"Platform admin '{username}' is ready."))
