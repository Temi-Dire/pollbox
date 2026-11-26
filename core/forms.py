from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User

from .models import Choice, Poll


class RegisterForm(UserCreationForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField(help_text='We will send a 6-digit code here to verify it.')

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'username', 'email']

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email


class LoginForm(AuthenticationForm):
    username = forms.CharField(label='Username or email')


class OTPForm(forms.Form):
    code = forms.CharField(
        label='Verification code',
        min_length=6,
        max_length=6,
        widget=forms.TextInput(attrs={
            'inputmode': 'numeric',
            'autocomplete': 'one-time-code',
            'placeholder': '123456',
            'class': 'otp-input',
        }),
    )

    def clean_code(self):
        code = self.cleaned_data['code'].strip()
        if not code.isdigit():
            raise forms.ValidationError('The code is 6 digits.')
        return code


class PollForm(forms.Form):
    """Question plus its options, one option per line."""

    MIN_OPTIONS = 2
    MAX_OPTIONS = 10

    question = forms.CharField(max_length=200, widget=forms.TextInput(attrs={'placeholder': 'e.g. Where should we go for the class trip?'}))
    options = forms.CharField(
        label='Options',
        help_text='One option per line, between 2 and 10.',
        widget=forms.Textarea(attrs={'rows': 5, 'placeholder': 'Lagos\nAbuja\nIbadan'}),
    )

    def clean_options(self):
        seen, options = set(), []
        for line in self.cleaned_data['options'].splitlines():
            text = line.strip()
            if text and text.lower() not in seen:
                seen.add(text.lower())
                options.append(text)
        if len(options) < self.MIN_OPTIONS:
            raise forms.ValidationError('Add at least 2 different options.')
        if len(options) > self.MAX_OPTIONS:
            raise forms.ValidationError('You can add up to 10 options.')
        if any(len(o) > 120 for o in options):
            raise forms.ValidationError('Each option must be 120 characters or fewer.')
        return options

    def save(self, user):
        poll = Poll.objects.create(creator=user, question=self.cleaned_data['question'])
        Choice.objects.bulk_create(Choice(poll=poll, text=t) for t in self.cleaned_data['options'])
        return poll


class VoteForm(forms.Form):
    choice = forms.ModelChoiceField(
        queryset=Choice.objects.none(),
        widget=forms.RadioSelect,
        empty_label=None,
        error_messages={'required': 'Pick one option to vote.'},
    )

    def __init__(self, *args, poll, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['choice'].queryset = poll.choices.all()
