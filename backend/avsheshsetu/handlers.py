from coordination import dispatcher

from . import services

NAME = "avsheshsetu.record_harvest_completed"


def on_harvest_completed(event) -> None:
    services.record_harvest_completed(event.payload)


def register() -> None:
    if not any(n == NAME for n, _ in dispatcher.handlers_for("harvest.completed")):
        dispatcher.register_handler("harvest.completed", NAME, on_harvest_completed)
