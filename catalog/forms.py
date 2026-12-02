from django import forms

from catalog.models import Author, Book, Genre
from catalog.validators import normalize_isbn, validate_isbn
from core.forms import BootstrapFormMixin


class BookForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Book
        fields = ('title', 'authors', 'genres', 'publication_year', 'pages', 'isbn', 'description', 'cover')
        labels = {
            'title': 'Title',
            'authors': 'Authors',
            'genres': 'Genres',
            'publication_year': 'Publication year',
            'pages': 'Number of pages',
            'isbn': 'ISBN',
            'description': 'Description',
            'cover': 'Cover image',
        }
        help_texts = {
            'authors': 'Hold Ctrl (Cmd on Mac) to select several. Missing an author? Add them first.',
            'genres': 'Hold Ctrl (Cmd on Mac) to select several.',
            'publication_year': 'The year the book was first published.',
            'isbn': 'ISBN-10 or ISBN-13. Hyphens and spaces are allowed.',
            'cover': 'JPEG or PNG image, up to 3 MB.',
        }
        error_messages = {
            'title': {
                'required': 'Please enter the title of the book.',
                'max_length': 'The title is too long (200 characters at most).',
            },
            'authors': {'required': 'Select at least one author.'},
            'genres': {'required': 'Select at least one genre.'},
            'publication_year': {
                'invalid': 'Enter the year as a whole number, for example 1937.',
                'min_value': 'The publication year must be 1000 or later.',
            },
            'pages': {
                'invalid': 'Enter the number of pages as a whole number.',
                'min_value': 'A book must have at least one page.',
                'max_value': 'That is too many pages. The limit is 20000.',
            },
        }
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. The Hobbit'}),
            'authors': forms.SelectMultiple(attrs={'size': 6}),
            'genres': forms.SelectMultiple(attrs={'size': 6}),
            'publication_year': forms.NumberInput(attrs={'placeholder': 'e.g. 1937'}),
            'pages': forms.NumberInput(attrs={'placeholder': 'e.g. 310'}),
            'isbn': forms.TextInput(attrs={'placeholder': 'e.g. 978-0-261-10221-7'}),
            'description': forms.Textarea(attrs={'rows': 5, 'placeholder': 'What is this book about?'}),
        }

    def clean_title(self):
        title = ' '.join(self.cleaned_data['title'].split())
        if len(title) < 2:
            raise forms.ValidationError('The title must be at least 2 characters long.')
        return title

    def clean_isbn(self):
        isbn = self.cleaned_data.get('isbn')
        if not isbn:
            return None
        validate_isbn(isbn)
        return normalize_isbn(isbn)


class AuthorForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Author
        fields = ('name', 'birth_date', 'biography', 'photo')
        labels = {
            'name': 'Full name',
            'birth_date': 'Date of birth',
            'biography': 'Biography',
            'photo': 'Photo',
        }
        help_texts = {
            'birth_date': 'Optional. Helps to tell authors with the same name apart.',
            'photo': 'JPEG or PNG image, up to 2 MB.',
        }
        error_messages = {
            'name': {
                'required': 'Please enter the name of the author.',
                'max_length': 'The name is too long (120 characters at most).',
            },
            'birth_date': {'invalid': 'Enter a valid date, for example 1892-01-03.'},
        }
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. J. R. R. Tolkien'}),
            'birth_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'biography': forms.Textarea(attrs={'rows': 5, 'placeholder': 'A few words about the author'}),
        }

    def clean_name(self):
        return ' '.join(self.cleaned_data['name'].split())

    def clean(self):
        cleaned_data = super().clean()
        name = cleaned_data.get('name')
        if name and 'birth_date' in cleaned_data:
            duplicates = Author.objects.filter(name__iexact=name, birth_date=cleaned_data['birth_date'])
            if self.instance.pk:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                raise forms.ValidationError('An author with this name and date of birth already exists.')
        return cleaned_data


class GenreForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Genre
        fields = ('name', 'description')
        labels = {'name': 'Genre name', 'description': 'Description'}
        help_texts = {'description': 'Optional. A short explanation of the genre.'}
        error_messages = {
            'name': {
                'required': 'Please enter the name of the genre.',
                'unique': 'A genre with this name already exists.',
            },
        }
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Science fiction'}),
            'description': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Optional description'}),
        }

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        duplicates = Genre.objects.filter(name__iexact=name)
        if self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError('A genre with this name already exists.')
        return name


class BookFilterForm(BootstrapFormMixin, forms.Form):
    SORT_CHOICES = [
        ('title', 'Title (A-Z)'),
        ('-title', 'Title (Z-A)'),
        ('-publication_year', 'Newest published'),
        ('publication_year', 'Oldest published'),
        ('-average_rating', 'Top rated'),
        ('-created_at', 'Recently added'),
    ]
    RATING_CHOICES = [('', 'Any rating')] + [(str(value), f'{value}+ stars') for value in range(1, 6)]

    q = forms.CharField(
        label='Search',
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={'placeholder': 'Title, author or ISBN'}),
    )
    genre = forms.ModelChoiceField(
        label='Genre',
        queryset=Genre.objects.all(),
        required=False,
        empty_label='All genres',
        error_messages={'invalid_choice': 'Select a genre from the list.'},
    )
    author = forms.ModelChoiceField(
        label='Author',
        queryset=Author.objects.all(),
        required=False,
        empty_label='All authors',
        error_messages={'invalid_choice': 'Select an author from the list.'},
    )
    year_from = forms.IntegerField(
        label='Published from',
        required=False,
        min_value=1000,
        widget=forms.NumberInput(attrs={'placeholder': 'Year'}),
        error_messages={'invalid': 'Enter a valid year.', 'min_value': 'The year must be 1000 or later.'},
    )
    year_to = forms.IntegerField(
        label='Published to',
        required=False,
        min_value=1000,
        widget=forms.NumberInput(attrs={'placeholder': 'Year'}),
        error_messages={'invalid': 'Enter a valid year.', 'min_value': 'The year must be 1000 or later.'},
    )
    min_rating = forms.TypedChoiceField(
        label='Rating',
        choices=RATING_CHOICES,
        coerce=int,
        empty_value=None,
        required=False,
    )
    sort = forms.ChoiceField(label='Sort by', choices=SORT_CHOICES, required=False)

    def clean(self):
        cleaned_data = super().clean()
        year_from = cleaned_data.get('year_from')
        year_to = cleaned_data.get('year_to')
        if year_from and year_to and year_from > year_to:
            raise forms.ValidationError('"Published from" cannot be later than "Published to".')
        return cleaned_data

    def filter_queryset(self, queryset):
        if not self.is_valid():
            return queryset
        data = self.cleaned_data
        queryset = queryset.search(data.get('q'))
        if data.get('genre'):
            queryset = queryset.filter(genres=data['genre'])
        if data.get('author'):
            queryset = queryset.filter(authors=data['author'])
        queryset = queryset.published_between(data.get('year_from'), data.get('year_to'))
        if data.get('min_rating'):
            queryset = queryset.rated_at_least(data['min_rating'])
        return queryset.order_by(data.get('sort') or 'title', 'title')

    def has_active_filters(self):
        if not self.is_valid():
            return False
        return any(
            value not in (None, '', [])
            for key, value in self.cleaned_data.items()
            if key != 'sort'
        )


class AuthorSearchForm(BootstrapFormMixin, forms.Form):
    q = forms.CharField(
        label='Search authors',
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={'placeholder': 'Search by name'}),
    )
