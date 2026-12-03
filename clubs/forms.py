from django import forms
from django.utils import timezone

from catalog.models import Book
from clubs.models import BookPoll, Club, Meeting, PollOption
from core.forms import BootstrapFormMixin

DATETIME_LOCAL_FORMAT = '%Y-%m-%dT%H:%M'


class ClubForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Club
        fields = ('name', 'description', 'cover', 'is_private', 'books')
        labels = {
            'name': 'Club name',
            'description': 'Description',
            'cover': 'Cover image',
            'is_private': 'Private club',
            'books': 'Club shelf',
        }
        help_texts = {
            'description': 'What does your club read and how often does it meet?',
            'cover': 'JPEG or PNG image, up to 3 MB.',
            'is_private': 'Readers must request to join and be approved by you. Only members see the content.',
            'books': 'Books your club reads. You can vote between them in a poll. Hold Ctrl (Cmd on Mac) to select several.',
        }
        error_messages = {
            'name': {
                'required': 'Please give your club a name.',
                'max_length': 'The name is too long (100 characters at most).',
                'unique': 'A club with this name already exists. Please choose another one.',
            },
        }
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Sunday Sci-Fi Readers'}),
            'description': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Tell readers what the club is about'}),
            'books': forms.SelectMultiple(attrs={'size': 8}),
        }

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        if len(name) < 3:
            raise forms.ValidationError('The club name must be at least 3 characters long.')
        duplicates = Club.objects.filter(name__iexact=name)
        if self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError('A club with this name already exists. Please choose another one.')
        return name


class MeetingForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Meeting
        fields = ('club', 'title', 'book', 'starts_at', 'location', 'online_link', 'description')
        labels = {
            'club': 'Club',
            'title': 'Meeting title',
            'book': 'Book to discuss',
            'starts_at': 'Date and time',
            'location': 'Location',
            'online_link': 'Online link',
            'description': 'Agenda',
        }
        help_texts = {
            'book': 'Optional. Choose a book from the club shelf.',
            'starts_at': 'Times are shown in UTC.',
            'location': 'A place to meet in person. Leave empty for an online-only meeting.',
            'online_link': 'A video call link. Leave empty for an in-person meeting.',
        }
        error_messages = {
            'title': {'required': 'Please enter a title for the meeting.'},
            'starts_at': {
                'required': 'Please choose when the meeting starts.',
                'invalid': 'Enter a valid date and time.',
            },
            'online_link': {'invalid': 'Enter a valid link, for example https://meet.example.com/room.'},
        }
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. Chapters 1-5 discussion'}),
            'starts_at': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format=DATETIME_LOCAL_FORMAT),
            'location': forms.TextInput(attrs={'placeholder': 'e.g. Central Library, room 2'}),
            'online_link': forms.URLInput(attrs={'placeholder': 'https://'}),
            'description': forms.Textarea(attrs={'rows': 4, 'placeholder': 'What will you talk about?'}),
        }

    def __init__(self, *args, club=None, **kwargs):
        super().__init__(*args, **kwargs)
        club = club or self.instance.club
        self.club = club
        self.fields['club'].queryset = Club.objects.filter(pk=club.pk)
        self.initial['club'] = club.pk
        self.fields['club'].disabled = True
        self.fields['book'].queryset = club.books.all()
        self.fields['book'].empty_label = 'No book selected'
        self.fields['starts_at'].input_formats = [DATETIME_LOCAL_FORMAT, '%Y-%m-%d %H:%M', '%Y-%m-%d %H:%M:%S']

    def clean_starts_at(self):
        starts_at = self.cleaned_data['starts_at']
        if starts_at < timezone.now() and not self._keeps_existing_start(starts_at):
            raise forms.ValidationError('The meeting cannot start in the past.')
        return starts_at

    def _keeps_existing_start(self, starts_at):
        if not self.instance.pk:
            return False
        return starts_at == self.instance.starts_at.replace(second=0, microsecond=0)

    def clean_title(self):
        title = ' '.join(self.cleaned_data['title'].split())
        if len(title) < 3:
            raise forms.ValidationError('The title must be at least 3 characters long.')
        return title

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data.get('location') and not cleaned_data.get('online_link'):
            raise forms.ValidationError('Add a location, an online link, or both.')
        return cleaned_data


