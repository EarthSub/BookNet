from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, FormView, ListView, UpdateView

from clubs.forms import BookPollForm, ClubFilterForm, ClubForm, MeetingForm, VoteForm
from clubs.mixins import (
    ClubAccessMixin,
    ClubActionMixin,
    ClubFromObjectMixin,
    ClubFromUrlMixin,
    ClubManagerMixin,
)
from clubs.models import BookPoll, Club, Meeting, Membership, Vote
from core.mixins import ConfirmDeleteMixin, OwnerRequiredMixin, PageTitleMixin
from notifications.tasks import notify_poll_created


class ClubListView(PageTitleMixin, ListView):
    model = Club
    template_name = 'clubs/club_list.html'
    context_object_name = 'clubs'
    paginate_by = 9
    page_title = 'Reading clubs'

    def get_queryset(self):
        self.filter_form = ClubFilterForm(self.request.GET)
        queryset = Club.objects.with_member_count().select_related('owner').order_by('name')
        return self.filter_form.filter_queryset(queryset, self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['filter_form'] = self.filter_form
        context['filters_active'] = self.filter_form.has_active_filters()
        return context


class ClubDetailView(PageTitleMixin, DetailView):
    model = Club
    template_name = 'clubs/club_detail.html'
    context_object_name = 'club'

    def get_queryset(self):
        return Club.objects.with_member_count().select_related('owner')

    def get_page_title(self):
        return self.object.name

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        club = self.object
        user = self.request.user
        membership = club.get_membership(user)
        is_manager = club.can_be_managed_by(user)
        can_view_content = club.can_be_viewed_by(user)
        context.update({
            'membership': membership,
            'is_owner': user.is_authenticated and club.owner_id == user.pk,
            'is_manager': is_manager,
            'can_view_content': can_view_content,
            'can_delete': club.can_be_managed_by(user, 'clubs.delete_club'),
        })
        if can_view_content:
            context['upcoming_meetings'] = club.meetings.upcoming().select_related('book')[:5]
            context['open_polls'] = club.polls.open()
            context['shelf_books'] = club.books.with_related()
            context['members'] = (
                club.memberships.filter(status=Membership.Status.ACTIVE)
                .select_related('user', 'user__profile')
            )
        if is_manager:
            context['pending_requests'] = (
                club.memberships.filter(status=Membership.Status.PENDING).select_related('user')
            )
        return context


class ClubCreateView(PermissionRequiredMixin, PageTitleMixin, SuccessMessageMixin, CreateView):
    model = Club
    form_class = ClubForm
    template_name = 'clubs/club_form.html'
    permission_required = 'clubs.add_club'
    page_title = 'Create a club'
    success_message = 'Your club has been created.'

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)


class ClubUpdateView(OwnerRequiredMixin, PageTitleMixin, SuccessMessageMixin, UpdateView):
    model = Club
    form_class = ClubForm
    template_name = 'clubs/club_form.html'
    owner_field = 'owner'
    moderator_permission = 'clubs.change_club'
    success_message = 'The club was updated.'

    def get_page_title(self):
        return f'Edit {self.object.name}'

    def form_valid(self, form):
        became_public = 'is_private' in form.changed_data and not form.cleaned_data['is_private']
        response = super().form_valid(form)
        if became_public:
            self.object.memberships.filter(status=Membership.Status.PENDING).update(
                status=Membership.Status.ACTIVE,
                joined_at=timezone.now(),
            )
        return response


class ClubDeleteView(OwnerRequiredMixin, PageTitleMixin, ConfirmDeleteMixin, DeleteView):
    model = Club
    template_name = 'clubs/club_confirm_delete.html'
    owner_field = 'owner'
    moderator_permission = 'clubs.delete_club'
    success_url = reverse_lazy('clubs:club-list')
    success_message = 'The club was deleted.'

    def get_page_title(self):
        return f'Delete {self.object.name}'


class ClubJoinView(ClubActionMixin, View):

    def post(self, request, pk):
        club = get_object_or_404(Club, pk=pk)
        status = Membership.Status.PENDING if club.is_private else Membership.Status.ACTIVE
        membership, created = Membership.objects.get_or_create(
            club=club,
            user=request.user,
            defaults={'role': Membership.Role.MEMBER, 'status': status},
        )
        if not created:
            if membership.is_active:
                messages.info(request, 'You are already a member of this club.')
            else:
                messages.info(request, 'Your request to join is still waiting for approval.')
        elif status == Membership.Status.PENDING:
            messages.success(request, 'Your request was sent. The club owner will review it.')
        else:
            messages.success(request, f'Welcome to {club.name}!')
        return redirect(club)


