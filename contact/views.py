import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView

from contact.forms import ContactForm
from contact.models import ContactMessage
from core.mixins import PageTitleMixin

logger = logging.getLogger(__name__)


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
        self.send_notification(self.object)
        return response

    def send_notification(self, contact_message):
        body = (
            f'From: {contact_message.name} <{contact_message.email}>\n'
            f'Topic: {contact_message.get_topic_display()}\n\n'
            f'{contact_message.message}'
        )
        email = EmailMessage(
            subject=f'[BookNet contact] {contact_message.subject}',
            body=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[settings.CONTACT_RECIPIENT],
            reply_to=[contact_message.email],
        )
        try:
            email.send()
        except Exception:
            logger.exception('Could not send the notification for contact message %s', contact_message.pk)


class ContactThanksView(PageTitleMixin, TemplateView):
    template_name = 'contact/contact_thanks.html'
    page_title = 'Message sent'
