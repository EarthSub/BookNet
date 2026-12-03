from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from clubs.models import Club, Membership, Vote


@receiver(post_save, sender=Club, dispatch_uid='clubs.ensure_owner_membership')
def ensure_owner_membership(sender, instance, created, raw=False, **kwargs):
    if not created or raw:
        return
    Membership.objects.get_or_create(
        club=instance,
        user=instance.owner,
        defaults={'role': Membership.Role.OWNER, 'status': Membership.Status.ACTIVE},
    )


@receiver(post_delete, sender=Membership, dispatch_uid='clubs.remove_votes_of_former_member')
def remove_votes_of_former_member(sender, instance, **kwargs):
    Vote.objects.filter(user_id=instance.user_id, poll__club_id=instance.club_id).delete()
