"""Registration, sign-in (password or SMS code), verification and profile pages."""
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth import views as auth_views
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.encoding import force_str
from django.utils.http import url_has_allowed_host_and_scheme, urlsafe_base64_decode
from django.views import View
from django.views.generic import CreateView, TemplateView, UpdateView

from apps.core.throttle import hit, ip_key

from .forms import CodeForm, LoginForm, PhoneForm, ProfileForm, RegisterForm
from .models import OtpPurpose
from .services import OtpThrottled, check_phone_code, send_phone_code, send_verification_email
from .tokens import email_verification_token

logger = logging.getLogger("nuvela.accounts")
User = get_user_model()
BACKEND = "apps.accounts.backends.EmailOrPhoneBackend"
SESSION_OTP_PHONE = "otp_login_phone"
SESSION_NEXT = "otp_login_next"


def _safe_next(request, fallback="dashboard:home"):
    target = request.POST.get("next") or request.GET.get("next") or request.session.get(SESSION_NEXT)
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return reverse_lazy(fallback)


class RegisterView(CreateView):
    form_class = RegisterForm
    template_name = "accounts/register.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard:home")
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        if not hit(ip_key(request, "register"), limit=10, window_seconds=3600):
            messages.error(request, "Too many sign-ups from this network. Please try again later.")
            return redirect("accounts:register")
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.save()
        login(self.request, user, backend=BACKEND)
        send_verification_email(user)
        logger.info("New patient registered user=%s", user.pk)
        messages.success(self.request, f"Welcome, {user.display_name}! We sent a confirmation link to {user.email}.")
        return redirect("accounts:verification_sent")


class LoginView(auth_views.LoginView):
    """Password sign-in. "Keep me signed in" decides between a 14-day and a browser-session cookie."""

    form_class = LoginForm
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        if not hit(ip_key(request, "login"), limit=20, window_seconds=600):
            messages.error(request, "Too many sign-in attempts. Please wait a few minutes.")
            return redirect("accounts:login")
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        if form.cleaned_data.get("remember_me"):
            self.request.session.set_expiry(settings.SESSION_COOKIE_AGE)
        else:
            self.request.session.set_expiry(0)  # expires when the browser closes
        self.request.session["login_method"] = "password"
        return response


class LogoutView(auth_views.LogoutView):
    next_page = "core:home"


class PhoneLoginView(View):
    """Step 1 of SMS sign-in: send a code to the phone number."""

    template_name = "accounts/login_phone.html"

    def get(self, request):
        if request.user.is_authenticated:
            return redirect("dashboard:home")
        if request.GET.get("next"):
            request.session[SESSION_NEXT] = request.GET["next"]
        return render(request, self.template_name, {"form": PhoneForm()})

    def post(self, request):
        form = PhoneForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form})
        if not hit(ip_key(request, "otp"), limit=10, window_seconds=600):
            messages.error(request, "Too many requests. Please wait a few minutes.")
            return render(request, self.template_name, {"form": form})
        phone = form.cleaned_data["phone"]
        try:
            payload = send_phone_code(phone, OtpPurpose.LOGIN)
        except OtpThrottled:
            messages.error(request, "Too many codes requested for this number. Please wait a few minutes.")
            return render(request, self.template_name, {"form": form})
        request.session[SESSION_OTP_PHONE] = phone
        if payload.get("devCode"):
            messages.info(request, f"Development mode: your code is {payload['devCode']}.")
        return redirect("accounts:login_phone_verify")


class PhoneLoginVerifyView(View):
    """Step 2 of SMS sign-in: check the code, then sign in (creating a patient account if needed)."""

    template_name = "accounts/login_phone_verify.html"

    def dispatch(self, request, *args, **kwargs):
        self.phone = request.session.get(SESSION_OTP_PHONE)
        if not self.phone:
            return redirect("accounts:login_phone")
        return super().dispatch(request, *args, **kwargs)

    def get(self, request):
        return render(request, self.template_name, {"form": CodeForm(), "phone": self.phone})

    def post(self, request):
        form = CodeForm(request.POST)
        if form.is_valid() and check_phone_code(self.phone, form.cleaned_data["code"], OtpPurpose.LOGIN):
            user, created = User.objects.get_or_create_for_phone(self.phone)
            if not user.is_active:
                messages.error(request, "This account has been disabled.")
                return redirect("accounts:login")
            if not user.phone_verified:
                user.mark_phone_verified()
            target = _safe_next(request)
            request.session.pop(SESSION_OTP_PHONE, None)
            request.session.pop(SESSION_NEXT, None)
            login(request, user, backend=BACKEND)
            request.session["login_method"] = "sms"
            logger.info("SMS sign-in user=%s created=%s", user.pk, created)
            if created:
                messages.success(request, "Your patient account is ready. Add your name and e-mail in your profile.")
            return redirect(target)
        if form.is_valid():
            form.add_error("code", "The code is incorrect or has expired.")
        return render(request, self.template_name, {"form": form, "phone": self.phone})


