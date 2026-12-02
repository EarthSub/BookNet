from django.contrib.auth.mixins import PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Count
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from catalog.forms import AuthorForm, AuthorSearchForm, BookFilterForm, BookForm, GenreForm
from catalog.models import Author, Book, Genre
from core.mixins import ConfirmDeleteMixin, OwnerRequiredMixin, PageTitleMixin


class BookListView(PageTitleMixin, ListView):
    model = Book
    template_name = 'catalog/book_list.html'
    context_object_name = 'books'
    paginate_by = 12
    page_title = 'Book catalog'

    def get_queryset(self):
        self.filter_form = BookFilterForm(self.request.GET)
        return self.filter_form.filter_queryset(Book.objects.with_related())

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['filter_form'] = self.filter_form
        context['filters_active'] = self.filter_form.has_active_filters()
        return context


class BookDetailView(PageTitleMixin, DetailView):
    model = Book
    template_name = 'catalog/book_detail.html'
    context_object_name = 'book'

    def get_queryset(self):
        return Book.objects.with_related().select_related('created_by')

    def get_page_title(self):
        return self.object.title

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        book = self.object
        user = self.request.user
        is_owner = user.is_authenticated and book.created_by_id == user.pk
        context['can_edit'] = is_owner or user.has_perm('catalog.change_book')
        context['can_delete'] = is_owner or user.has_perm('catalog.delete_book')
        context['related_books'] = (
            Book.objects.with_related()
            .filter(authors__in=book.authors.all())
            .exclude(pk=book.pk)
            .distinct()[:4]
        )
        return context


class BookCreateView(PermissionRequiredMixin, PageTitleMixin, SuccessMessageMixin, CreateView):
    model = Book
    form_class = BookForm
    template_name = 'catalog/book_form.html'
    permission_required = 'catalog.add_book'
    page_title = 'Add a book'
    success_message = 'The book was added to the catalog.'

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        return super().form_valid(form)


class BookUpdateView(OwnerRequiredMixin, PageTitleMixin, SuccessMessageMixin, UpdateView):
    model = Book
    form_class = BookForm
    template_name = 'catalog/book_form.html'
    owner_field = 'created_by'
    moderator_permission = 'catalog.change_book'
    success_message = 'The book was updated.'

    def get_page_title(self):
        return f'Edit {self.object.title}'


class BookDeleteView(OwnerRequiredMixin, PageTitleMixin, ConfirmDeleteMixin, DeleteView):
    model = Book
    template_name = 'catalog/book_confirm_delete.html'
    owner_field = 'created_by'
    moderator_permission = 'catalog.delete_book'
    success_url = reverse_lazy('catalog:book-list')
    success_message = 'The book was deleted.'

    def get_page_title(self):
        return f'Delete {self.object.title}'


class AuthorListView(PageTitleMixin, ListView):
    model = Author
    template_name = 'catalog/author_list.html'
    context_object_name = 'authors'
    paginate_by = 12
    page_title = 'Authors'

    def get_queryset(self):
        self.search_form = AuthorSearchForm(self.request.GET)
        queryset = Author.objects.annotate(book_count=Count('books', distinct=True)).order_by('name')
        if self.search_form.is_valid() and self.search_form.cleaned_data.get('q'):
            queryset = queryset.filter(name__icontains=self.search_form.cleaned_data['q'].strip())
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_form'] = self.search_form
        return context


class AuthorDetailView(PageTitleMixin, DetailView):
    model = Author
    template_name = 'catalog/author_detail.html'
    context_object_name = 'author'

    def get_page_title(self):
        return self.object.name

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['books'] = Book.objects.with_related().filter(authors=self.object)
        return context


class AuthorCreateView(PermissionRequiredMixin, PageTitleMixin, SuccessMessageMixin, CreateView):
    model = Author
    form_class = AuthorForm
    template_name = 'catalog/author_form.html'
    permission_required = 'catalog.add_author'
    page_title = 'Add an author'
    success_message = 'The author was added.'


class AuthorUpdateView(PermissionRequiredMixin, PageTitleMixin, SuccessMessageMixin, UpdateView):
    model = Author
    form_class = AuthorForm
    template_name = 'catalog/author_form.html'
    permission_required = 'catalog.change_author'
    success_message = 'The author was updated.'

    def get_page_title(self):
        return f'Edit {self.object.name}'


class AuthorDeleteView(PermissionRequiredMixin, PageTitleMixin, ConfirmDeleteMixin, DeleteView):
    model = Author
    template_name = 'catalog/author_confirm_delete.html'
    permission_required = 'catalog.delete_author'
    success_url = reverse_lazy('catalog:author-list')
    success_message = 'The author was deleted.'

    def get_page_title(self):
        return f'Delete {self.object.name}'


class GenreListView(PageTitleMixin, ListView):
    model = Genre
    template_name = 'catalog/genre_list.html'
    context_object_name = 'genres'
    page_title = 'Genres'

    def get_queryset(self):
        return Genre.objects.annotate(book_count=Count('books', distinct=True)).order_by('name')


class GenreCreateView(PermissionRequiredMixin, PageTitleMixin, SuccessMessageMixin, CreateView):
    model = Genre
    form_class = GenreForm
    template_name = 'catalog/genre_form.html'
    permission_required = 'catalog.add_genre'
    success_url = reverse_lazy('catalog:genre-list')
    page_title = 'Add a genre'
    success_message = 'The genre was added.'


class GenreUpdateView(PermissionRequiredMixin, PageTitleMixin, SuccessMessageMixin, UpdateView):
    model = Genre
    form_class = GenreForm
    template_name = 'catalog/genre_form.html'
    permission_required = 'catalog.change_genre'
    success_url = reverse_lazy('catalog:genre-list')
    success_message = 'The genre was updated.'

    def get_page_title(self):
        return f'Edit {self.object.name}'


class GenreDeleteView(PermissionRequiredMixin, PageTitleMixin, ConfirmDeleteMixin, DeleteView):
    model = Genre
    template_name = 'catalog/genre_confirm_delete.html'
    permission_required = 'catalog.delete_genre'
    success_url = reverse_lazy('catalog:genre-list')
    success_message = 'The genre was deleted.'

    def get_page_title(self):
        return f'Delete {self.object.name}'
