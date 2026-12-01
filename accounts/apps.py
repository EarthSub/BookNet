from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'
    verbose_name = 'Accounts'

    def ready(self):
        from accounts import signals
        from accounts.groups import sync_groups

        post_migrate.connect(sync_groups, dispatch_uid='accounts.sync_groups')
