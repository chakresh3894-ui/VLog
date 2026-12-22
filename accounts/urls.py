from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views

app_name = "accounts"
urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("account/toggle-privacy/", views.toggle_account_type, name="toggle_account_type"),
    path("edit-profile/", views.edit_profile, name="edit_profile"),
    path("users/<str:username>/", views.public_profile, name="public_profile"),
    path("users/<str:username>/follow/", views.toggle_follow, name="toggle_follow"),
    path("search/", views.user_search, name="user_search"),
    path("search/follow/<int:user_id>/", views.follow_user, name="follow_user"),
    path("search/unfollow/<int:user_id>/", views.unfollow_user, name="unfollow_user"),
    path("page-two/", views.page_two, name="page_two"),
    path("admin-dashboard/", views.admin_overview, name="admin_overview"),
    path("register/", views.register, name="register"),
    path("verify-phone/", views.verify_phone, name="verify_phone"),
    path("verify-phone/resend/", views.resend_otp, name="resend_otp"),
    path("login/", auth_views.LoginView.as_view(template_name="accounts/login.html"), name="login"),
    path("password/reset/", auth_views.PasswordResetView.as_view(
        template_name="accounts/password_reset.html",
        email_template_name="accounts/password_reset_email.txt",
        subject_template_name="accounts/password_reset_subject.txt",
        success_url=reverse_lazy("accounts:password_reset_done"),
    ), name="password_reset"),
    path("password/reset/done/", auth_views.PasswordResetDoneView.as_view(
        template_name="accounts/password_reset_done.html"
    ), name="password_reset_done"),
    path("password/reset/<uidb64>/<token>/", auth_views.PasswordResetConfirmView.as_view(
        template_name="accounts/password_reset_confirm.html",
        success_url=reverse_lazy("accounts:password_reset_complete"),
    ), name="password_reset_confirm"),
    path("password/reset/complete/", auth_views.PasswordResetCompleteView.as_view(
        template_name="accounts/password_reset_complete.html"
    ), name="password_reset_complete"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("password/change/", auth_views.PasswordChangeView.as_view(
        template_name="accounts/password_change.html",
        success_url=reverse_lazy("accounts:password_change_done"),
    ), name="password_change"),
    path("password/change/done/", auth_views.PasswordChangeDoneView.as_view(
        template_name="accounts/password_change_done.html"
    ), name="password_change_done"),
]

