"""Access-control mixins for class-based views (roles on top of Django permissions)."""
import logging

from django.contrib.auth.mixins import AccessMixin, LoginRequiredMixin, PermissionRequiredMixin

logger = logging.getLogger("nuvela.security")


class RoleRequiredMixin(LoginRequiredMixin):
    """Allows only users whose `role` is in `allowed_roles` (each role has its own dashboard)."""

    allowed_roles = ()

    def dispatch(self, request, *args, **kwargs):
        user = request.user
        if user.is_authenticated and user.role not in self.allowed_roles:
            logger.warning("Role %s denied for %s on %s", user.role, user.pk, request.path)
            self.raise_exception = True
            return self.handle_no_permission()
        return super().dispatch(request, *args, **kwargs)


class StaffPermissionMixin(LoginRequiredMixin, PermissionRequiredMixin):
    """Django model permissions (assigned to each role's Group); anonymous → login, others → 403."""

    raise_exception = False

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            logger.warning("Permission %s denied for %s on %s", self.permission_required, self.request.user.pk, self.request.path)
            self.raise_exception = True
        return super().handle_no_permission()


class VerifiedUserRequiredMixin(AccessMixin):
    """Booking needs a verified e-mail address or phone number."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not request.user.is_verified:
            from django.contrib import messages
            from django.shortcuts import redirect

            messages.warning(request, "Please verify your e-mail address or phone number before booking.")
            return redirect("accounts:verify_required")
        return super().dispatch(request, *args, **kwargs)
