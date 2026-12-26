from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.RegisterView.as_view(), name="register"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("login/phone/", views.PhoneLoginView.as_view(), name="login_phone"),
    path("login/phone/verify/", views.PhoneLoginVerifyView.as_view(), name="login_phone_verify"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("verify/", views.VerifyRequiredView.as_view(), name="verify_required"),
    path("verify/email/sent/", views.VerificationSentView.as_view(), name="verification_sent"),
    path("verify/email/resend/", views.ResendVerificationView.as_view(), name="resend_verification"),
    path("verify/email/<str:uidb64>/<str:token>/", views.VerifyEmailView.as_view(), name="verify_email"),
    path("verify/phone/", views.VerifyPhoneView.as_view(), name="verify_phone"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("password/", views.PasswordChangeView.as_view(), name="password_change"),
]
