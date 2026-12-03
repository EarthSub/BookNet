from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from clubs.models import Club


class ClubAccessMixin(UserPassesTestMixin):

    def get_club(self):
        raise NotImplementedError

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['club'] = self.get_club()
        return context

    def test_func(self):
        return self.get_club().can_be_viewed_by(self.request.user)


class ClubManagerMixin(LoginRequiredMixin, UserPassesTestMixin):

    manage_permission = 'clubs.change_club'

    def get_club(self):
        raise NotImplementedError

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['club'] = self.get_club()
        return context

    def test_func(self):
        return self.get_club().can_be_managed_by(self.request.user, self.manage_permission)


class ClubFromUrlMixin:

    club_url_kwarg = 'club_pk'

    def get_club(self):
        if not hasattr(self, '_club'):
            self._club = get_object_or_404(Club, pk=self.kwargs[self.club_url_kwarg])
        return self._club


class ClubFromObjectMixin:

    def get_club(self):
        return self.get_object().club

    def get_object(self, queryset=None):
        if not hasattr(self, '_object_cache'):
            self._object_cache = super().get_object(queryset)
        return self._object_cache


class ClubActionMixin(LoginRequiredMixin):

    http_method_names = ['post']

    def get_club_or_403(self, club, permission='clubs.change_club'):
        if not club.can_be_managed_by(self.request.user, permission):
            raise PermissionDenied
        return club
