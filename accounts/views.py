from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (
    LoginView,
    PasswordChangeView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.contrib.messages.views import SuccessMessageMixin
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, RedirectView, TemplateView, UpdateView

from accounts.forms import (
    DeleteAccountForm,
    LoginForm,
    ProfileForm,
    RegisterForm,
    StyledPasswordChangeForm,
    StyledPasswordResetForm,
    StyledSetPasswordForm,
)
from accounts.models import AppUser
from core.mixins import PageTitleMixin
from core.security import ActionRateLimiter, LoginAttemptLimiter
from notifications.tasks import send_welcome_email


class RegisterView(PageTitleMixin, CreateView):
    model = AppUser
    form_class = RegisterForm
    template_name = 'accounts/register.html'
    page_title = 'Create your account'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('core:home')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        user_id = self.object.pk
        transaction.on_commit(lambda: send_welcome_email.delay(user_id))
        messages.success(self.request, f'Welcome to BookNet, {self.object.username}!')
        return response

    def get_success_url(self):
        return reverse('accounts:profile-edit')


class UserLoginView(PageTitleMixin, LoginView):
    authentication_form = LoginForm
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True
    page_title = 'Log in'

    def post(self, request, *args, **kwargs):
        self.limiter = LoginAttemptLimiter(request, request.POST.get('username', ''))
        if self.limiter.is_blocked():
            form = self.get_form_class()(request=request)
            form.cleaned_data = {}
            form.add_error(None, 'Too many failed login attempts. Please wait a few minutes and try again.')
            context = self.get_context_data(form=form)
            return self.render_to_response(context, status=429)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        self.limiter.reset()
        return super().form_valid(form)

    def form_invalid(self, form):
        self.limiter.record_failure()
        return super().form_invalid(form)


class ProfileDetailView(LoginRequiredMixin, PageTitleMixin, DetailView):
    model = AppUser
    template_name = 'accounts/profile_detail.html'
    context_object_name = 'profile_user'
    slug_field = 'username'
    slug_url_kwarg = 'username'

    def get_queryset(self):
        return AppUser.objects.select_related('profile').prefetch_related('groups')

    def get_page_title(self):
        return f"{self.object.display_name}'s profile"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['is_owner'] = self.object == self.request.user
        return context


class MyProfileRedirectView(LoginRequiredMixin, RedirectView):

    def get_redirect_url(self, *args, **kwargs):
        return self.request.user.get_absolute_url()


class ProfileUpdateView(LoginRequiredMixin, PageTitleMixin, SuccessMessageMixin, UpdateView):
    form_class = ProfileForm
    template_name = 'accounts/profile_form.html'
    page_title = 'Edit profile'
    success_message = 'Your profile has been updated.'

    def get_object(self, queryset=None):
        return self.request.user.profile

    def get_success_url(self):
        return self.request.user.get_absolute_url()


class UserPasswordChangeView(LoginRequiredMixin, PageTitleMixin, SuccessMessageMixin, PasswordChangeView):
    form_class = StyledPasswordChangeForm
    template_name = 'accounts/password_change_form.html'
    success_url = reverse_lazy('accounts:profile-me')
    success_message = 'Your password has been changed.'
    page_title = 'Change password'


class UserPasswordResetView(PageTitleMixin, PasswordResetView):
    form_class = StyledPasswordResetForm
    template_name = 'accounts/password_reset_form.html'
    email_template_name = 'accounts/email/password_reset_email.txt'
    subject_template_name = 'accounts/email/password_reset_subject.txt'
    success_url = reverse_lazy('accounts:password-reset-done')
    page_title = 'Reset password'
    max_requests = 5

    @property
    def extra_email_context(self):
        return {'site_url': settings.SITE_URL}

    def post(self, request, *args, **kwargs):
        self.limiter = ActionRateLimiter(request, 'password-reset', self.max_requests)
        if self.limiter.is_blocked():
            form = self.get_form_class()()
            form.cleaned_data = {}
            form.add_error(None, 'Too many reset requests. Please wait a few minutes and try again.')
            return self.render_to_response(self.get_context_data(form=form), status=429)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        self.limiter.hit()
        return super().form_valid(form)


class UserPasswordResetDoneView(PageTitleMixin, PasswordResetDoneView):
    template_name = 'accounts/password_reset_done.html'
    page_title = 'Check your email'


class UserPasswordResetConfirmView(PageTitleMixin, PasswordResetConfirmView):
    form_class = StyledSetPasswordForm
    template_name = 'accounts/password_reset_confirm.html'
    success_url = reverse_lazy('accounts:password-reset-complete')
    page_title = 'Choose a new password'


class UserPasswordResetCompleteView(PageTitleMixin, PasswordResetCompleteView):
    template_name = 'accounts/password_reset_complete.html'
    page_title = 'Password changed'


class AccountDeleteView(LoginRequiredMixin, PageTitleMixin, DeleteView):
    form_class = DeleteAccountForm
    template_name = 'accounts/account_confirm_delete.html'
    success_url = reverse_lazy('core:home')
    page_title = 'Delete account'

    def get_object(self, queryset=None):
        return self.request.user

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        user = self.object
        logout(self.request)
        user.delete()
        messages.success(self.request, 'Your account has been deleted. We are sorry to see you go.')
        return HttpResponseRedirect(self.get_success_url())
