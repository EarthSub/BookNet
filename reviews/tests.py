from decimal import Decimal

from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.template import Context, Template
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.groups import MEMBERS, MODERATORS
from accounts.models import AppUser
from catalog.models import Author, Book, Genre
from reviews.forms import ReviewFilterForm, ReviewForm
from reviews.models import Review
from reviews.templatetags.review_tags import percent_of_reviews

PASSWORD = 'Str0ng-Passw0rd!'
TEXT = 'A wonderful story that I enjoyed a lot.'


def make_user(username='reader', group=MEMBERS):
    user = AppUser.objects.create_user(username=username, email=f'{username}@example.com', password=PASSWORD)
    if group:
        user.groups.add(Group.objects.get(name=group))
    return user


def make_book(title='The Hobbit'):
    book = Book.objects.create(title=title)
    book.authors.set([Author.objects.get_or_create(name='J. R. R. Tolkien')[0]])
    book.genres.set([Genre.objects.get_or_create(name='Fantasy')[0]])
    return book


def make_review(book, author, rating=5, text=TEXT, title=''):
    return Review.objects.create(book=book, author=author, rating=rating, text=text, title=title)


class ReviewModelTests(TestCase):
    def setUp(self):
        self.book = make_book()
        self.reader = make_user()

    def test_str_and_absolute_url(self):
        review = make_review(self.book, self.reader)
        self.assertEqual(str(review), 'reader on The Hobbit')
        self.assertIn(reverse('reviews:book-reviews', kwargs={'book_pk': self.book.pk}), review.get_absolute_url())
        self.assertTrue(review.get_absolute_url().endswith(f'#review-{review.pk}'))

    def test_one_review_per_user_and_book(self):
        make_review(self.book, self.reader)
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_review(self.book, self.reader, rating=3)

    def test_rating_must_be_between_one_and_five(self):
        for value in (0, 6):
            with self.assertRaises(IntegrityError), transaction.atomic():
                make_review(self.book, make_user(f'user{value}'), rating=value)

    def test_validators_reject_bad_values(self):
        review = Review(book=self.book, author=self.reader, rating=7, text='short')
        with self.assertRaises(ValidationError) as caught:
            review.full_clean()
        self.assertEqual(set(caught.exception.message_dict), {'rating', 'text'})

    def test_was_edited_flag(self):
        review = make_review(self.book, self.reader)
        self.assertFalse(review.was_edited)
        Review.objects.filter(pk=review.pk).update(updated_at=review.created_at + timezone.timedelta(hours=2))
        review.refresh_from_db()
        self.assertTrue(review.was_edited)

    def test_rating_breakdown_counts_every_star_level(self):
        for index, rating in enumerate([5, 5, 3, 1]):
            make_review(self.book, make_user(f'fan{index}'), rating=rating)
        self.assertEqual(
            Review.objects.for_book(self.book).rating_breakdown(),
            {5: 2, 4: 0, 3: 1, 2: 0, 1: 1},
        )

    def test_default_ordering_is_newest_first(self):
        first = make_review(self.book, self.reader)
        second = make_review(self.book, make_user('other'))
        self.assertEqual(list(Review.objects.all()), [second, first])


class BookRatingSignalTests(TestCase):
    def setUp(self):
        self.book = make_book()
        self.first = make_user('first')
        self.second = make_user('second')

    def reload(self):
        self.book.refresh_from_db()
        return self.book

    def test_new_book_has_no_ratings(self):
        self.assertEqual(self.reload().ratings_count, 0)
        self.assertEqual(self.book.average_rating, Decimal('0'))

    def test_average_and_count_follow_new_reviews(self):
        make_review(self.book, self.first, rating=5)
        make_review(self.book, self.second, rating=2)
        self.reload()
        self.assertEqual(self.book.ratings_count, 2)
        self.assertEqual(self.book.average_rating, Decimal('3.50'))

    def test_average_is_rounded_to_two_places(self):
        for index, rating in enumerate([5, 5, 4]):
            make_review(self.book, make_user(f'u{index}'), rating=rating)
        self.assertEqual(self.reload().average_rating, Decimal('4.67'))

    def test_editing_a_review_updates_the_average(self):
        review = make_review(self.book, self.first, rating=5)
        review.rating = 1
        review.save()
        self.assertEqual(self.reload().average_rating, Decimal('1.00'))

    def test_deleting_a_review_updates_the_average(self):
        keep = make_review(self.book, self.first, rating=4)
        gone = make_review(self.book, self.second, rating=2)
        gone.delete()
        self.reload()
        self.assertEqual(self.book.ratings_count, 1)
        self.assertEqual(self.book.average_rating, Decimal('4.00'))
        keep.delete()
        self.assertEqual(self.reload().ratings_count, 0)
        self.assertEqual(self.book.average_rating, Decimal('0'))

    def test_deleting_a_user_removes_their_ratings(self):
        make_review(self.book, self.first, rating=5)
        make_review(self.book, self.second, rating=1)
        self.first.delete()
        self.assertEqual(self.reload().average_rating, Decimal('1.00'))

    def test_deleting_a_book_with_reviews_does_not_fail(self):
        make_review(self.book, self.first)
        self.book.delete()
        self.assertEqual(Review.objects.count(), 0)

    def test_rated_at_least_filter_uses_the_stored_rating(self):
        make_review(self.book, self.first, rating=5)
        other = make_book('Other')
        make_review(other, self.first, rating=2)
        self.assertEqual(list(Book.objects.rated_at_least(4)), [self.book])


