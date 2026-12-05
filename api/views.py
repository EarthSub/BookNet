from django.db.models import Prefetch, Q
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import permissions, viewsets
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.decorators import action
from rest_framework.throttling import ScopedRateThrottle

from api.filters import BookFilter, ReadingListFilter, ReviewFilter
from api.permissions import HasAddPermission, IsOwnerOrReadOnly
from api.serializers import (
    BookDetailSerializer,
    BookListSerializer,
    ClubSerializer,
    ReadingListEntrySerializer,
    ReviewSerializer,
)
from catalog.models import Book
from clubs.models import Club, Membership
from library.models import ReadingListEntry
from reviews.models import Review


class WriteThrottleMixin:
    write_scope = 'write'
    write_actions = ('create', 'update', 'partial_update', 'destroy')

    def get_throttles(self):
        throttles = super().get_throttles()
        if self.action in self.write_actions:
            throttle = ScopedRateThrottle()
            self.throttle_scope = self.write_scope
            throttles.append(throttle)
        return throttles


@extend_schema_view(
    list=extend_schema(summary='List books', description='Public catalog with search, filters and ordering.'),
    retrieve=extend_schema(summary='Book details'),
    reviews=extend_schema(summary='Reviews of one book', responses=ReviewSerializer(many=True)),
)
class BookViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.AllowAny]
    filterset_class = BookFilter
    search_fields = ['title', 'authors__name', 'isbn']
    ordering_fields = ['title', 'average_rating', 'ratings_count', 'publication_year', 'created_at']
    ordering = ['title', 'pk']

    def get_queryset(self):
        return Book.objects.with_related()

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return BookDetailSerializer
        return BookListSerializer

    @action(detail=True, methods=['get'], filterset_class=None, search_fields=['title', 'text'],
            ordering_fields=['created_at', 'rating'], ordering=['-created_at', '-pk'])
    def reviews(self, request, pk=None):
        book = self.get_object()
        queryset = Review.objects.with_related().filter(book=book)
        queryset = self.filter_queryset(queryset)
        page = self.paginate_queryset(queryset)
        serializer = ReviewSerializer(page, many=True, context=self.get_serializer_context())
        return self.get_paginated_response(serializer.data)


@extend_schema_view(
    list=extend_schema(summary='List reviews'),
    retrieve=extend_schema(summary='Review details'),
    create=extend_schema(summary='Write a review'),
    update=extend_schema(summary='Replace your review'),
    partial_update=extend_schema(summary='Edit your review'),
    destroy=extend_schema(summary='Delete your review'),
)
class ReviewViewSet(WriteThrottleMixin, viewsets.ModelViewSet):
    serializer_class = ReviewSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, HasAddPermission, IsOwnerOrReadOnly]
    filterset_class = ReviewFilter
    search_fields = ['title', 'text', 'book__title']
    ordering_fields = ['created_at', 'rating']
    ordering = ['-created_at', '-pk']
    write_scope = 'review_write'
    owner_field = 'author'

    def get_queryset(self):
        return Review.objects.with_related()

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)


@extend_schema_view(
    list=extend_schema(summary='List the clubs you can see'),
    retrieve=extend_schema(summary='Club details'),
)
class ClubViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ClubSerializer
    permission_classes = [permissions.IsAuthenticated]
    search_fields = ['name', 'description']
    ordering_fields = ['name', 'created_at', 'member_count']
    ordering = ['name', 'pk']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Club.objects.none()
        user = self.request.user
        active_club_ids = Membership.objects.filter(user=user, status=Membership.Status.ACTIVE).values('club_id')
        visible = Q(is_private=False) | Q(owner=user) | Q(pk__in=active_club_ids)
        my_memberships = Prefetch(
            'memberships',
            queryset=Membership.objects.filter(user=user),
            to_attr='my_memberships',
        )
        return (
            Club.objects.with_member_count()
            .filter(visible)
            .select_related('owner')
            .prefetch_related('books', my_memberships)
        )


@extend_schema_view(
    list=extend_schema(summary='List your reading list'),
    retrieve=extend_schema(summary='One entry of your reading list'),
    create=extend_schema(summary='Add a book to your reading list'),
    update=extend_schema(summary='Replace a reading list entry'),
    partial_update=extend_schema(summary='Change status, finish date or note'),
    destroy=extend_schema(summary='Remove a book from your reading list'),
)
class ReadingListViewSet(WriteThrottleMixin, viewsets.ModelViewSet):
    serializer_class = ReadingListEntrySerializer
    permission_classes = [permissions.IsAuthenticated, HasAddPermission]
    filterset_class = ReadingListFilter
    search_fields = ['book__title', 'note']
    ordering_fields = ['updated_at', 'created_at', 'status']
    ordering = ['-updated_at', '-pk']
    write_scope = 'reading_list_write'

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return ReadingListEntry.objects.none()
        return ReadingListEntry.objects.select_related('book').filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ObtainTokenView(ObtainAuthToken):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'
