from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = 'accounts'

    def ready(self):
        # Register login/logout audit handlers once Django has loaded models.
        from . import signals  # noqa: F401