class ClubLeaveView(ClubActionMixin, View):

    def post(self, request, pk):
        club = get_object_or_404(Club, pk=pk)
        membership = club.get_membership(request.user)
        if membership is None:
            messages.info(request, 'You are not a member of this club.')
        elif membership.is_owner:
            messages.error(request, 'The owner cannot leave the club. Delete the club instead.')
        else:
            was_pending = not membership.is_active
            membership.delete()
            messages.success(
                request,
                'Your request was cancelled.' if was_pending else f'You left {club.name}.',
            )
        return redirect(club)


class MembershipApproveView(ClubActionMixin, View):

    def post(self, request, pk):
        membership = get_object_or_404(Membership.objects.select_related('club', 'user'), pk=pk)
        self.get_club_or_403(membership.club)
        if membership.is_active:
            messages.info(request, f'{membership.user.username} is already a member.')
        else:
            membership.approve()
            messages.success(request, f'{membership.user.username} was approved.')
        return redirect(membership.club)


class MembershipRemoveView(ClubActionMixin, View):

    def post(self, request, pk):
        membership = get_object_or_404(Membership.objects.select_related('club', 'user'), pk=pk)
        self.get_club_or_403(membership.club)
        if membership.is_owner:
            messages.error(request, 'The owner cannot be removed from the club.')
        else:
            membership.delete()
            messages.success(request, f'{membership.user.username} was removed from the club.')
        return redirect(membership.club)


class MeetingListView(ClubFromUrlMixin, ClubAccessMixin, PageTitleMixin, ListView):
    model = Meeting
    template_name = 'clubs/meeting_list.html'
    context_object_name = 'meetings'
    paginate_by = 10

    def get_queryset(self):
        queryset = self.get_club().meetings.select_related('book')
        if self.request.GET.get('when') == 'past':
            return queryset.past()
        return queryset.upcoming()

    def get_page_title(self):
        return f'Meetings of {self.get_club().name}'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['showing_past'] = self.request.GET.get('when') == 'past'
        context['is_manager'] = self.get_club().can_be_managed_by(self.request.user, 'clubs.change_meeting')
        return context


class MeetingDetailView(ClubFromObjectMixin, ClubAccessMixin, PageTitleMixin, DetailView):
    model = Meeting
    template_name = 'clubs/meeting_detail.html'
    context_object_name = 'meeting'

    def get_queryset(self):
        return Meeting.objects.select_related('club', 'book', 'created_by')

    def get_page_title(self):
        return self.get_object().title

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        club = self.get_club()
        context['can_edit'] = club.can_be_managed_by(self.request.user, 'clubs.change_meeting')
        context['can_delete'] = club.can_be_managed_by(self.request.user, 'clubs.delete_meeting')
        return context


class MeetingCreateView(ClubFromUrlMixin, ClubManagerMixin, PageTitleMixin, SuccessMessageMixin, CreateView):
    model = Meeting
    form_class = MeetingForm
    template_name = 'clubs/meeting_form.html'
    page_title = 'Schedule a meeting'
    success_message = 'The meeting was scheduled.'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['club'] = self.get_club()
        return kwargs

    def form_valid(self, form):
        form.instance.club = self.get_club()
        form.instance.created_by = self.request.user
        return super().form_valid(form)


class MeetingUpdateView(ClubFromObjectMixin, ClubManagerMixin, PageTitleMixin, SuccessMessageMixin, UpdateView):
    model = Meeting
    form_class = MeetingForm
    template_name = 'clubs/meeting_form.html'
    manage_permission = 'clubs.change_meeting'
    success_message = 'The meeting was updated.'

    def get_queryset(self):
        return Meeting.objects.select_related('club')

    def get_page_title(self):
        return f'Edit {self.get_object().title}'


