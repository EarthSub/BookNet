from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.forms import DeleteAccountForm, ProfileForm, RegisterForm
from accounts.groups import LIBRARIANS, MEMBERS, MODERATORS
from accounts.models import AppUser, Profile

PASSWORD = 'Str0ng-Passw0rd!'


def make_user(username='reader', email=None, **extra):
    return AppUser.objects.create_user(
        username=username, email=email or f'{username}@example.com', password=PASSWORD, **extra
    )


class UserModelTests(TestCase):
    def test_profile_and_members_group_created_on_signup(self):
        user = make_user()
        self.assertTrue(Profile.objects.filter(user=user).exists())
        self.assertTrue(user.groups.filter(name=MEMBERS).exists())

    def test_email_is_normalised_to_lower_case(self):
        user = make_user(email='Reader@Example.COM')
        self.assertEqual(user.email, 'reader@example.com')

    def test_email_must_be_unique(self):
        make_user('first', 'same@example.com')
        duplicate = AppUser(username='second', email='same@example.com')
        with self.assertRaises(ValidationError):
            duplicate.full_clean(exclude=['password'])

    def test_display_name_falls_back_to_username(self):
        user = make_user(first_name='Ada', last_name='Lovelace')
        self.assertEqual(user.display_name, 'Ada Lovelace')
        user.first_name = user.last_name = ''
        self.assertEqual(user.display_name, 'reader')

    def test_str_of_profile(self):
        self.assertEqual(str(make_user().profile), 'Profile of reader')


class GroupTests(TestCase):
    def test_default_groups_exist_after_migrate(self):
        names = set(Group.objects.values_list('name', flat=True))
        self.assertTrue({MEMBERS, MODERATORS, LIBRARIANS} <= names)

    def test_groups_have_distinct_permissions(self):
        members = set(Group.objects.get(name=MEMBERS).permissions.values_list('codename', flat=True))
        moderators = set(Group.objects.get(name=MODERATORS).permissions.values_list('codename', flat=True))
        self.assertIn('view_profile', members)
        self.assertIn('change_profile', moderators)
        self.assertNotIn('change_profile', members)
        self.assertNotEqual(members, moderators)


class RegisterFormTests(TestCase):
    def data(self, **overrides):
        data = {'username': 'newbie', 'email': 'newbie@example.com', 'password1': PASSWORD, 'password2': PASSWORD}
        data.update(overrides)
        return data

    def test_valid_form(self):
        self.assertTrue(RegisterForm(self.data()).is_valid())

    def test_duplicate_email_rejected_case_insensitively(self):
        make_user(email='taken@example.com')
        form = RegisterForm(self.data(email='TAKEN@example.com'))
        self.assertFalse(form.is_valid())
        self.assertIn('already exists', form.errors['email'][0])

    def test_password_mismatch_has_friendly_message(self):
        form = RegisterForm(self.data(password2='different'))
        self.assertFalse(form.is_valid())
        self.assertIn('The two passwords do not match.', form.errors['password2'])


class ProfileFormTests(TestCase):
    def test_username_and_email_are_disabled(self):
        form = ProfileForm(instance=make_user().profile)
        self.assertTrue(form.fields['username'].disabled)
        self.assertTrue(form.fields['email'].disabled)

    def test_tampered_disabled_fields_are_ignored(self):
        user = make_user()
        form = ProfileForm(
            {'username': 'hacker', 'email': 'hacker@example.com', 'first_name': 'Ada', 'bio': 'Hi'},
            instance=user.profile,
        )
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        user.refresh_from_db()
        self.assertEqual(user.username, 'reader')
        self.assertEqual(user.email, 'reader@example.com')
        self.assertEqual(user.first_name, 'Ada')

    def test_birth_date_in_future_is_rejected(self):
        form = ProfileForm({'birth_date': '2999-01-01'}, instance=make_user().profile)
        self.assertFalse(form.is_valid())
        self.assertIn('birth_date', form.errors)


class DeleteAccountFormTests(TestCase):
    def test_wrong_password_is_rejected(self):
        user = make_user()
        form = DeleteAccountForm({'password': 'nope', 'confirm': 'on'}, user=user)
        self.assertFalse(form.is_valid())
        self.assertIn('password', form.errors)

    def test_valid_confirmation(self):
        user = make_user()
        self.assertTrue(DeleteAccountForm({'password': PASSWORD, 'confirm': 'on'}, user=user).is_valid())


class AuthViewTests(TestCase):
    def test_register_logs_user_in_and_redirects(self):
        response = self.client.post(reverse('accounts:register'), {
            'username': 'newbie', 'email': 'newbie@example.com',
            'password1': PASSWORD, 'password2': PASSWORD,
        })
        self.assertRedirects(response, reverse('accounts:profile-edit'))
        self.assertIn('_auth_user_id', self.client.session)

    def test_login_and_logout(self):
        make_user()
        response = self.client.post(reverse('accounts:login'), {'username': 'reader', 'password': PASSWORD})
        self.assertRedirects(response, reverse('core:home'))
        response = self.client.post(reverse('accounts:logout'))
        self.assertRedirects(response, reverse('core:home'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_wrong_login_shows_friendly_error(self):
        make_user()
        response = self.client.post(reverse('accounts:login'), {'username': 'reader', 'password': 'bad'})
        self.assertContains(response, 'Wrong username or password')

    def test_authenticated_user_is_redirected_away_from_register(self):
        self.client.force_login(make_user())
        self.assertRedirects(self.client.get(reverse('accounts:register')), reverse('core:home'))


class ProfileViewTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_profile_requires_login(self):
        url = reverse('accounts:profile-detail', kwargs={'username': 'reader'})
        response = self.client.get(url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={url}")

    def test_owner_sees_edit_buttons_but_others_do_not(self):
        other = make_user('other')
        url = reverse('accounts:profile-detail', kwargs={'username': 'reader'})
        self.client.force_login(self.user)
        self.assertContains(self.client.get(url), reverse('accounts:profile-edit'))
        self.client.force_login(other)
        self.assertNotContains(self.client.get(url), 'Delete account')

    def test_profile_update_redirects_to_profile(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('accounts:profile-edit'), {'first_name': 'Ada', 'bio': 'I love books', 'city': 'Sofia'})
        self.assertRedirects(response, self.user.get_absolute_url())
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.city, 'Sofia')

    def test_delete_account_requires_confirmation_and_deletes(self):
        self.client.force_login(self.user)
        url = reverse('accounts:delete-account')
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url, {'password': PASSWORD})  # missing confirm box
        self.assertTrue(AppUser.objects.filter(pk=self.user.pk).exists())
        response = self.client.post(url, {'password': PASSWORD, 'confirm': 'on'})
        self.assertRedirects(response, reverse('core:home'))
        self.assertFalse(AppUser.objects.filter(pk=self.user.pk).exists())
