"""Role → Django Group with permissions. Run after every migrate (see signals.py), idempotent.

Views check permissions with `user.has_perm(...)` / PermissionRequiredMixin, so changing what a
role may do only means editing this table.
"""
import logging

from django.contrib.auth.models import Group, Permission

logger = logging.getLogger("nuvela.accounts")

PROJECT_APPS = ["core", "accounts", "clinic", "doctors", "appointments", "journal"]

ROLE_PERMISSIONS = {
    "ADMIN": ["*"],
    "EDITOR": [
        "clinic.*",
        "journal.*",
        "core.add_media",
        "core.change_media",
        "core.delete_media",
        "core.view_media",
        "core.view_sitesetting",
        "core.change_sitesetting",
        "doctors.view_doctor",
        "doctors.change_doctor",
        "doctors.view_review",
        "doctors.change_review",
        "doctors.moderate_reviews",
        "appointments.view_appointment",
    ],
    "RECEPTIONIST": [
        "appointments.view_appointment",
        "appointments.change_appointment",
        "appointments.manage_appointments",
        "appointments.view_patient_info",
        "appointments.view_clinic_stats",
        "appointments.view_lead",
        "appointments.change_lead",
        "appointments.handle_leads",
        "doctors.view_doctor",
        "doctors.view_workinghour",
        "doctors.view_review",
        "accounts.view_user",
    ],
    "DOCTOR": [
        "doctors.manage_own_schedule",
        "doctors.view_doctor",
        "doctors.view_review",
        "appointments.view_appointment",
        "appointments.view_patient_info",
    ],
    "PATIENT": [
        "appointments.add_appointment",
        "doctors.add_review",
        "doctors.view_doctor",
    ],
}


def group_name(role):
    return role.title()  # "ADMIN" → "Admin"


def _resolve(spec):
    perms = Permission.objects.select_related("content_type")
    if spec == "*":
        return perms.filter(content_type__app_label__in=PROJECT_APPS)
    app_label, codename = spec.split(".", 1)
    if codename == "*":
        return perms.filter(content_type__app_label=app_label)
    return perms.filter(content_type__app_label=app_label, codename=codename)


def sync_role_groups():
    """Creates one Group per role and sets its permissions (skips permissions not created yet)."""
    for role, specs in ROLE_PERMISSIONS.items():
        group, _ = Group.objects.get_or_create(name=group_name(role))
        permissions = set()
        for spec in specs:
            permissions.update(_resolve(spec))
        group.permissions.set(permissions)
    logger.info("Role groups synchronised (%s roles)", len(ROLE_PERMISSIONS))


def assign_role_group(user):
    """Keeps exactly one role group on the user."""
    wanted = Group.objects.filter(name=group_name(user.role)).first()
    role_groups = Group.objects.filter(name__in=[group_name(r) for r in ROLE_PERMISSIONS])
    current = set(user.groups.filter(pk__in=role_groups).values_list("pk", flat=True))
    if wanted and current == {wanted.pk}:
        return
    user.groups.remove(*role_groups)
    if wanted:
        user.groups.add(wanted)
