from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin

from core.forms import DeleteConfirmationForm


class PageTitleMixin:

    page_title = ''

    def get_page_title(self):
        return self.page_title

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = self.get_page_title()
        return context


class OwnerRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):

    owner_field = 'owner'
    moderator_permission = None

    def get_owner(self, obj):
        return getattr(obj, self.owner_field)

    def get_owned_object(self):
        if not hasattr(self, '_owned_object'):
            self._owned_object = self.get_object()
        return self._owned_object

    def test_func(self):
        user = self.request.user
        if self.get_owner(self.get_owned_object()) == user:
            return True
        return bool(self.moderator_permission and user.has_perm(self.moderator_permission))

    def get_object(self, queryset=None):
        if hasattr(self, '_owned_object'):
            return self._owned_object
        return super().get_object(queryset)


class ConfirmDeleteMixin:

    form_class = DeleteConfirmationForm
    success_message = ''

    def get_initial(self):
        initial = super().get_initial()
        initial['object_name'] = str(self.object)
        return initial

    def form_valid(self, form):
        response = super().form_valid(form)
        if self.success_message:
            messages.success(self.request, self.success_message)
        return response