class BookPollForm(BootstrapFormMixin, forms.ModelForm):
    MIN_OPTIONS = 2
    MAX_OPTIONS = 10

    options = forms.ModelMultipleChoiceField(
        label='Books to vote on',
        queryset=Book.objects.none(),
        help_text='Choose from the club shelf (2 to 10 books). Hold Ctrl (Cmd on Mac) to select several.',
        widget=forms.SelectMultiple(attrs={'size': 8}),
        error_messages={
            'required': 'Choose at least two books for the poll.',
            'invalid_choice': 'One of the selected books is not on the club shelf.',
        },
    )

    class Meta:
        model = BookPoll
        fields = ('question', 'closes_at')
        labels = {'question': 'Question', 'closes_at': 'Voting closes'}
        help_texts = {'closes_at': 'Members can vote until this moment. Times are shown in UTC.'}
        error_messages = {
            'question': {'required': 'Please ask a question, for example "What do we read next?"'},
            'closes_at': {'required': 'Please choose when voting closes.', 'invalid': 'Enter a valid date and time.'},
        }
        widgets = {
            'question': forms.TextInput(attrs={'placeholder': 'What do we read next?'}),
            'closes_at': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format=DATETIME_LOCAL_FORMAT),
        }

    def __init__(self, *args, club, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        self.user = user
        self.fields['options'].queryset = club.books.all()
        self.fields['closes_at'].input_formats = [DATETIME_LOCAL_FORMAT, '%Y-%m-%d %H:%M', '%Y-%m-%d %H:%M:%S']

    def clean_closes_at(self):
        closes_at = self.cleaned_data['closes_at']
        if closes_at <= timezone.now():
            raise forms.ValidationError('Voting must close in the future.')
        return closes_at

    def clean_options(self):
        options = self.cleaned_data['options']
        if len(options) < self.MIN_OPTIONS:
            raise forms.ValidationError('Choose at least two books for the poll.')
        if len(options) > self.MAX_OPTIONS:
            raise forms.ValidationError('A poll can have at most 10 books.')
        return options

    def save(self, commit=True):
        poll = super().save(commit=False)
        poll.club = self.club
        poll.created_by = self.user
        if commit:
            poll.save()
            PollOption.objects.bulk_create(
                PollOption(poll=poll, book=book) for book in self.cleaned_data['options']
            )
        return poll


class PollOptionChoiceField(forms.ModelChoiceField):

    def label_from_instance(self, obj):
        authors = obj.book.author_names
        return f'{obj.book.title} by {authors}' if authors else obj.book.title


class VoteForm(BootstrapFormMixin, forms.Form):
    option = PollOptionChoiceField(
        label='Your choice',
        queryset=PollOption.objects.none(),
        widget=forms.RadioSelect(attrs={'class': 'form-check-input'}),
        empty_label=None,
        error_messages={
            'required': 'Select a book to vote for.',
            'invalid_choice': 'Select one of the books in this poll.',
        },
    )

    def __init__(self, *args, poll, **kwargs):
        super().__init__(*args, **kwargs)
        self.poll = poll
        self.fields['option'].queryset = poll.poll_options.select_related('book').prefetch_related('book__authors')


class ClubFilterForm(BootstrapFormMixin, forms.Form):
    VISIBILITY_CHOICES = [('', 'All clubs'), ('public', 'Public only'), ('private', 'Private only')]
    SORT_CHOICES = [
        ('name', 'Name (A-Z)'),
        ('-member_count', 'Most members'),
        ('-created_at', 'Newest'),
    ]

    q = forms.CharField(
        label='Search',
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={'placeholder': 'Club name or topic'}),
    )
    visibility = forms.ChoiceField(label='Visibility', choices=VISIBILITY_CHOICES, required=False)
    sort = forms.ChoiceField(label='Sort by', choices=SORT_CHOICES, required=False)
    mine = forms.BooleanField(label='Only my clubs', required=False)

    def filter_queryset(self, queryset, user):
        if not self.is_valid():
            return queryset
        data = self.cleaned_data
        queryset = queryset.search(data.get('q'))
        if data.get('visibility') == 'public':
            queryset = queryset.filter(is_private=False)
        elif data.get('visibility') == 'private':
            queryset = queryset.filter(is_private=True)
        if data.get('mine') and getattr(user, 'is_authenticated', False):
            queryset = queryset.for_member(user)
        return queryset.order_by(data.get('sort') or 'name', 'name')

    def has_active_filters(self):
        if not self.is_valid():
            return False
        return any(value not in (None, '', False) for key, value in self.cleaned_data.items() if key != 'sort')