class VerifyEmailView(View):
    """Opens the link from the confirmation e-mail."""

    def get(self, request, uidb64, token):
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)))
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            user = None
        if user is not None and email_verification_token.check_token(user, token):
            user.mark_email_verified()
            logger.info("E-mail verified user=%s", user.pk)
            messages.success(request, "Thank you, your e-mail address is confirmed.")
            if not request.user.is_authenticated:
                login(request, user, backend=BACKEND)
            return redirect("dashboard:home")
        logger.warning("Invalid e-mail verification link uid=%s", uidb64)
        return render(request, "accounts/verify_email_invalid.html", status=400)


class VerificationSentView(LoginRequiredMixin, TemplateView):
    template_name = "accounts/verification_sent.html"


class VerifyRequiredView(LoginRequiredMixin, TemplateView):
    template_name = "accounts/verify_required.html"


class ResendVerificationView(LoginRequiredMixin, View):
    def post(self, request):
        user = request.user
        if user.email_verified:
            messages.info(request, "Your e-mail address is already confirmed.")
        elif not user.email:
            messages.error(request, "Add an e-mail address in your profile first.")
        elif hit(f"verify-mail:{user.pk}", limit=3, window_seconds=3600):
            send_verification_email(user)
            messages.success(request, f"A new confirmation link was sent to {user.email}.")
        else:
            messages.error(request, "Please wait before requesting another e-mail.")
        return redirect(request.POST.get("next") or "accounts:verify_required")


class VerifyPhoneView(LoginRequiredMixin, View):
    """Confirms the signed-in user's phone number with an SMS code (send, then check)."""

    template_name = "accounts/verify_phone.html"

    def get(self, request):
        return render(request, self.template_name, {"phone_form": PhoneForm(initial={"phone": request.user.phone}), "code_form": CodeForm()})

    def post(self, request):
        user = request.user
        if request.POST.get("action") == "send":
            phone_form = PhoneForm(request.POST)
            if phone_form.is_valid():
                phone = phone_form.cleaned_data["phone"]
                if User.objects.filter(phone=phone).exclude(pk=user.pk).exists():
                    phone_form.add_error("phone", "This phone number belongs to another account.")
                else:
                    try:
                        payload = send_phone_code(phone, OtpPurpose.VERIFY_PHONE, user=user)
                        request.session["verify_phone"] = phone
                        messages.success(request, f"We sent a 6-digit code to {phone}.")
                        if payload.get("devCode"):
                            messages.info(request, f"Development mode: your code is {payload['devCode']}.")
                    except OtpThrottled:
                        messages.error(request, "Too many codes requested. Please wait a few minutes.")
            return render(request, self.template_name, {"phone_form": phone_form, "code_form": CodeForm(), "code_sent": "verify_phone" in request.session})

        code_form = CodeForm(request.POST)
        phone = request.session.get("verify_phone")
        if phone and code_form.is_valid() and check_phone_code(phone, code_form.cleaned_data["code"], OtpPurpose.VERIFY_PHONE):
            user.phone = phone
            user.save(update_fields=["phone", "updated_at"])
            user.mark_phone_verified()
            request.session.pop("verify_phone", None)
            logger.info("Phone verified user=%s", user.pk)
            messages.success(request, "Your phone number is confirmed.")
            return redirect("dashboard:home")
        if code_form.is_valid():
            code_form.add_error("code", "The code is incorrect or has expired.")
        return render(
            request,
            self.template_name,
            {"phone_form": PhoneForm(initial={"phone": phone or user.phone}), "code_form": code_form, "code_sent": bool(phone)},
        )


class ProfileView(LoginRequiredMixin, UpdateView):
    form_class = ProfileForm
    template_name = "accounts/profile.html"
    success_url = reverse_lazy("accounts:profile")

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        user = form.save(commit=False)
        if "email" in form.changed_data:
            user.email_verified_at = None
        if "phone" in form.changed_data:
            user.phone_verified_at = None
        user.save()
        if "email" in form.changed_data and user.email:
            send_verification_email(user)
            messages.info(self.request, "We sent a confirmation link to your new e-mail address.")
        logger.info("Profile updated user=%s fields=%s", user.pk, ",".join(form.changed_data))
        messages.success(self.request, "Your profile was saved.")
        return redirect(self.success_url)


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        messages.success(self.request, "Your password was changed.")
        logger.info("Password changed user=%s", self.request.user.pk)
        return super().form_valid(form)
