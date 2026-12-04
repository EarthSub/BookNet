from django import forms
from django.utils import timezone

from core.forms import BootstrapFormMixin
from library.models import ReadingListEntry


class ReadingListEntryForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = ReadingListEntry
        fields = ('status', 'finished_on', 'note')
        labels = {'status': 'Reading status', 'finished_on': 'Finished on', 'note': 'Personal note'}
        help_texts = {
            'finished_on': 'Only used for books marked as read. Leave empty to use today.',
            'note': 'Optional. For example where you left off or who recommended it.',
        }
        error_messages = {
            'status': {'invalid_choice': 'Choose a status from the list.'},
            'finished_on': {'invalid': 'Enter a valid date, for example 2026-11-30.'},
        }
        widgets = {
            'finished_on': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'note': forms.TextInput(attrs={'placeholder': 'Optional note'}),
        }

    def __init__(self, *args, user=None, book=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user or getattr(self.instance, 'user', None)
        self.book = book or getattr(self.instance, 'book', None)

    def clean_note(self):
        return ' '.join(self.cleaned_data.get('note', '').split())

    def clean_finished_on(self):
        finished_on = self.cleaned_data.get('finished_on')
        if finished_on and finished_on > timezone.localdate():
            raise forms.ValidationError('The finish date cannot be in the future.')
        return finished_on

    def clean(self):
        cleaned_data = super().clean()
        status = cleaned_data.get('status')
        if status == ReadingListEntry.Status.READ:
            if not cleaned_data.get('finished_on') and 'finished_on' not in self.errors:
                cleaned_data['finished_on'] = timezone.localdate()
        elif status:
            cleaned_data['finished_on'] = None
        if not self.instance.pk and self.user and self.book:
            if ReadingListEntry.objects.filter(user=self.user, book=self.book).exists():
                raise forms.ValidationError('This book is already in your library.')
        return cleaned_data

    def save(self, commit=True):
        if not self.instance.pk:
            self.instance.user = self.user
            self.instance.book = self.book
        return super().save(commit=commit)


class LibraryFilterForm(BootstrapFormMixin, forms.Form):
    status = forms.ChoiceField(
        label='Status',
        required=False,
        choices=[('', 'All books')] + list(ReadingListEntry.Status.choices),
    )
