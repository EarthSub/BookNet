from django.db import transaction
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView

from contact.forms import ContactForm
from contact.models import ContactMessage
from core.mixins import PageTitleMixin
from notifications.tasks import send_contact_email


class ContactView(PageTitleMixin, CreateView):
    model = ContactMessage
    form_class = ContactForm
    template_name = 'contact/contact_form.html'
    success_url = reverse_lazy('contact:thanks')
    page_title = 'Contact us'

    def get_initial(self):
        initial = super().get_initial()
        user = self.request.user
        if user.is_authenticated:
            initial['name'] = user.display_name
            initial['email'] = user.email
        return initial

    def form_valid(self, form):
        if self.request.user.is_authenticated:
            form.instance.user = self.request.user
        response = super().form_valid(form)
        message_id = self.object.pk
        transaction.on_commit(lambda: send_contact_email.delay(message_id))
        return response


class ContactThanksView(PageTitleMixin, TemplateView):
    template_name = 'contact/contact_thanks.html'
    page_title = 'Message sent'
