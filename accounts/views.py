from urllib.parse import urlencode

from django.contrib import messages
from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.hashers import check_password
from django.contrib.auth.models import Group, User
from django.contrib.sessions.models import Session
from django.db import transaction
from django.db.migrations.recorder import MigrationRecorder
from django.db.models import BooleanField, Count, Exists, OuterRef, Value
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import OTPVerificationForm, ProfileAccountForm, RegistrationForm, UserProfileForm
from .models import Follow, PhoneVerification


OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60


def home(request):
    return render(request, "accounts/home.html")


def send_development_otp(request, verification):
    code = verification.generate_otp()
    verification.save()
    request.session["development_otp"] = code
    print(f"Development OTP for {verification.user.username}: {code}")


def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        user.is_active = False
        user.save()
        verification = PhoneVerification.objects.create(
            user=user,
            phone_number=form.cleaned_data["phone_number"],
        )
        send_development_otp(request, verification)
        request.session["pending_verification_user_id"] = user.id
        messages.success(request, "We generated a verification code for your phone number.")
        return redirect("accounts:verify_phone")
    return render(request, "accounts/register.html", {"form": form})


def verify_phone(request):
    user_id = request.session.get("pending_verification_user_id")
    verification = PhoneVerification.objects.filter(user_id=user_id, is_verified=False).select_related("user").first()
    if verification is None:
        messages.error(request, "Start registration before verifying a phone number.")
        return redirect("accounts:register")

    form = OTPVerificationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if verification.otp_expires_at is None or verification.otp_expires_at <= timezone.now():
            messages.error(request, "This code has expired. Request a new code and try again.")
        elif verification.otp_attempts >= OTP_MAX_ATTEMPTS:
            messages.error(request, "You have used all five attempts. Request a new code.")
        else:
            verification.otp_attempts += 1
            if check_password(form.cleaned_data["otp"], verification.otp_hash):
                verification.is_verified = True
                verification.otp_hash = ""
                verification.otp_expires_at = None
                verification.otp_attempts = 0
                verification.save()
                verification.user.is_active = True
                verification.user.save(update_fields=["is_active"])
                request.session.pop("pending_verification_user_id", None)
                request.session.pop("development_otp", None)
                login(request, verification.user)
                messages.success(request, "Phone number verified. Your account is ready.")
                return redirect("accounts:dashboard")
            verification.save(update_fields=["otp_attempts", "updated_at"])
            messages.error(request, "That code is incorrect.")

    remaining_seconds = 0
    if verification.otp_last_sent_at:
        elapsed = (timezone.now() - verification.otp_last_sent_at).total_seconds()
        remaining_seconds = max(0, OTP_RESEND_COOLDOWN_SECONDS - int(elapsed))
    return render(request, "accounts/verify_phone.html", {
        "form": form,
        "phone_number": verification.phone_number,
        "development_otp": request.session.get("development_otp") if settings.DEBUG else None,
        "remaining_seconds": remaining_seconds,
    })


def resend_otp(request):
    if request.method != "POST":
        return redirect("accounts:verify_phone")
    user_id = request.session.get("pending_verification_user_id")
    verification = PhoneVerification.objects.filter(user_id=user_id, is_verified=False).select_related("user").first()
    if verification is None:
        return redirect("accounts:register")
    elapsed = (timezone.now() - verification.otp_last_sent_at).total_seconds() if verification.otp_last_sent_at else OTP_RESEND_COOLDOWN_SECONDS
    if elapsed < OTP_RESEND_COOLDOWN_SECONDS:
        messages.error(request, f"Wait {OTP_RESEND_COOLDOWN_SECONDS - int(elapsed)} seconds before requesting another code.")
    else:
        send_development_otp(request, verification)
        messages.success(request, "A new verification code has been generated.")
    return redirect("accounts:verify_phone")


@login_required
def dashboard(request):
    profile = request.user.profile
    return render(request, "accounts/dashboard.html", {
        "profile": profile,
        "follower_count": request.user.followers.count(),
        "following_count": request.user.following.count(),
    })


@login_required
@require_POST
def toggle_account_type(request):
    profile = request.user.profile
    profile.account_type = "private" if profile.account_type == "public" else "public"
    profile.save(update_fields=["account_type", "updated_at"])
    messages.success(request, f"Your account is now {profile.get_account_type_display().lower()}.")
    return redirect("accounts:dashboard")


