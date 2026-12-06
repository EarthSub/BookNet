from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import ListView

from core.mixins import PageTitleMixin
from notifications.models import Notification


class NotificationListView(LoginRequiredMixin, PageTitleMixin, ListView):
    model = Notification
    template_name = 'notifications/notification_list.html'
    context_object_name = 'notifications'
    paginate_by = 15
    page_title = 'Notifications'

    def get_queryset(self):
        queryset = Notification.objects.for_user(self.request.user)
        self.only_unread = self.request.GET.get('unread') == '1'
        if self.only_unread:
            queryset = queryset.unread()
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['only_unread'] = self.only_unread
        context['unread_total'] = Notification.objects.for_user(self.request.user).unread().count()
        return context


class NotificationReadView(LoginRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        notification = get_object_or_404(Notification, pk=pk, user=request.user)
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=['is_read', 'updated_at'])
        target = notification.url
        if target and url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
            return redirect(target)
        return redirect('notifications:notification-list')


class MarkAllReadView(LoginRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request):
        updated = Notification.objects.for_user(request.user).mark_all_read()
        if updated:
            messages.success(request, 'All notifications are marked as read.')
        return redirect(reverse('notifications:notification-list'))
