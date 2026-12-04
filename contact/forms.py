from datetime import timedelta

from django import forms
from django.utils import timezone

from contact.models import ContactMessage
from core.forms import BootstrapFormMixin

MAX_MESSAGES_PER_HOUR = 3


class ContactForm(BootstrapFormMixin, forms.ModelForm):
    website = forms.CharField(required=False, label='Website', widget=forms.TextInput(attrs={
        'autocomplete': 'off',
        'tabindex': '-1',
    }))

    class Meta:
        model = ContactMessage
        fields = ('name', 'email', 'topic', 'subject', 'message')
        labels = {
            'name': 'Your name',
            'email': 'Email address',
            'topic': 'Topic',
            'subject': 'Subject',
            'message': 'Message',
        }
        help_texts = {
            'email': 'We will only use it to reply to you.',
            'message': f'At least {ContactMessage.MIN_MESSAGE_LENGTH} characters.',
        }
        error_messages = {
            'name': {'required': 'Please tell us your name.'},
            'email': {
                'required': 'Please enter your email address.',
                'invalid': 'Enter a valid email address, for example name@example.com.',
            },
            'subject': {'required': 'Please add a short subject.'},
            'message': {'required': 'Please write your message.'},
        }
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'Your name'}),
            'email': forms.EmailInput(attrs={'placeholder': 'name@example.com'}),
            'subject': forms.TextInput(attrs={'placeholder': 'How can we help?'}),
            'message': forms.Textarea(attrs={'rows': 6, 'placeholder': 'Write your message here'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['website'].widget.attrs['class'] = 'form-control'

    def clean_name(self):
        return ' '.join(self.cleaned_data['name'].split())

    def clean_subject(self):
        return ' '.join(self.cleaned_data['subject'].split())

    def clean_email(self):
        return self.cleaned_data['email'].strip().lower()

    def clean_message(self):
        message = self.cleaned_data['message'].strip()
        if len(message) < ContactMessage.MIN_MESSAGE_LENGTH:
            raise forms.ValidationError(
                f'Your message is too short. Please write at least {ContactMessage.MIN_MESSAGE_LENGTH} characters.'
            )
        return message

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('website'):
            raise forms.ValidationError('This message looks like spam and was not sent.')
        email = cleaned_data.get('email')
        if email:
            since = timezone.now() - timedelta(hours=1)
            recent = ContactMessage.objects.filter(email=email, created_at__gte=since).count()
            if recent >= MAX_MESSAGES_PER_HOUR:
                raise forms.ValidationError('You have sent several messages recently. Please try again later.')
        return cleaned_data
