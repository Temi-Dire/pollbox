import re
from datetime import timedelta

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Choice, EmailVerification, Poll, Vote

PASSWORD = 'Str0ng-pass-123'


def code_from_last_email():
    return re.search(r'\b(\d{6})\b', mail.outbox[-1].body).group(1)


class RegistrationFlowTests(TestCase):
    def register(self, username='ada', email='ada@example.com'):
        return self.client.post(reverse('register'), {
            'first_name': 'Ada', 'last_name': 'Obi', 'username': username,
            'email': email, 'password1': PASSWORD, 'password2': PASSWORD,
        })

    def test_register_sends_code_and_goes_to_verify(self):
        response = self.register()
        self.assertRedirects(response, reverse('verify_email'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('ada@example.com', mail.outbox[0].to)
        self.assertFalse(User.objects.get(username='ada').verification.is_verified)

    def test_correct_code_verifies_and_logs_in(self):
        self.register()
        response = self.client.post(reverse('verify_email'), {'code': code_from_last_email()})
        self.assertRedirects(response, reverse('dashboard'))
        self.assertTrue(User.objects.get(username='ada').verification.is_verified)
        self.assertContains(self.client.get(reverse('dashboard')), 'Hello, Ada')

    def test_wrong_code_is_rejected(self):
        self.register()
        code = code_from_last_email()
        wrong = '000000' if code != '000000' else '111111'
        response = self.client.post(reverse('verify_email'), {'code': wrong})
        self.assertContains(response, 'not correct')
        self.assertFalse(User.objects.get(username='ada').verification.is_verified)

    def test_expired_code_is_rejected(self):
        self.register()
        code = code_from_last_email()
        EmailVerification.objects.update(code_sent_at=timezone.now() - timedelta(minutes=11))
        response = self.client.post(reverse('verify_email'), {'code': code})
        self.assertContains(response, 'expired')

    def test_too_many_attempts_locks_code(self):
        self.register()
        code = code_from_last_email()
        EmailVerification.objects.update(attempts=5)
        response = self.client.post(reverse('verify_email'), {'code': code})
        self.assertContains(response, 'Too many wrong attempts')

    def test_duplicate_email_is_rejected(self):
        self.register()
        self.client.post(reverse('logout'))
        self.client.session.flush()
        response = self.register(username='ada2', email='ADA@example.com')
        self.assertContains(response, 'already exists')

    def test_resend_waits_then_sends(self):
        self.register()
        self.client.post(reverse('resend_otp'))
        self.assertEqual(len(mail.outbox), 1)  # too soon
        EmailVerification.objects.update(code_sent_at=timezone.now() - timedelta(seconds=61))
        self.client.post(reverse('resend_otp'))
        self.assertEqual(len(mail.outbox), 2)


class LoginTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('bola', 'bola@example.com', PASSWORD, first_name='Bola')

    def test_unverified_user_is_sent_to_verify(self):
        response = self.client.post(reverse('login'), {'username': 'bola', 'password': PASSWORD})
        self.assertRedirects(response, reverse('verify_email'))
        self.assertEqual(len(mail.outbox), 1)

    def test_verified_user_can_log_in_with_email(self):
        EmailVerification.objects.create(user=self.user, is_verified=True)
        response = self.client.post(reverse('login'), {'username': 'bola@example.com', 'password': PASSWORD})
        self.assertRedirects(response, reverse('dashboard'))

    def test_wrong_password_shows_error(self):
        response = self.client.post(reverse('login'), {'username': 'bola', 'password': 'nope'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'correct username')

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse('dashboard'))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('dashboard')}")

    def test_logout(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('logout'))
        self.assertRedirects(response, reverse('home'))


def verified_user(username, **extra):
    user = User.objects.create_user(username, f'{username}@example.com', PASSWORD, **extra)
    EmailVerification.objects.create(user=user, is_verified=True)
    return user


class PollTests(TestCase):
    def setUp(self):
        self.ada = verified_user('ada', first_name='Ada')
        self.bola = verified_user('bola', first_name='Bola')
        self.poll = Poll.objects.create(creator=self.ada, question='Best language?')
        self.py = Choice.objects.create(poll=self.poll, text='Python')
        self.js = Choice.objects.create(poll=self.poll, text='JavaScript')

    def test_create_poll_with_options(self):
        self.client.force_login(self.ada)
        response = self.client.post(reverse('poll_create'), {
            'question': 'Trip destination?', 'options': 'Lagos\nAbuja\n\nlagos\nIbadan',
        })
        poll = Poll.objects.get(question='Trip destination?')
        self.assertRedirects(response, reverse('poll_detail', args=[poll.pk]))
        self.assertEqual(list(poll.choices.values_list('text', flat=True)), ['Lagos', 'Abuja', 'Ibadan'])
        self.assertEqual(poll.creator, self.ada)

    def test_poll_needs_two_options(self):
        self.client.force_login(self.ada)
        response = self.client.post(reverse('poll_create'), {'question': 'Q?', 'options': 'Only one'})
        self.assertContains(response, 'at least 2')
        self.assertFalse(Poll.objects.filter(question='Q?').exists())

    def test_create_requires_verified_user(self):
        unverified = User.objects.create_user('cee', 'cee@example.com', PASSWORD)
        self.client.force_login(unverified)
        self.assertRedirects(self.client.get(reverse('poll_create')), reverse('verify_email'))

    def test_other_user_can_vote_and_sees_results(self):
        self.client.force_login(self.bola)
        self.assertContains(self.client.get(reverse('poll_detail', args=[self.poll.pk])), 'type="radio"')
        response = self.client.post(reverse('poll_vote', args=[self.poll.pk]), {'choice': self.py.pk}, follow=True)
        self.assertContains(response, 'You voted for')
        self.assertContains(response, '100%')
        self.assertEqual(self.py.vote_count(), 1)

    def test_cannot_vote_twice(self):
        self.client.force_login(self.bola)
        self.client.post(reverse('poll_vote', args=[self.poll.pk]), {'choice': self.py.pk})
        response = self.client.post(reverse('poll_vote', args=[self.poll.pk]), {'choice': self.js.pk}, follow=True)
        self.assertContains(response, 'already voted')
        self.assertEqual(Vote.objects.filter(poll=self.poll, user=self.bola).count(), 1)

    def test_cannot_vote_with_choice_from_another_poll(self):
        other = Poll.objects.create(creator=self.ada, question='Other?')
        stray = Choice.objects.create(poll=other, text='Stray')
        self.client.force_login(self.bola)
        self.client.post(reverse('poll_vote', args=[self.poll.pk]), {'choice': stray.pk})
        self.assertEqual(Vote.objects.count(), 0)

    def test_logged_out_user_cannot_vote(self):
        response = self.client.post(reverse('poll_vote', args=[self.poll.pk]), {'choice': self.py.pk})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)
        self.assertEqual(Vote.objects.count(), 0)

    def test_closed_poll_takes_no_votes(self):
        self.poll.is_open = False
        self.poll.save()
        self.client.force_login(self.bola)
        self.client.post(reverse('poll_vote', args=[self.poll.pk]), {'choice': self.py.pk})
        self.assertEqual(Vote.objects.count(), 0)

    def test_only_creator_can_close_poll(self):
        self.client.force_login(self.bola)
        self.assertEqual(self.client.post(reverse('poll_toggle', args=[self.poll.pk])).status_code, 404)
        self.client.force_login(self.ada)
        self.client.post(reverse('poll_toggle', args=[self.poll.pk]))
        self.poll.refresh_from_db()
        self.assertFalse(self.poll.is_open)

    def test_admin_sees_polls_and_votes(self):
        Vote.objects.create(poll=self.poll, choice=self.js, user=self.bola)
        admin = User.objects.create_superuser('boss', 'boss@example.com', PASSWORD)
        self.client.force_login(admin)
        listing = self.client.get(reverse('admin:core_poll_changelist'))
        self.assertContains(listing, 'Best language?')
        detail = self.client.get(reverse('admin:core_poll_change', args=[self.poll.pk]))
        self.assertContains(detail, 'JavaScript')
        self.assertContains(detail, 'bola')

    def test_dashboard_lists_my_polls(self):
        self.client.force_login(self.ada)
        self.assertContains(self.client.get(reverse('dashboard')), 'Best language?')
