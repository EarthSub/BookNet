from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from rest_framework.reverse import reverse

from catalog.models import Author, Book, Genre
from clubs.models import Club
from library.models import ReadingListEntry
from reviews.models import Review


class GenreSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Genre
        fields = ('id', 'name')


class AuthorSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Author
        fields = ('id', 'name')


class BookSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Book
        fields = ('id', 'title')


class BookListSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name='api:book-detail')
    authors = AuthorSummarySerializer(many=True, read_only=True)
    genres = GenreSummarySerializer(many=True, read_only=True)

    class Meta:
        model = Book
        fields = (
            'id', 'url', 'title', 'authors', 'genres', 'publication_year',
            'cover', 'average_rating', 'ratings_count',
        )
        read_only_fields = fields


class BookDetailSerializer(BookListSerializer):
    reviews_url = serializers.SerializerMethodField()

    class Meta(BookListSerializer.Meta):
        fields = BookListSerializer.Meta.fields + (
            'description', 'pages', 'isbn', 'reviews_url', 'created_at',
        )
        read_only_fields = fields

    @extend_schema_field(serializers.URLField())
    def get_reviews_url(self, obj):
        return reverse('api:book-reviews', kwargs={'pk': obj.pk}, request=self.context.get('request'))


class ReviewSerializer(serializers.ModelSerializer):
    book = serializers.PrimaryKeyRelatedField(queryset=Book.objects.all())
    book_title = serializers.CharField(source='book.title', read_only=True)
    author = serializers.CharField(source='author.username', read_only=True)
    was_edited = serializers.BooleanField(read_only=True)

    class Meta:
        model = Review
        fields = (
            'id', 'book', 'book_title', 'author', 'rating', 'title', 'text',
            'was_edited', 'created_at', 'updated_at',
        )
        read_only_fields = ('id', 'book_title', 'author', 'was_edited', 'created_at', 'updated_at')
        validators = []
        extra_kwargs = {
            'rating': {'error_messages': {'required': 'Please choose a rating from 1 to 5.'}},
            'text': {
                'validators': [],
                'error_messages': {'required': 'Please write a few words about the book.'},
            },
        }

    def validate_title(self, value):
        return ' '.join(value.split())

    def validate_text(self, value):
        value = value.strip()
        if len(value) < Review.MIN_TEXT_LENGTH:
            raise serializers.ValidationError(
                f'Your review is too short. Please write at least {Review.MIN_TEXT_LENGTH} characters.'
            )
        return value

    def validate_book(self, value):
        if self.instance is not None and value != self.instance.book:
            raise serializers.ValidationError('The book of an existing review cannot be changed.')
        return value

    def validate(self, attrs):
        if self.instance is None:
            user = self.context['request'].user
            if Review.objects.filter(book=attrs['book'], author=user).exists():
                raise serializers.ValidationError({'book': 'You have already reviewed this book.'})
        return attrs


class ReadingListEntrySerializer(serializers.ModelSerializer):
    book = serializers.PrimaryKeyRelatedField(queryset=Book.objects.all())
    book_title = serializers.CharField(source='book.title', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = ReadingListEntry
        fields = (
            'id', 'book', 'book_title', 'status', 'status_display',
            'finished_on', 'note', 'created_at', 'updated_at',
        )
        read_only_fields = ('id', 'book_title', 'status_display', 'created_at', 'updated_at')
        validators = []

    def validate_note(self, value):
        return ' '.join(value.split())

    def validate_finished_on(self, value):
        if value and value > timezone.localdate():
            raise serializers.ValidationError('The finish date cannot be in the future.')
        return value

    def validate_book(self, value):
        if self.instance is not None and value != self.instance.book:
            raise serializers.ValidationError('The book of an existing entry cannot be changed.')
        return value

    def validate(self, attrs):
        if self.instance is None:
            user = self.context['request'].user
            if ReadingListEntry.objects.filter(user=user, book=attrs['book']).exists():
                raise serializers.ValidationError({'book': 'This book is already in your library.'})
        status = attrs.get('status', getattr(self.instance, 'status', ReadingListEntry.Status.WANT_TO_READ))
        if status == ReadingListEntry.Status.READ:
            if not attrs.get('finished_on') and not getattr(self.instance, 'finished_on', None):
                attrs['finished_on'] = timezone.localdate()
        else:
            if attrs.get('finished_on'):
                raise serializers.ValidationError({'finished_on': 'Only books marked as read can have a finish date.'})
            attrs['finished_on'] = None
        return attrs


class ClubSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name='api:club-detail')
    owner = serializers.CharField(source='owner.username', read_only=True)
    member_count = serializers.IntegerField(read_only=True)
    books = BookSummarySerializer(many=True, read_only=True)
    is_member = serializers.SerializerMethodField()

    class Meta:
        model = Club
        fields = (
            'id', 'url', 'name', 'description', 'owner', 'is_private',
            'member_count', 'is_member', 'books', 'created_at',
        )
        read_only_fields = fields

    @extend_schema_field(serializers.BooleanField())
    def get_is_member(self, obj):
        return any(membership.is_active for membership in getattr(obj, 'my_memberships', []))
