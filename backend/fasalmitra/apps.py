from django.apps import AppConfig


class FasalmitraConfig(AppConfig):
    name = "fasalmitra"

    def ready(self):
        from . import handlers

        handlers.register()
