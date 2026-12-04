from django import forms
from django.db.models import Q

from core.forms import BootstrapFormMixin
from reviews.models import Review

RATING_LABELS = {
    5: '5 - Excellent',
    4: '4 - Very good',
    3: '3 - Good',
    2: '2 - Fair',
    1: '1 - Poor',
}


class ReviewForm(BootstrapFormMixin, forms.ModelForm):
    rating = forms.TypedChoiceField(
        label='Your rating',
        choices=[('', 'Choose a rating')] + [(value, label) for value, label in RATING_LABELS.items()],
        coerce=int,
        error_messages={
            'required': 'Please choose a rating from 1 to 5.',
            'invalid_choice': 'Choose a rating from the list.',
        },
    )

    class Meta:
        model = Review
        fields = ('rating', 'title', 'text')
        labels = {'title': 'Headline', 'text': 'Your review'}
        help_texts = {
            'title': 'Optional. A short summary of your opinion.',
            'text': f'At least {Review.MIN_TEXT_LENGTH} characters. Please avoid spoilers or mark them clearly.',
        }
        error_messages = {
            'text': {'required': 'Please write a few words about the book.'},
        }
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. A cosy adventure'}),
            'text': forms.Textarea(attrs={'rows': 6, 'placeholder': 'What did you think of this book?'}),
        }

    def __init__(self, *args, book=None, author=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.book = book or getattr(self.instance, 'book', None)
        self.author = author or getattr(self.instance, 'author', None)

    def clean_title(self):
        return ' '.join(self.cleaned_data.get('title', '').split())

    def clean_text(self):
        text = self.cleaned_data['text'].strip()
        if len(text) < Review.MIN_TEXT_LENGTH:
            raise forms.ValidationError(
                f'Your review is too short. Please write at least {Review.MIN_TEXT_LENGTH} characters.'
            )
        return text

    def clean(self):
        cleaned_data = super().clean()
        if not self.instance.pk and self.book and self.author:
            if Review.objects.filter(book=self.book, author=self.author).exists():
                raise forms.ValidationError('You have already reviewed this book.')
        return cleaned_data

    def save(self, commit=True):
        if not self.instance.pk:
            self.instance.book = self.book
            self.instance.author = self.author
        return super().save(commit=commit)


class ReviewFilterForm(BootstrapFormMixin, forms.Form):
    SORT_CHOICES = [
        ('-created_at', 'Newest first'),
        ('created_at', 'Oldest first'),
        ('-rating', 'Highest rated'),
        ('rating', 'Lowest rated'),
    ]
    RATING_CHOICES = [('', 'Any rating')] + [(str(value), f'{value} star{"s" if value > 1 else ""}') for value in range(5, 0, -1)]

    q = forms.CharField(
        label='Search',
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={'placeholder': 'Book title or words in the review'}),
    )
    rating = forms.TypedChoiceField(
        label='Rating',
        choices=RATING_CHOICES,
        coerce=int,
        empty_value=None,
        required=False,
    )
    sort = forms.ChoiceField(label='Sort by', choices=SORT_CHOICES, required=False)

    def filter_queryset(self, queryset):
        if not self.is_valid():
            return queryset
        data = self.cleaned_data
        term = (data.get('q') or '').strip()
        if term:
            queryset = queryset.filter(
                Q(book__title__icontains=term) | Q(text__icontains=term) | Q(title__icontains=term)
            )
        if data.get('rating'):
            queryset = queryset.filter(rating=data['rating'])
        return queryset.order_by(data.get('sort') or '-created_at', '-pk')

    def has_active_filters(self):
        if not self.is_valid():
            return False
        return any(value not in (None, '') for key, value in self.cleaned_data.items() if key != 'sort')
