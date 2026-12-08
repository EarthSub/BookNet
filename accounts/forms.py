from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
    UserCreationForm,
)

from accounts.models import AppUser, Profile
from core.forms import BootstrapFormMixin


class RegisterForm(BootstrapFormMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = AppUser
        fields = ('username', 'email')
        labels = {'username': 'Username', 'email': 'Email address'}
        help_texts = {
            'username': 'Letters, digits and @/./+/-/_ only. Maximum 150 characters.',
            'email': 'We will never share your email address.',
        }
        error_messages = {
            'username': {
                'unique': 'This username is already taken. Please choose another one.',
                'required': 'Please choose a username.',
            },
            'email': {
                'required': 'Please enter your email address.',
                'invalid': 'Enter a valid email address, for example name@example.com.',
            },
        }
        widgets = {
            'username': forms.TextInput(attrs={'placeholder': 'e.g. bookworm42', 'autocomplete': 'username'}),
            'email': forms.EmailInput(attrs={'placeholder': 'name@example.com'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].label = 'Password'
        self.fields['password1'].widget.attrs['placeholder'] = 'Create a password'
        self.fields['password2'].label = 'Confirm password'
        self.fields['password2'].help_text = 'Enter the same password again.'
        self.fields['password2'].widget.attrs['placeholder'] = 'Repeat the password'
        self.error_messages['password_mismatch'] = 'The two passwords do not match.'

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if AppUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email address already exists.')
        return email


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    error_messages = {
        'invalid_login': 'Wrong username or password. Please check your details and try again.',
        'inactive': 'This account is disabled.',
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].label = 'Username'
        self.fields['username'].widget.attrs['placeholder'] = 'Your username'
        self.fields['password'].widget.attrs['placeholder'] = 'Your password'


class ProfileForm(BootstrapFormMixin, forms.ModelForm):

    first_name = forms.CharField(
        max_length=150,
        required=False,
        label='First name',
        widget=forms.TextInput(attrs={'placeholder': 'Your first name'}),
    )
    last_name = forms.CharField(
        max_length=150,
        required=False,
        label='Last name',
        widget=forms.TextInput(attrs={'placeholder': 'Your last name'}),
    )
    username = forms.CharField(
        label='Username',
        disabled=True,
        help_text='Your username cannot be changed.',
    )
    email = forms.EmailField(
        label='Email address',
        disabled=True,
        help_text='Your email address cannot be changed here.',
    )

    field_order = [
        'username', 'email', 'first_name', 'last_name',
        'avatar', 'bio', 'city', 'favorite_genre', 'birth_date',
    ]

    class Meta:
        model = Profile
        fields = ('avatar', 'bio', 'city', 'favorite_genre', 'birth_date')
        labels = {
            'avatar': 'Profile picture',
            'bio': 'About me',
            'city': 'City',
            'favorite_genre': 'Favourite genre',
            'birth_date': 'Date of birth',
        }
        help_texts = {
            'birth_date': 'Optional. Used to show your age on your profile.',
        }
        error_messages = {
            'birth_date': {'invalid': 'Enter a valid date, for example 1995-04-23.'},
            'bio': {'max_length': 'Your bio is too long. Please keep it under 500 characters.'},
        }
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 4, 'placeholder': 'What do you like to read?'}),
            'city': forms.TextInput(attrs={'placeholder': 'e.g. Sofia'}),
            'favorite_genre': forms.TextInput(attrs={'placeholder': 'e.g. Science fiction'}),
            'birth_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.instance.user
        self.initial.update(
            username=user.username,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
        )

    def save(self, commit=True):
        profile = super().save(commit=False)
        user = profile.user
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        if commit:
            user.save(update_fields=['first_name', 'last_name'])
            profile.save()
        return profile


class StyledPasswordChangeForm(BootstrapFormMixin, PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['old_password'].widget.attrs['placeholder'] = 'Current password'
        self.fields['new_password1'].widget.attrs['placeholder'] = 'New password'
        self.fields['new_password2'].widget.attrs['placeholder'] = 'Repeat the new password'


class StyledPasswordResetForm(BootstrapFormMixin, PasswordResetForm):
    email = forms.EmailField(
        label='Email address',
        max_length=254,
        widget=forms.EmailInput(attrs={'placeholder': 'name@example.com', 'autocomplete': 'email'}),
        help_text='Enter the email address you registered with. If it matches an account, we will send a reset link.',
        error_messages={
            'required': 'Please enter your email address.',
            'invalid': 'Enter a valid email address, for example name@example.com.',
        },
    )


class StyledSetPasswordForm(BootstrapFormMixin, SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['new_password1'].widget.attrs['placeholder'] = 'New password'
        self.fields['new_password2'].widget.attrs['placeholder'] = 'Repeat the new password'


class DeleteAccountForm(BootstrapFormMixin, forms.Form):

    username = forms.CharField(label='Account', disabled=True)
    password = forms.CharField(
        label='Current password',
        widget=forms.PasswordInput(attrs={'placeholder': 'Enter your password'}),
        error_messages={'required': 'Enter your password to confirm.'},
    )
    confirm = forms.BooleanField(
        label='I understand that this action cannot be undone.',
        error_messages={'required': 'You must tick the box to confirm the deletion.'},
    )

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.initial['username'] = user.username

    def clean_password(self):
        password = self.cleaned_data['password']
        if not self.user.check_password(password):
            raise forms.ValidationError('The password is incorrect.')
        return password
