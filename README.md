# Django Authentication Portal

Everything for this application is contained in this folder.

## Setup

1. Install Python 3.11+ and PostgreSQL.
2. Create a PostgreSQL database and user.
3. In this folder, run:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

4. Edit `.env` with your PostgreSQL credentials and a unique Django secret key.
5. Apply built-in Django migrations and start the app:

   ```powershell
   python manage.py migrate
   python manage.py runserver
   ```

Visit `http://127.0.0.1:8000/` to explore public video topics without an account. Topic links open public YouTube results. The navbar has the site's single search bar for active users by partial username; sign in to follow or unfollow results. Users can switch their account between public and private from the dashboard. Private accounts show only their username and avatar to non-followers. `account_type` is stored on `UserProfile`; the built-in `auth_user` table is unchanged. The signed-in dashboard is available at `/dashboard/`; edit profiles there, and view public profiles at `/users/<username>/`. The profile migration creates a profile for existing users and new accounts get a profile automatically. Profile image uploads are stored under `MEDIA_ROOT` (`media/`) during local development; production deployments should configure a web server or object storage to serve uploaded media.

## Phone verification and password recovery

- New registrations require an international-format phone number and a 4-digit verification code.
- The OTP is stored as a hash, expires after 5 minutes, permits 5 attempts, and can be resent after 60 seconds.
- While `DJANGO_DEBUG=True`, the OTP is printed in the development-server terminal and shown on the verification page. Never enable this display in production.
- The **Forgot your password?** link uses Django's password-reset flow. With the default console email backend, the reset link is printed in the development-server terminal. Configure a real SMTP email backend before production.

### Sending real email with Gmail

Django includes SMTP email support, so no additional Python package is required. To send reset emails through a personal Gmail account:

1. Turn on 2-Step Verification for the Gmail account.
2. Create a 16-digit Google App Password for this application.
3. In `.env`, set `DJANGO_EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, then fill in `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, and `DEFAULT_FROM_EMAIL` with the values shown in `.env.example`.
4. Restart `python manage.py runserver` and use the password-reset page to test delivery.

Never commit `.env` or share the app password. Gmail App Passwords require 2-Step Verification and can be revoked from your Google Account.

After pulling these changes, apply the new database migration:

```powershell
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

## Validation

```powershell
python manage.py check
python manage.py test
```

Tests require the PostgreSQL values in `.env` because Django creates a temporary test database.
