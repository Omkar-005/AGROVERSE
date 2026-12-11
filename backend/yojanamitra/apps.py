from django.apps import AppConfig


class YojanamitraConfig(AppConfig):
    name = "yojanamitra"

    def ready(self):
        from . import handlers

        handlers.register()
