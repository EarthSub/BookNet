from django.contrib.auth.models import Group
from django.db.models.signals import post_save
from django.dispatch import receiver

from accounts.groups import MEMBERS
from accounts.models import AppUser, Profile


@receiver(post_save, sender=AppUser, dispatch_uid='accounts.create_profile_and_group')
def create_profile_and_assign_group(sender, instance, created, raw=False, **kwargs):
    if not created or raw:
        return
    Profile.objects.get_or_create(user=instance)
    group, _ = Group.objects.get_or_create(name=MEMBERS)
    instance.groups.add(group)