class ReviewFormTests(TestCase):
    def setUp(self):
        self.book = make_book()
        self.reader = make_user()

    def form(self, **overrides):
        data = {'rating': '4', 'title': '  Great   read ', 'text': TEXT}
        data.update(overrides)
        return ReviewForm(data, book=self.book, author=self.reader)

    def test_valid_form_saves_book_and_author(self):
        form = self.form()
        self.assertTrue(form.is_valid(), form.errors)
        review = form.save()
        self.assertEqual((review.book, review.author, review.rating), (self.book, self.reader, 4))
        self.assertEqual(review.title, 'Great read')

    def test_rating_is_required(self):
        form = self.form(rating='')
        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors['rating'], ['Please choose a rating from 1 to 5.'])

    def test_rating_outside_choices_is_rejected(self):
        self.assertFalse(self.form(rating='9').is_valid())

    def test_short_text_is_rejected_with_a_friendly_message(self):
        form = self.form(text='  too short ')
        self.assertFalse(form.is_valid())
        self.assertIn('too short', form.errors['text'][0])

    def test_duplicate_review_is_rejected(self):
        make_review(self.book, self.reader)
        form = self.form()
        self.assertFalse(form.is_valid())
        self.assertEqual(form.non_field_errors(), ['You have already reviewed this book.'])

    def test_editing_own_review_is_not_a_duplicate(self):
        review = make_review(self.book, self.reader)
        form = ReviewForm({'rating': '2', 'title': '', 'text': TEXT}, instance=review)
        self.assertTrue(form.is_valid(), form.errors)

    def test_fields_use_bootstrap_classes_and_errors_are_flagged(self):
        form = self.form(text='x')
        form.is_valid()
        self.assertIn('is-invalid', form.fields['text'].widget.attrs['class'])
        self.assertIn('form-select', form.fields['rating'].widget.attrs['class'])


class ReviewFilterFormTests(TestCase):
    def setUp(self):
        self.book = make_book()
        self.other_book = make_book('Dune')
        self.reader = make_user()
        self.low = make_review(self.other_book, self.reader, rating=2, text='Too long and slow for me.')
        self.high = make_review(self.book, make_user('other'), rating=5, text='Pure magic from the first page.')

    def apply(self, **params):
        return list(ReviewFilterForm(params).filter_queryset(Review.objects.all()))

    def test_filters_by_rating(self):
        self.assertEqual(self.apply(rating='5'), [self.high])

    def test_searches_book_title_and_text(self):
        self.assertEqual(self.apply(q='dune'), [self.low])
        self.assertEqual(self.apply(q='magic'), [self.high])

    def test_sorts_by_rating(self):
        self.assertEqual(self.apply(sort='rating'), [self.low, self.high])
        self.assertEqual(self.apply(sort='-rating'), [self.high, self.low])

    def test_invalid_input_leaves_queryset_untouched(self):
        self.assertEqual(len(self.apply(rating='abc')), 2)

    def test_has_active_filters(self):
        self.assertFalse(ReviewFilterForm({'sort': 'rating'}).has_active_filters())
        self.assertTrue(ReviewFilterForm({'q': 'x'}).has_active_filters())