class MeetingDeleteView(ClubFromObjectMixin, ClubManagerMixin, PageTitleMixin, ConfirmDeleteMixin, DeleteView):
    model = Meeting
    template_name = 'clubs/meeting_confirm_delete.html'
    manage_permission = 'clubs.delete_meeting'
    success_message = 'The meeting was deleted.'

    def get_queryset(self):
        return Meeting.objects.select_related('club')

    def get_success_url(self):
        return reverse('clubs:meeting-list', kwargs={'club_pk': self.object.club_id})

    def get_page_title(self):
        return f'Delete {self.get_object().title}'


def build_poll_context(poll, user):
    club = poll.club
    my_vote = (
        Vote.objects.filter(poll=poll, user=user).select_related('option').first()
        if user.is_authenticated
        else None
    )
    is_member = club.is_active_member(user) if user.is_authenticated else False
    can_manage = club.can_be_managed_by(user)
    results = list(poll.results())
    return {
        'poll': poll,
        'club': club,
        'results': results,
        'total_votes': sum(option.vote_count for option in results),
        'my_vote': my_vote,
        'can_vote': poll.is_open and (is_member or club.owner_id == getattr(user, 'pk', None)),
        'show_results': (not poll.is_open) or my_vote is not None or can_manage,
        'winner': poll.winner() if not poll.is_open else None,
        'can_manage': can_manage,
        'can_delete': club.can_be_managed_by(user, 'clubs.delete_bookpoll'),
    }


class PollDetailView(ClubFromObjectMixin, ClubAccessMixin, PageTitleMixin, DetailView):
    model = BookPoll
    template_name = 'clubs/poll_detail.html'
    context_object_name = 'poll'

    def get_queryset(self):
        return BookPoll.objects.select_related('club', 'created_by')

    def get_page_title(self):
        return self.get_object().question

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        poll_context = build_poll_context(self.get_object(), self.request.user)
        context.update(poll_context)
        initial = {'option': poll_context['my_vote'].option_id} if poll_context['my_vote'] else {}
        context['form'] = VoteForm(poll=self.get_object(), initial=initial)
        return context


class PollCreateView(ClubFromUrlMixin, ClubManagerMixin, PageTitleMixin, SuccessMessageMixin, CreateView):
    model = BookPoll
    form_class = BookPollForm
    template_name = 'clubs/poll_form.html'
    page_title = 'Start a poll'
    success_message = 'The poll is open. Members can vote now.'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['club'] = self.get_club()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        response = super().form_valid(form)
        poll_id = self.object.pk
        transaction.on_commit(lambda: notify_poll_created.delay(poll_id))
        return response


class PollVoteView(LoginRequiredMixin, PageTitleMixin, FormView):
    form_class = VoteForm
    template_name = 'clubs/poll_detail.html'
    http_method_names = ['post']

    def dispatch(self, request, *args, **kwargs):
        self.poll = get_object_or_404(BookPoll.objects.select_related('club'), pk=kwargs['pk'])
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        club = self.poll.club
        if not (club.is_active_member(request.user) or club.owner_id == request.user.pk):
            raise PermissionDenied
        if not self.poll.is_open:
            messages.error(request, 'Voting in this poll has closed.')
            return redirect(self.poll)
        return super().post(request, *args, **kwargs)

    def get_page_title(self):
        return self.poll.question

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['poll'] = self.poll
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(build_poll_context(self.poll, self.request.user))
        return context

    def form_valid(self, form):
        Vote.objects.update_or_create(
            poll=self.poll,
            user=self.request.user,
            defaults={'option': form.cleaned_data['option']},
        )
        messages.success(self.request, 'Your vote was saved. You can change it until voting closes.')
        return redirect(self.poll)


class PollCloseView(ClubActionMixin, View):

    def post(self, request, pk):
        poll = get_object_or_404(BookPoll.objects.select_related('club'), pk=pk)
        self.get_club_or_403(poll.club, 'clubs.change_bookpoll')
        poll.close()
        messages.success(request, 'The poll was closed.')
        return redirect(poll)


class PollDeleteView(ClubFromObjectMixin, ClubManagerMixin, PageTitleMixin, ConfirmDeleteMixin, DeleteView):
    model = BookPoll
    template_name = 'clubs/poll_confirm_delete.html'
    manage_permission = 'clubs.delete_bookpoll'
    success_message = 'The poll was deleted.'

    def get_queryset(self):
        return BookPoll.objects.select_related('club')

    def get_success_url(self):
        return self.object.club.get_absolute_url()

    def get_page_title(self):
        return f'Delete {self.get_object().question}'