@login_required
def edit_profile(request):
    profile = request.user.profile
    if request.method == "POST":
        account_form = ProfileAccountForm(request.POST, instance=request.user)
        profile_form = UserProfileForm(request.POST, request.FILES, instance=profile)
        account_form_is_valid = account_form.is_valid()
        profile_form_is_valid = profile_form.is_valid()
        if account_form_is_valid and profile_form_is_valid:
            with transaction.atomic():
                account_form.save()
                profile_form.save()
            messages.success(request, "Your profile has been updated.")
            return redirect("accounts:dashboard")
    else:
        account_form = ProfileAccountForm(instance=request.user)
        profile_form = UserProfileForm(instance=profile)

    return render(request, "accounts/edit_profile.html", {
        "account_form": account_form,
        "profile_form": profile_form,
        "profile": profile,
    })


def public_profile(request, username):
    profile_user = get_object_or_404(
        get_user_model().objects.select_related("profile"),
        username=username,
    )
    profile = profile_user.profile
    is_following = (
        request.user.is_authenticated
        and request.user != profile_user
        and Follow.objects.filter(follower=request.user, following=profile_user).exists()
    )
    is_owner = request.user.is_authenticated and request.user == profile_user
    can_view_details = profile.account_type == "public" or is_owner or is_following
    return render(request, "accounts/public_profile.html", {
        "profile": profile,
        "follower_count": profile_user.followers.count() if can_view_details else None,
        "following_count": profile_user.following.count() if can_view_details else None,
        "is_following": is_following,
        "can_view_details": can_view_details,
    })


@login_required
@require_POST
def toggle_follow(request, username):
    profile_user = get_object_or_404(get_user_model(), username=username)
    if request.user.pk == profile_user.pk:
        messages.error(request, "You cannot follow yourself.")
        return redirect("accounts:public_profile", username=username)

    follow, created = Follow.objects.get_or_create(
        follower=request.user,
        following=profile_user,
    )
    if created:
        messages.success(request, f"You are now following {profile_user.username}.")
    else:
        follow.delete()
        messages.success(request, f"You unfollowed {profile_user.username}.")
    return redirect("accounts:public_profile", username=username)


def user_search(request):
    query = request.GET.get("q", "").strip()[:150]
    users = get_user_model().objects.filter(is_active=True)
    if query:
        users = users.filter(username__icontains=query)
    else:
        users = users.none()
    if request.user.is_authenticated:
        users = users.exclude(pk=request.user.pk).annotate(
            is_following=Exists(
                Follow.objects.filter(follower=request.user, following_id=OuterRef("pk"))
            )
        )
    else:
        users = users.annotate(is_following=Value(False, output_field=BooleanField()))

    users = users.select_related("profile").annotate(
        follower_count=Count("followers", distinct=True),
        following_count=Count("following", distinct=True),
    ).order_by("username")
    return render(request, "accounts/user_search.html", {
        "query": query,
        "results": users,
    })


def redirect_to_user_search(request):
    query = request.POST.get("q", "").strip()[:150]
    search_url = reverse("accounts:user_search")
    if query:
        search_url = f"{search_url}?{urlencode({'q': query})}"
    return redirect(search_url)


@login_required
@require_POST
def follow_user(request, user_id):
    target_user = get_object_or_404(get_user_model(), pk=user_id, is_active=True)
    if target_user.pk == request.user.pk:
        messages.error(request, "You cannot follow yourself.")
        return redirect_to_user_search(request)

    _, created = Follow.objects.get_or_create(
        follower=request.user,
        following=target_user,
    )
    if created:
        messages.success(request, f"You are now following {target_user.username}.")
    else:
        messages.info(request, f"You already follow {target_user.username}.")
    return redirect_to_user_search(request)


@login_required
@require_POST
def unfollow_user(request, user_id):
    target_user = get_object_or_404(get_user_model(), pk=user_id, is_active=True)
    deleted_count, _ = Follow.objects.filter(
        follower=request.user,
        following=target_user,
    ).delete()
    if deleted_count:
        messages.success(request, f"You unfollowed {target_user.username}.")
    else:
        messages.info(request, f"You do not follow {target_user.username}.")
    return redirect_to_user_search(request)


@login_required
def page_two(request):
    return render(request, "accounts/page_two.html")


@user_passes_test(lambda user: user.is_authenticated and user.is_superuser)
def admin_overview(request):
    context = {
        "user_count": User.objects.count(),
        "active_user_count": User.objects.filter(is_active=True).count(),
        "group_count": Group.objects.count(),
        "session_count": Session.objects.filter(expire_date__gt=timezone.now()).count(),
        "migration_count": MigrationRecorder.Migration.objects.count(),
        "users": User.objects.order_by("-date_joined")[:10],
    }
    return render(request, "accounts/admin_overview.html", context)

