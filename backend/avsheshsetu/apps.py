from django.apps import AppConfig


class AvsheshsetuConfig(AppConfig):
    name = "avsheshsetu"

    def ready(self):
        from . import handlers

        handlers.register()