class ReviewListViewTests(TestCase):
    def setUp(self):
        self.book = make_book()
        self.reader = make_user()
        self.review = make_review(self.book, self.reader, rating=4, title='Cosy', text='Loved every single chapter.')

    def test_global_list_is_public(self):
        response = self.client.get(reverse('reviews:review-list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Loved every single chapter.')
        self.assertContains(response, 'Log in')

    def test_book_list_is_public_and_shows_breakdown(self):
        response = self.client.get(reverse('reviews:book-reviews', kwargs={'book_pk': self.book.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Rating breakdown')
        self.assertEqual(response.context['book'], self.book)

    def test_book_list_only_shows_that_book(self):
        other = make_book('Dune')
        make_review(other, self.reader, text='Spice and sand everywhere.')
        response = self.client.get(reverse('reviews:book-reviews', kwargs={'book_pk': self.book.pk}))
        self.assertNotContains(response, 'Spice and sand')

    def test_unknown_book_is_404(self):
        self.assertEqual(self.client.get(reverse('reviews:book-reviews', kwargs={'book_pk': 9999})).status_code, 404)

    def test_rating_filter_in_the_view(self):
        make_review(make_book('Dune'), make_user('critic'), rating=1, text='Could not finish it at all.')
        response = self.client.get(reverse('reviews:review-list'), {'rating': '1'})
        self.assertEqual([review.rating for review in response.context['reviews']], [1])
        self.assertTrue(response.context['filters_active'])

    def test_pagination(self):
        for index in range(12):
            make_review(self.book, make_user(f'fan{index}'))
        response = self.client.get(reverse('reviews:review-list'))
        self.assertEqual(len(response.context['reviews']), 10)
        self.assertTrue(response.context['is_paginated'])

    def test_list_uses_a_constant_number_of_queries(self):
        for index in range(6):
            make_review(self.book, make_user(f'fan{index}'))
        with self.assertNumQueries(2):
            self.client.get(reverse('reviews:review-list'))

    def test_my_reviews_requires_login(self):
        response = self.client.get(reverse('reviews:my-reviews'))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('reviews:my-reviews')}")

    def test_my_reviews_shows_only_own(self):
        other = make_user('other')
        make_review(make_book('Dune'), other, text='Somebody else wrote this one.')
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.get(reverse('reviews:my-reviews'))
        self.assertEqual(list(response.context['reviews']), [self.review])


class ReviewCreateViewTests(TestCase):
    def setUp(self):
        self.book = make_book()
        self.reader = make_user()
        self.url = reverse('reviews:review-create', kwargs={'book_pk': self.book.pk})
        self.data = {'rating': '5', 'title': 'Brilliant', 'text': TEXT}

    def test_anonymous_user_is_sent_to_login(self):
        self.assertRedirects(self.client.get(self.url), f"{reverse('accounts:login')}?next={self.url}")
        self.assertEqual(self.client.post(self.url, self.data).status_code, 302)
        self.assertEqual(Review.objects.count(), 0)

    def test_user_without_permission_gets_403(self):
        make_user('nogroup', group=None).groups.clear()
        self.client.login(username='nogroup', password=PASSWORD)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_form_page_renders(self):
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Write a review')
        self.assertContains(response, 'The Hobbit')

    def test_member_can_publish_a_review(self):
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.post(self.url, self.data, follow=True)
        self.assertRedirects(response, self.book.get_absolute_url())
        review = Review.objects.get()
        self.assertEqual((review.author, review.book, review.rating), (self.reader, self.book, 5))
        self.assertContains(response, 'Your review was published')
        self.book.refresh_from_db()
        self.assertEqual(self.book.ratings_count, 1)

    def test_invalid_post_shows_errors_and_saves_nothing(self):
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.post(self.url, {'rating': '', 'title': '', 'text': 'no'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please choose a rating')
        self.assertEqual(Review.objects.count(), 0)

    def test_second_review_redirects_to_edit_page(self):
        existing = make_review(self.book, self.reader)
        self.client.login(username='reader', password=PASSWORD)
        edit_url = reverse('reviews:review-update', kwargs={'pk': existing.pk})
        self.assertRedirects(self.client.get(self.url), edit_url)
        self.assertRedirects(self.client.post(self.url, self.data), edit_url)
        self.assertEqual(Review.objects.count(), 1)

    def test_unknown_book_is_404(self):
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.get(reverse('reviews:review-create', kwargs={'book_pk': 9999}))
        self.assertEqual(response.status_code, 404)


class ReviewUpdateDeleteViewTests(TestCase):
    def setUp(self):
        self.book = make_book()
        self.reader = make_user()
        self.other = make_user('other')
        self.moderator = make_user('moderator', MODERATORS)
        self.review = make_review(self.book, self.reader, rating=3)
        self.update_url = reverse('reviews:review-update', kwargs={'pk': self.review.pk})
        self.delete_url = reverse('reviews:review-delete', kwargs={'pk': self.review.pk})

    def login(self, username):
        self.client.login(username=username, password=PASSWORD)

    def test_owner_can_edit(self):
        self.login('reader')
        response = self.client.post(self.update_url, {'rating': '5', 'title': 'Changed', 'text': TEXT}, follow=True)
        self.assertRedirects(response, self.book.get_absolute_url())
        self.review.refresh_from_db()
        self.assertEqual((self.review.rating, self.review.title), (5, 'Changed'))
        self.book.refresh_from_db()
        self.assertEqual(self.book.average_rating, Decimal('5.00'))

    def test_edit_page_prefills_the_form(self):
        self.login('reader')
        response = self.client.get(self.update_url)
        self.assertContains(response, 'Edit your review')
        self.assertEqual(response.context['form'].initial['rating'], 3)

    def test_other_member_cannot_edit_or_delete(self):
        self.login('other')
        self.assertEqual(self.client.get(self.update_url).status_code, 403)
        self.assertEqual(self.client.post(self.delete_url).status_code, 403)
        self.assertTrue(Review.objects.filter(pk=self.review.pk).exists())

    def test_anonymous_user_is_redirected(self):
        self.assertEqual(self.client.get(self.update_url).status_code, 302)
        self.assertEqual(self.client.get(self.delete_url).status_code, 302)

    def test_moderator_can_edit_and_delete_any_review(self):
        self.login('moderator')
        self.assertEqual(self.client.get(self.update_url).status_code, 200)
        self.client.post(self.delete_url)
        self.assertFalse(Review.objects.filter(pk=self.review.pk).exists())

    def test_owner_delete_flow_recalculates_rating(self):
        make_review(self.book, self.other, rating=5)
        self.login('reader')
        self.assertContains(self.client.get(self.delete_url), 'Delete this review?')
        response = self.client.post(self.delete_url, follow=True)
        self.assertRedirects(response, self.book.get_absolute_url())
        self.assertContains(response, 'The review was deleted.')
        self.book.refresh_from_db()
        self.assertEqual((self.book.ratings_count, self.book.average_rating), (1, Decimal('5.00')))

    def test_missing_review_is_404(self):
        self.login('reader')
        self.assertEqual(self.client.get(reverse('reviews:review-update', kwargs={'pk': 9999})).status_code, 404)


class ReviewIntegrationTests(TestCase):
    def setUp(self):
        self.book = make_book()
        self.reader = make_user()

    def test_book_page_prompts_anonymous_users_to_log_in(self):
        response = self.client.get(self.book.get_absolute_url())
        self.assertContains(response, 'Log in to write a review')
        self.assertContains(response, 'Nobody has reviewed this book yet')

    def test_book_page_shows_reviews_publicly(self):
        make_review(self.book, self.reader, rating=4, text='Cosy and quietly thrilling.')
        response = self.client.get(self.book.get_absolute_url())
        self.assertContains(response, 'Cosy and quietly thrilling.')
        self.assertContains(response, '4.0')

    def test_book_page_offers_write_or_edit_to_members(self):
        self.client.login(username='reader', password=PASSWORD)
        self.assertContains(self.client.get(self.book.get_absolute_url()), 'Write a review')
        make_review(self.book, self.reader)
        self.assertContains(self.client.get(self.book.get_absolute_url()), 'Edit your review')

    def test_book_page_links_to_all_reviews_when_there_are_more_than_three(self):
        for index in range(4):
            make_review(self.book, make_user(f'fan{index}'))
        response = self.client.get(self.book.get_absolute_url())
        self.assertContains(response, 'See all 4 reviews')

    def test_profile_page_lists_recent_reviews(self):
        make_review(self.book, self.reader, text='Profile visible review text here.')
        self.client.login(username='reader', password=PASSWORD)
        response = self.client.get(self.reader.get_absolute_url())
        self.assertContains(response, 'Reviews (1)')
        self.assertContains(response, 'Profile visible review text here.')

    def test_navbar_links_to_reviews(self):
        self.assertContains(self.client.get(reverse('core:home')), reverse('reviews:review-list'))

    def test_percent_filter(self):
        self.assertEqual(percent_of_reviews(1, 4), 25)
        self.assertEqual(percent_of_reviews(0, 0), 0)
        self.assertEqual(percent_of_reviews('x', 3), 0)

    def test_book_reviews_tag_renders_standalone(self):
        make_review(self.book, self.reader, text='Rendered through the inclusion tag.')
        self.book.refresh_from_db()
        template = Template('{% load review_tags %}{% book_reviews book %}')
        html = template.render(Context({'book': self.book, 'user': self.reader, 'perms': None}))
        self.assertIn('Rendered through the inclusion tag.', html)
