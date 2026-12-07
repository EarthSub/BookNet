import os
import secrets
from datetime import date, timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.groups import LIBRARIANS, MODERATORS
from catalog.models import Author, Book, Genre
from clubs.models import BookPoll, Club, Meeting, Membership, PollOption, Vote
from core.management.seed_data import catalog
from library.models import ReadingListEntry
from reviews.models import Review

COVERS_DIR = Path(__file__).resolve().parent.parent / 'seed_data' / 'covers'
PASSWORD_ENV_VARIABLE = 'SEED_PASSWORD'

User = get_user_model()


class Command(BaseCommand):
    help = 'Fill the database with demo data (safe to run more than once).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--password',
            help=f'Password for the demo accounts. Defaults to the {PASSWORD_ENV_VARIABLE} variable, otherwise a random one is generated.',
        )
        parser.add_argument('--reset', action='store_true', help='Remove the demo data created by this command and exit.')

    def handle(self, *args, **options):
        with transaction.atomic():
            if options['reset']:
                self.reset()
                self.stdout.write(self.style.SUCCESS('Demo data removed.'))
                return
            self.password = options['password'] or os.environ.get(PASSWORD_ENV_VARIABLE) or secrets.token_urlsafe(9)
            self.genres = self.create_genres()
            self.authors = self.create_authors()
            self.books = self.create_books()
            self.users = self.create_users()
            self.create_reviews()
            self.create_reading_lists()
            self.create_clubs()
        self.report()

    def usernames(self):
        return [item['username'] for item in catalog.STAFF + catalog.USERS]

    def reset(self):
        Club.objects.filter(name__in=[club['name'] for club in catalog.CLUBS]).delete()
        Book.objects.filter(isbn__in=[book['isbn'] for book in catalog.BOOKS]).delete()
        User.objects.filter(username__in=self.usernames()).delete()
        Author.objects.filter(name__in=catalog.AUTHORS, books__isnull=True).delete()
        Genre.objects.filter(name__in=catalog.GENRES, books__isnull=True).delete()

    def create_genres(self):
        return {
            name: Genre.objects.get_or_create(name=name, defaults={'description': description})[0]
            for name, description in catalog.GENRES.items()
        }

    def create_authors(self):
        authors = {}
        for name, (born, biography) in catalog.AUTHORS.items():
            authors[name] = Author.objects.get_or_create(
                name=name,
                birth_date=date.fromisoformat(born),
                defaults={'biography': biography},
            )[0]
        return authors

    def create_books(self):
        books = {}
        for item in catalog.BOOKS:
            book, created = Book.objects.get_or_create(
                isbn=item['isbn'],
                defaults={
                    'title': item['title'],
                    'description': item['description'],
                    'publication_year': item['year'],
                    'pages': item['pages'],
                },
            )
            if created:
                book.authors.set(self.authors[name] for name in item['authors'])
                book.genres.set(self.genres[name] for name in item['genres'])
            self.attach_cover(book, item['slug'])
            books[item['slug']] = book
        return books

    def attach_cover(self, book, slug):
        path = COVERS_DIR / f'{slug}.jpg'
        if book.cover or not path.exists():
            return
        book.cover.save(f'{slug}.jpg', ContentFile(path.read_bytes()), save=True)

    def create_users(self):
        users = {}
        for item in catalog.STAFF:
            user, created = User.objects.get_or_create(
                username=item['username'],
                defaults={
                    'first_name': item['first_name'],
                    'last_name': item['last_name'],
                    'email': f"{item['username']}@example.com",
                },
            )
            if created:
                self.configure_staff(user, item['role'])
            users[user.username] = user
        for item in catalog.USERS:
            user, created = User.objects.get_or_create(
                username=item['username'],
                defaults={
                    'first_name': item['first_name'],
                    'last_name': item['last_name'],
                    'email': f"{item['username']}@example.com",
                },
            )
            if created:
                user.set_password(self.password)
                user.save()
                profile = user.profile
                profile.bio = item['bio']
                profile.city = item['city']
                profile.favorite_genre = item['favorite_genre']
                profile.save()
            users[user.username] = user
        return users

    def configure_staff(self, user, role):
        user.set_password(self.password)
        if role == 'admin':
            user.is_staff = True
            user.is_superuser = True
        elif role == 'moderator':
            user.is_staff = True
            user.groups.add(Group.objects.get(name=MODERATORS))
        elif role == 'librarian':
            user.is_staff = True
            user.groups.add(Group.objects.get(name=LIBRARIANS))
        user.save()

    def create_reviews(self):
        for username, slug, rating, title, text in catalog.REVIEWS:
            Review.objects.get_or_create(
                book=self.books[slug],
                author=self.users[username],
                defaults={'rating': rating, 'title': title, 'text': text},
            )

    def create_reading_lists(self):
        today = timezone.localdate()
        for username, entries in catalog.READING_LISTS.items():
            for slug, status, days_ago, note in entries:
                finished = today + timedelta(days=days_ago) if status == 'read' and days_ago is not None else None
                ReadingListEntry.objects.get_or_create(
                    user=self.users[username],
                    book=self.books[slug],
                    defaults={'status': status, 'finished_on': finished, 'note': note},
                )

    def create_clubs(self):
        for item in catalog.CLUBS:
            club, created = Club.objects.get_or_create(
                name=item['name'],
                defaults={
                    'description': item['description'],
                    'owner': self.users[item['owner']],
                    'is_private': item['private'],
                },
            )
            Membership.objects.get_or_create(
                club=club, user=club.owner,
                defaults={'role': Membership.Role.OWNER, 'status': Membership.Status.ACTIVE},
            )
            for username in item['members']:
                Membership.objects.get_or_create(club=club, user=self.users[username])
            for username in item['pending']:
                Membership.objects.get_or_create(
                    club=club, user=self.users[username], defaults={'status': Membership.Status.PENDING},
                )
            club.books.add(*[self.books[slug] for slug in item['books']])
            self.create_meetings(club, item['meetings'])
            self.create_polls(club, item['polls'])

    def create_meetings(self, club, meetings):
        now = timezone.localtime()
        for item in meetings:
            starts_at = (now + timedelta(days=item['days'])).replace(hour=item['hour'], minute=0, second=0, microsecond=0)
            Meeting.objects.get_or_create(
                club=club,
                title=item['title'],
                defaults={
                    'book': self.books[item['book']] if item['book'] else None,
                    'starts_at': starts_at,
                    'location': item['location'],
                    'online_link': item.get('online_link', ''),
                    'description': item['description'],
                    'created_by': club.owner,
                },
            )

    def create_polls(self, club, polls):
        now = timezone.now()
        for item in polls:
            poll, created = BookPoll.objects.get_or_create(
                club=club,
                question=item['question'],
                defaults={
                    'closes_at': now + timedelta(days=item['days_open']),
                    'is_closed': item.get('closed', False),
                    'created_by': club.owner,
                },
            )
            options = [
                PollOption.objects.get_or_create(poll=poll, book=self.books[slug])[0]
                for slug in item['options']
            ]
            for username, index in item['votes'].items():
                Vote.objects.get_or_create(poll=poll, user=self.users[username], defaults={'option': options[index]})

    def report(self):
        self.stdout.write(self.style.SUCCESS('Demo data is ready.'))
        self.stdout.write(
            f'Books: {Book.objects.count()}, authors: {Author.objects.count()}, '
            f'reviews: {Review.objects.count()}, clubs: {Club.objects.count()}.'
        )
        self.stdout.write('Demo accounts (username / password):')
        for username in self.usernames():
            self.stdout.write(f'  {username} / {self.password}')
