from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from catalog.models import Book
from core.mixins import ConfirmDeleteMixin, OwnerRequiredMixin, PageTitleMixin
from library.forms import LibraryFilterForm, ReadingListEntryForm
from library.models import ReadingListEntry


class MyLibraryView(LoginRequiredMixin, PageTitleMixin, ListView):
    model = ReadingListEntry
    template_name = 'library/library.html'
    context_object_name = 'entries'
    paginate_by = 12
    page_title = 'My library'

    def get_queryset(self):
        entries = ReadingListEntry.objects.with_related().for_user(self.request.user)
        self.filter_form = LibraryFilterForm(self.request.GET)
        self.current_status = ''
        if self.filter_form.is_valid() and self.filter_form.cleaned_data['status']:
            self.current_status = self.filter_form.cleaned_data['status']
            entries = entries.with_status(self.current_status)
        return entries

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        counts = ReadingListEntry.objects.for_user(self.request.user).status_counts()
        context['status_counts'] = counts
        context['total_count'] = sum(counts.values())
        context['current_status'] = self.current_status
        context['status_tabs'] = [
            (value, label, counts[value]) for value, label in ReadingListEntry.Status.choices
        ]
        return context


class EntryCreateView(PermissionRequiredMixin, PageTitleMixin, SuccessMessageMixin, CreateView):
    model = ReadingListEntry
    form_class = ReadingListEntryForm
    template_name = 'library/entry_form.html'
    permission_required = 'library.add_readinglistentry'
    success_message = 'The book was added to your library.'
    success_url = reverse_lazy('library:my-library')

    def get_book(self):
        if not hasattr(self, '_book'):
            self._book = get_object_or_404(Book.objects.prefetch_related('authors'), pk=self.kwargs['book_pk'])
        return self._book

    def get_page_title(self):
        return f'Add {self.get_book().title} to your library'

    def redirect_if_present(self):
        existing = ReadingListEntry.objects.filter(user=self.request.user, book=self.get_book()).first()
        if existing is None:
            return None
        messages.info(self.request, 'This book is already in your library. You can change its status here.')
        return redirect('library:entry-update', pk=existing.pk)

    def get(self, request, *args, **kwargs):
        return self.redirect_if_present() or super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        return self.redirect_if_present() or super().post(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        kwargs['book'] = self.get_book()
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['book'] = self.get_book()
        context['cancel_url'] = self.get_book().get_absolute_url()
        return context


class EntryUpdateView(OwnerRequiredMixin, PageTitleMixin, SuccessMessageMixin, UpdateView):
    model = ReadingListEntry
    form_class = ReadingListEntryForm
    template_name = 'library/entry_form.html'
    owner_field = 'user'
    success_message = 'Your library was updated.'
    success_url = reverse_lazy('library:my-library')

    def get_queryset(self):
        return ReadingListEntry.objects.with_related()

    def get_page_title(self):
        return f'Update {self.object.book.title}'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['book'] = self.object.book
        context['cancel_url'] = reverse_lazy('library:my-library')
        return context


class EntryDeleteView(OwnerRequiredMixin, PageTitleMixin, ConfirmDeleteMixin, DeleteView):
    model = ReadingListEntry
    template_name = 'library/entry_confirm_delete.html'
    owner_field = 'user'
    success_url = reverse_lazy('library:my-library')
    success_message = 'The book was removed from your library.'

    def get_queryset(self):
        return ReadingListEntry.objects.with_related()

    def get_page_title(self):
        return f'Remove {self.object.book.title}'


class EntryStatusView(LoginRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request, pk, status):
        entry = get_object_or_404(ReadingListEntry, pk=pk, user=request.user)
        if status not in ReadingListEntry.Status.values:
            messages.error(request, 'Unknown reading status.')
            return redirect('library:my-library')
        entry.status = status
        entry.finished_on = None
        if status == ReadingListEntry.Status.READ:
            entry.finished_on = timezone.localdate()
        entry.save()
        messages.success(request, f'"{entry.book.title}" moved to "{entry.get_status_display()}".')
        next_url = request.POST.get('next', '')
        if next_url and url_has_allowed_host_and_scheme(next_url, {request.get_host()}, request.is_secure()):
            return redirect(next_url)
        return redirect('library:my-library')
