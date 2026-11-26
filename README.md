# Pollbox: Django polls with registration, login and email OTP

Registered users create polls, other registered users vote on them, and everything shows up in the admin dashboard.

1. **Registration and login.** Sign up with your name, username, email and password, then log in with either your username or your email.
2. **Email verification with an OTP code.** After you sign up, a 6-digit code is emailed to you. You can't create polls or vote until you enter it.
3. **Create a poll.** Write a question and give it 2 to 10 options, one per line.
4. **Vote.** Each user can vote **once per poll**. The results (percentages and bars) appear after you vote. The person who created a poll can close it or open it again.
5. **User dashboard.** Shows your profile, the polls you've created with their vote counts, and the polls you've voted in.
6. **Admin dashboard.** Shows every user, poll, option and vote. The admin can add, rename or remove options, open or close polls, and delete votes.

## Run it (Windows)

```
cd pollbox
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open http://127.0.0.1:8000 for the site and http://127.0.0.1:8000/admin/ for the admin dashboard.

On Mac or Linux, use `source venv/bin/activate` instead of `venv\Scripts\activate`.

## Where the OTP code goes

While you're testing, emails are **printed in the terminal** where `runserver` is running. Look for a line like this:

```
Your verification code is: 482913
```

To send real emails with Gmail:

1. Turn on 2-step verification for the Gmail account, then create an **app password** (Google Account → Security → App passwords).
2. In `mysite/settings.py`, delete the `EMAIL_BACKEND = '...console...'` line and uncomment the Gmail block below it.
3. Before you run `runserver`, set your details in the terminal (Windows):
   ```
   set EMAIL_USER=yourname@gmail.com
   set EMAIL_PASSWORD=your-16-letter-app-password
   ```

## How to try it

1. Register two accounts, using the code from the terminal to verify each one.
2. With the first account, go to **Polls → Create a poll**.
3. Log out, log in with the second account, open the poll and vote.
4. Log in at `/admin/` with your superuser account. Under **Polls**, you'll see the poll, its options with their vote counts, and who voted for what.

## How the code works

| File | What it does |
|---|---|
| `core/models.py` | `Poll`, `Choice` (an option) and `Vote`, plus `EmailVerification`, which stores the hashed OTP code. A database rule stops anyone voting twice in the same poll. |
| `core/forms.py` | `RegisterForm`, `LoginForm`, `OTPForm`, `PollForm` (question plus options, one per line) and `VoteForm` |
| `core/views.py` | Sign-up, login and verification, the `dashboard`, and the poll pages: `poll_list`, `poll_create`, `poll_detail`, `poll_vote`, `poll_toggle` |
| `core/admin.py` | Admin dashboard. Each poll page shows its options (with vote counts) and its votes. |
| `core/emails.py` | `send_otp(user)` creates a new code and emails it |
| `core/backends.py` | Lets people log in with their username **or** email |
| `core/urls.py` | URLs for every page |
| `core/templates/core/` | One HTML template for each page |
| `core/static/core/style.css` | All the styling |
| `core/tests.py` | 23 tests covering sign-up, verification, login, polls, voting and the admin. Run them with `python manage.py test core` |

### Pages

| URL | Page |
|---|---|
| `/` | Home, showing the open polls |
| `/register/`, `/login/` | Sign up and log in |
| `/verify-email/` | Enter the 6-digit code |
| `/dashboard/` | Your polls and the polls you've voted in |
| `/polls/` | All polls |
| `/polls/new/` | Create a poll |
| `/polls/<id>/` | Vote, or see the results |
| `/admin/` | Admin dashboard |

### Voting rules

- Only logged-in users with a verified email can create polls or vote.
- You get one vote per poll. Trying to vote again is blocked, even with a double click.
- You can only pick an option that belongs to that poll.
- Closed polls still show their results, but take no new votes.
- Only the person who created a poll (or the admin) can close it.

### OTP rules (change them at the bottom of `settings.py`)

- Codes expire after **10 minutes** (`OTP_EXPIRY_MINUTES`).
- After **5 wrong attempts** the code is locked, and the user has to request a new one (`OTP_MAX_ATTEMPTS`).
- A new code can be requested once every **60 seconds** (`OTP_RESEND_SECONDS`).
- Codes are stored hashed, like passwords.
- Superusers made with `createsuperuser` skip verification.

## Using MySQL instead of SQLite (optional)

1. `pip install pymysql`
2. At the top of `mysite/__init__.py`, add:
   ```python
   import pymysql
   pymysql.install_as_MySQLdb()
   ```
3. Replace `DATABASES` in `settings.py` with:
   ```python
   DATABASES = {
       'default': {
           'ENGINE': 'django.db.backends.mysql',
           'NAME': 'pollbox_db',
           'USER': 'root',
           'PASSWORD': 'your-mysql-password',
           'HOST': 'localhost',
           'PORT': '3306',
       }
   }
   ```
4. Create the `pollbox_db` database in MySQL, then run `python manage.py migrate`.
