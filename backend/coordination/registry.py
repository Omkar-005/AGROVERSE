"""Service registry: how modules call into each other without importing each other's models.

A module registers callables from its AppConfig.ready() (importing only its own services):

    registry.register("khetisadhan", "check_availability", services.check_availability)

A caller elsewhere does:

    registry.call("khetisadhan", "check_availability", resource_id=..., start=..., end=...)
"""

from collections.abc import Callable
from typing import Any

_services: dict[tuple[str, str], Callable[..., Any]] = {}


class ServiceNotRegistered(LookupError):
    pass


def register(module: str, name: str, fn: Callable[..., Any]) -> None:
    key = (module, name)
    if key in _services and _services[key] is not fn:
        raise ValueError(f"service {module}.{name} already registered")
    _services[key] = fn


def get(module: str, name: str) -> Callable[..., Any]:
    try:
        return _services[(module, name)]
    except KeyError:
        raise ServiceNotRegistered(f"{module}.{name}") from None


def call(module: str, name: str, /, **kwargs) -> Any:
    return get(module, name)(**kwargs)


def registered() -> list[str]:
    return sorted(f"{m}.{n}" for m, n in _services)
