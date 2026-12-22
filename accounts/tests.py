from importlib import import_module
from io import BytesIO
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from PIL import Image
from django.apps import apps
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, connections, transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Follow, PhoneVerification, UserProfile


class AccountFlowTests(TestCase):
    def test_homepage_is_public_and_links_to_login(self):
        response = self.client.get(reverse("accounts:home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Public videos")
        self.assertContains(response, 'placeholder="Search videos and topics"')
        self.assertNotContains(response, "video-card")
        self.assertContains(response, reverse("accounts:login"))

    def test_registration_requires_phone_verification(self):
        response = self.client.post(reverse("accounts:register"), {
            "username": "newuser", "email": "newuser@example.com",
            "phone_number": "+919876543210",
            "password1": "StrongPassword!123", "password2": "StrongPassword!123",
        })
        self.assertRedirects(response, reverse("accounts:verify_phone"))
        user = User.objects.get(username="newuser")
        self.assertFalse(user.is_active)
        self.assertFalse(PhoneVerification.objects.get(user=user).is_verified)
        self.assertTrue(UserProfile.objects.filter(user=user).exists())

    def test_new_user_automatically_gets_default_profile(self):
        user = User.objects.create_user(username="profileuser", password="StrongPassword!123")

        self.assertEqual(user.profile.profile_image.name, "profile_images/default-avatar.svg")
        self.assertFalse(user.profile.is_creator)
        self.assertEqual(user.profile.bio, "")

    def test_profile_migration_backfills_existing_users_without_profiles(self):
        user = User.objects.create_user(username="legacyuser", password="StrongPassword!123")
        user.profile.delete()
        migration = import_module("accounts.migrations.0002_userprofile_follow")

        migration.create_profiles_for_existing_users(
            apps,
            SimpleNamespace(connection=connections["default"]),
        )

        self.assertTrue(UserProfile.objects.filter(user=user).exists())

    def test_correct_otp_activates_account(self):
        user = User.objects.create_user(username="newuser", password="StrongPassword!123", is_active=False)
        verification = PhoneVerification.objects.create(user=user, phone_number="+919876543210")
        code = verification.generate_otp()
        verification.save()
        session = self.client.session
        session["pending_verification_user_id"] = user.id
        session.save()

        response = self.client.post(reverse("accounts:verify_phone"), {"otp": code})

        self.assertRedirects(response, reverse("accounts:dashboard"))
        user.refresh_from_db()
        verification.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(verification.is_verified)

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("accounts:dashboard"))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('accounts:dashboard')}")

    def test_dashboard_displays_profile_details_and_follow_counts(self):
        user = User.objects.create_user(
            username="viewer",
            password="StrongPassword!123",
            email="viewer@example.com",
            first_name="View",
            last_name="Er",
        )
        user.profile.bio = "A short bio"
        user.profile.is_creator = True
        user.profile.save()
        followed_user = User.objects.create_user(username="followed", password="StrongPassword!123")
        follower_user = User.objects.create_user(username="follower", password="StrongPassword!123")
        Follow.objects.create(follower=user, following=followed_user)
        Follow.objects.create(follower=follower_user, following=user)
        self.client.force_login(user)

        response = self.client.get(reverse("accounts:dashboard"))

        self.assertContains(response, "viewer@example.com")
        self.assertContains(response, "A short bio")
        self.assertContains(response, "Creator")
        self.assertContains(response, "1</strong> followers")
        self.assertContains(response, "1</strong> following")
        self.assertContains(response, "Edit Profile")
        self.assertContains(response, user.profile.profile_image.url)

    def test_edit_profile_updates_user_profile_and_image(self):
        user = User.objects.create_user(username="editor", password="StrongPassword!123")
        self.client.force_login(user)
        image_buffer = BytesIO()
        Image.new("RGB", (2, 2), color="purple").save(image_buffer, format="PNG")
        image = SimpleUploadedFile("avatar.png", image_buffer.getvalue(), content_type="image/png")

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(reverse("accounts:edit_profile"), {
                    "first_name": "Ada",
                    "last_name": "Lovelace",
                    "bio": "Building useful things.",
                    "is_creator": "on",
                    "profile_image": image,
                })
                user.refresh_from_db()
                user.profile.refresh_from_db()

                self.assertRedirects(response, reverse("accounts:dashboard"))
                self.assertEqual(user.first_name, "Ada")
                self.assertEqual(user.last_name, "Lovelace")
                self.assertEqual(user.profile.bio, "Building useful things.")
                self.assertTrue(user.profile.is_creator)
                self.assertTrue(user.profile.profile_image.name.startswith("profile_images/"))
                self.assertTrue(user.profile.profile_image.path.startswith(media_root))

    def test_edit_profile_requires_login(self):
        response = self.client.get(reverse("accounts:edit_profile"))

        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('accounts:edit_profile')}",
        )

    def test_public_profile_is_accessible_and_follow_can_be_toggled(self):
        viewer = User.objects.create_user(username="viewer", password="StrongPassword!123")
        creator = User.objects.create_user(
            username="creator",
            password="StrongPassword!123",
            first_name="Video",
            last_name="Maker",
            email="private@example.com",
        )
        creator.profile.bio = "Public creator bio"
        creator.profile.is_creator = True
        creator.profile.save()
        profile_url = reverse("accounts:public_profile", args=[creator.username])

        public_response = self.client.get(profile_url)
        self.assertContains(public_response, "Video Maker")
        self.assertContains(public_response, "Public creator bio")
        self.assertContains(public_response, "Creator")
        self.assertContains(public_response, "0</strong> followers")
        self.assertNotContains(public_response, "private@example.com")
        follow_url = reverse("accounts:toggle_follow", args=[creator.username])
        self.assertRedirects(
            self.client.post(follow_url),
            f"{reverse('accounts:login')}?next={follow_url}",
        )
        self.assertContains(public_response, "Log in to follow")

        self.client.force_login(viewer)
        self.assertContains(self.client.get(profile_url), "Follow</button>")
        self.assertEqual(self.client.get(follow_url).status_code, 405)
        self.assertRedirects(self.client.post(follow_url), profile_url)
        self.assertTrue(Follow.objects.filter(follower=viewer, following=creator).exists())
        followed_response = self.client.get(profile_url)
        self.assertContains(followed_response, "Unfollow</button>")
        self.assertContains(followed_response, "1</strong> followers")
        self.assertRedirects(self.client.post(follow_url), profile_url)
        self.assertFalse(Follow.objects.filter(follower=viewer, following=creator).exists())

    def test_users_cannot_follow_themselves_and_duplicate_follows_are_rejected(self):
        user = User.objects.create_user(username="sameuser", password="StrongPassword!123")
        other_user = User.objects.create_user(username="otheruser", password="StrongPassword!123")
        Follow.objects.create(follower=user, following=other_user)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Follow.objects.create(follower=user, following=other_user)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Follow.objects.create(follower=user, following=user)

        self.client.force_login(user)
        self.assertRedirects(
            self.client.post(reverse("accounts:toggle_follow", args=[user.username])),
            reverse("accounts:public_profile", args=[user.username]),
        )

    def test_page_two_requires_login(self):
        response = self.client.get(reverse("accounts:page_two"))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('accounts:page_two')}")

    def test_admin_overview_requires_superuser(self):
        user = User.objects.create_user(username="member", password="StrongPassword!123")
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:admin_overview"))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('accounts:admin_overview')}")

    def test_superuser_can_view_admin_overview(self):
        user = User.objects.create_superuser(username="admin", password="StrongPassword!123")
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:admin_overview"))
        self.assertContains(response, "Admin overview")

    def test_password_reset_page_is_available(self):
        response = self.client.get(reverse("accounts:password_reset"))
        self.assertContains(response, "Reset your password")

