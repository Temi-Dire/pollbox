from functools import wraps

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .emails import send_otp
from .forms import LoginForm, OTPForm, PollForm, RegisterForm, VoteForm
from .models import EmailVerification, Poll, Vote

PENDING_KEY = 'pending_user_id'  # session key for "who is verifying right now"
BACKEND = 'core.backends.EmailOrUsernameBackend'


# --- helpers ----------------------------------------------------------------

def needs_verification(user):
    """Superusers made with createsuperuser skip email verification."""
    if user.is_superuser:
        return False
    verification = EmailVerification.objects.filter(user=user).first()
    return not (verification and verification.is_verified)


def get_pending_user(request):
    user_id = request.session.get(PENDING_KEY)
    if user_id:
        return User.objects.filter(pk=user_id).first()
    if request.user.is_authenticated:
        return request.user
    return None


def mask_email(email):
    name, _, domain = email.partition('@')
    return f'{name[:1]}{"•" * max(len(name) - 1, 2)}@{domain}'


def verified_required(view):
    """Like @login_required, but also sends unverified users to the code page."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if needs_verification(request.user):
            request.session[PENDING_KEY] = request.user.pk
            return redirect('verify_email')
        return view(request, *args, **kwargs)
    return wrapper


# --- pages ------------------------------------------------------------------

def home(request):
    latest_polls = Poll.objects.filter(is_open=True).select_related('creator').annotate(num_votes=Count('votes'))[:6]
    return render(request, 'core/home.html', {'latest_polls': latest_polls})


def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            send_otp(user)
            request.session[PENDING_KEY] = user.pk
            messages.success(request, f'Account created. We sent a 6-digit code to {mask_email(user.email)}.')
            return redirect('verify_email')
    else:
        form = RegisterForm()

    return render(request, 'core/register.html', {'form': form})


class LoginView(auth_views.LoginView):
    template_name = 'core/login.html'
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        user = form.get_user()
        if needs_verification(user):
            # Correct password, but email not confirmed yet: send them to verify first.
            verification, _ = EmailVerification.objects.get_or_create(user=user)
            if verification.seconds_until_resend() == 0:
                send_otp(user)
            self.request.session[PENDING_KEY] = user.pk
            messages.info(self.request, 'Please verify your email to finish signing in.')
            return redirect('verify_email')
        return super().form_valid(form)


def verify_email(request):
    user = get_pending_user(request)
    if user is None:
        messages.info(request, 'Log in to verify your email.')
        return redirect('login')
    if not needs_verification(user):
        return redirect('dashboard')

    verification, _ = EmailVerification.objects.get_or_create(user=user)
    form = OTPForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        ok, error = verification.check_code(form.cleaned_data['code'])
        if ok:
            request.session.pop(PENDING_KEY, None)
            login(request, user, backend=BACKEND)
            messages.success(request, 'Email verified. Welcome!')
            return redirect('dashboard')
        form.add_error('code', error)

    return render(request, 'core/verify_email.html', {
        'form': form,
        'email': mask_email(user.email),
        'resend_wait': verification.seconds_until_resend(),
    })


@require_POST
def resend_otp(request):
    user = get_pending_user(request)
    if user is None:
        return redirect('login')

    verification, _ = EmailVerification.objects.get_or_create(user=user)
    wait = verification.seconds_until_resend()
    if wait:
        messages.warning(request, f'Please wait {wait} seconds before requesting another code.')
    else:
        send_otp(user)
        messages.success(request, f'A new code has been sent to {mask_email(user.email)}.')
    return redirect('verify_email')


@verified_required
def dashboard(request):
    polls = request.user.polls.annotate(num_votes=Count('votes', distinct=True))
    my_votes = request.user.votes.select_related('poll', 'choice')
    return render(request, 'core/dashboard.html', {
        'polls': polls,
        'my_votes': my_votes,
        'votes_received': sum(p.num_votes for p in polls),
    })


# --- polls ------------------------------------------------------------------

def poll_list(request):
    polls = Poll.objects.select_related('creator').annotate(
        num_votes=Count('votes', distinct=True),
        num_choices=Count('choices', distinct=True),
    )
    voted_ids = set()
    if request.user.is_authenticated:
        voted_ids = set(request.user.votes.values_list('poll_id', flat=True))
    return render(request, 'core/poll_list.html', {'polls': polls, 'voted_ids': voted_ids})


@verified_required
def poll_create(request):
    form = PollForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        poll = form.save(request.user)
        messages.success(request, 'Poll created. Share it so people can vote.')
        return redirect('poll_detail', pk=poll.pk)
    return render(request, 'core/poll_form.html', {'form': form})


def results_for(poll):
    """Each choice with its vote count and percentage, highest first."""
    choices = list(poll.choices.annotate(num_votes=Count('votes')))
    total = sum(c.num_votes for c in choices)
    top = max((c.num_votes for c in choices), default=0)
    for c in choices:
        c.percent = round(c.num_votes * 100 / total) if total else 0
        c.is_leading = total > 0 and c.num_votes == top
    return choices, total


def poll_detail(request, pk):
    poll = get_object_or_404(Poll.objects.select_related('creator'), pk=pk)
    user_vote = None
    if request.user.is_authenticated:
        user_vote = Vote.objects.filter(poll=poll, user=request.user).select_related('choice').first()

    can_vote = (
        poll.is_open and user_vote is None
        and request.user.is_authenticated and not needs_verification(request.user)
    )
    form = VoteForm(poll=poll) if can_vote else None
    choices, total = results_for(poll)

    return render(request, 'core/poll_detail.html', {
        'poll': poll,
        'form': form,
        'user_vote': user_vote,
        'choices': choices,
        'total': total,
        'is_creator': request.user == poll.creator,
    })


@require_POST
@verified_required
def poll_vote(request, pk):
    poll = get_object_or_404(Poll, pk=pk)
    if not poll.is_open:
        messages.warning(request, 'This poll is closed.')
        return redirect('poll_detail', pk=pk)

    form = VoteForm(request.POST, poll=poll)
    if not form.is_valid():
        messages.error(request, 'Pick one option to vote.')
        return redirect('poll_detail', pk=pk)

    if poll.has_voted(request.user):
        messages.warning(request, 'You have already voted in this poll.')
        return redirect('poll_detail', pk=pk)

    try:
        with transaction.atomic():  # the database also blocks a second vote, e.g. a double-click
            Vote.objects.create(
                poll=poll, choice=form.cleaned_data['choice'], user=request.user)
        messages.success(request, 'Thanks, your vote has been counted.')
    except IntegrityError:
        messages.warning(request, 'You have already voted in this poll.')
    return redirect('poll_detail', pk=pk)


@require_POST
@verified_required
def poll_toggle(request, pk):
    """The person who made the poll can close it or open it again."""
    poll = get_object_or_404(Poll, pk=pk, creator=request.user)
    poll.is_open = not poll.is_open
    poll.save(update_fields=['is_open'])
    messages.success(request, 'Poll reopened.' if poll.is_open else 'Poll closed. No more votes can be cast.')
    return redirect('poll_detail', pk=pk)
