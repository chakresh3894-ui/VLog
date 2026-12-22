import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class PhoneVerification(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    phone_number = models.CharField(max_length=16, unique=True)
    is_verified = models.BooleanField(default=False)
    otp_hash = models.CharField(max_length=128, blank=True)
    otp_expires_at = models.DateTimeField(null=True, blank=True)
    otp_attempts = models.PositiveSmallIntegerField(default=0)
    otp_last_sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def generate_otp(self):
        code = str(secrets.randbelow(9000) + 1000)
        self.otp_hash = make_password(code)
        self.otp_expires_at = timezone.now() + timedelta(minutes=5)
        self.otp_attempts = 0
        self.otp_last_sent_at = timezone.now()
        return code


class UserProfile(models.Model):
    ACCOUNT_TYPE_CHOICES = [
        ("public", "Public"),
        ("private", "Private"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    profile_image = models.ImageField(
        upload_to="profile_images/",
        default="profile_images/default-avatar.svg",
    )
    bio = models.TextField(max_length=500, blank=True)
    is_creator = models.BooleanField(default=False)
    account_type = models.CharField(
        max_length=7,
        choices=ACCOUNT_TYPE_CHOICES,
        default="public",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user} profile"


class Follow(models.Model):
    follower = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="following",
    )
    following = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="followers",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("follower", "following"),
                name="unique_follow_pair",
            ),
            models.CheckConstraint(
                check=~models.Q(follower=models.F("following")),
                name="follow_no_self",
            ),
        ]

    def clean(self):
        super().clean()
        if self.follower_id and self.follower_id == self.following_id:
            raise ValidationError("You cannot follow yourself.")

    def __str__(self):
        return f"{self.follower} follows {self.following}"

