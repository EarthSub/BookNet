from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from catalog.models import Book
from core.mixins import ConfirmDeleteMixin, OwnerRequiredMixin, PageTitleMixin
from reviews.forms import ReviewFilterForm, ReviewForm
from reviews.models import Review


class ReviewListView(PageTitleMixin, ListView):
    model = Review
    template_name = 'reviews/review_list.html'
    context_object_name = 'reviews'
    paginate_by = 10
    page_title = 'Community reviews'

    def get_book(self):
        return None

    def get_base_queryset(self):
        queryset = Review.objects.with_related()
        book = self.get_book()
        if book is not None:
            queryset = queryset.for_book(book)
        return queryset

    def get_queryset(self):
        self.filter_form = ReviewFilterForm(self.request.GET)
        return self.filter_form.filter_queryset(self.get_base_queryset())

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['filter_form'] = self.filter_form
        context['filters_active'] = self.filter_form.has_active_filters()
        context['book'] = self.get_book()
        context['show_book'] = context['book'] is None
        return context


class BookReviewListView(ReviewListView):

    def get_book(self):
        if not hasattr(self, '_book'):
            self._book = get_object_or_404(Book, pk=self.kwargs['book_pk'])
        return self._book

    def get_page_title(self):
        return f'Reviews of {self.get_book().title}'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['rating_breakdown'] = Review.objects.for_book(self.get_book()).rating_breakdown()
        return context


class MyReviewListView(LoginRequiredMixin, ReviewListView):
    page_title = 'My reviews'

    def get_base_queryset(self):
        return super().get_base_queryset().filter(author=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['only_mine'] = True
        return context


class ReviewCreateView(PermissionRequiredMixin, PageTitleMixin, SuccessMessageMixin, CreateView):
    model = Review
    form_class = ReviewForm
    template_name = 'reviews/review_form.html'
    permission_required = 'reviews.add_review'
    success_message = 'Thank you! Your review was published.'

    def get_book(self):
        if not hasattr(self, '_book'):
            self._book = get_object_or_404(Book, pk=self.kwargs['book_pk'])
        return self._book

    def get_page_title(self):
        return f'Review {self.get_book().title}'

    def redirect_if_reviewed(self):
        existing = Review.objects.filter(book=self.get_book(), author=self.request.user).first()
        if existing is None:
            return None
        messages.info(self.request, 'You have already reviewed this book. You can edit your review here.')
        return redirect('reviews:review-update', pk=existing.pk)

    def get(self, request, *args, **kwargs):
        return self.redirect_if_reviewed() or super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        return self.redirect_if_reviewed() or super().post(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['book'] = self.get_book()
        kwargs['author'] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['book'] = self.get_book()
        context['cancel_url'] = self.get_book().get_absolute_url()
        return context

    def get_success_url(self):
        return self.get_book().get_absolute_url()


class ReviewUpdateView(OwnerRequiredMixin, PageTitleMixin, SuccessMessageMixin, UpdateView):
    model = Review
    form_class = ReviewForm
    template_name = 'reviews/review_form.html'
    owner_field = 'author'
    moderator_permission = 'reviews.change_review'
    success_message = 'The review was updated.'

    def get_queryset(self):
        return Review.objects.with_related()

    def get_page_title(self):
        return f'Edit review of {self.object.book.title}'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['book'] = self.object.book
        context['cancel_url'] = self.object.book.get_absolute_url()
        return context

    def get_success_url(self):
        return self.object.book.get_absolute_url()


class ReviewDeleteView(OwnerRequiredMixin, PageTitleMixin, ConfirmDeleteMixin, DeleteView):
    model = Review
    template_name = 'reviews/review_confirm_delete.html'
    owner_field = 'author'
    moderator_permission = 'reviews.delete_review'
    success_message = 'The review was deleted.'

    def get_queryset(self):
        return Review.objects.with_related()

    def get_page_title(self):
        return f'Delete review of {self.object.book.title}'

    def get_success_url(self):
        return reverse('catalog:book-detail', kwargs={'pk': self.object.book_id})
