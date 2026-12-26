"""Role-protected admin endpoints: stats, bookings, leads, users, FAQ, reviews, journal, uploads."""
import logging
import re
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from apps.accounts.models import RefreshToken
from apps.appointments import services
from apps.appointments.models import Appointment, Lead
from apps.clinic.models import Service
from apps.core.models import Media
from apps.doctors.models import Doctor
from apps.journal.models import BlogPost, Faq, PostCategory, Testimonial

from .. import forms as f
from ..http import ADMIN_ROLES, EDITOR_ROLES, STAFF_ROLES, ApiError, api_view, created, json_body, no_content, ok, page_params, paginate_queryset
from ..serializers import appointment_view, faq_view, lead_view, testimonial_view, user_view

logger = logging.getLogger("nuvela.api")
User = get_user_model()
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif", "image/svg+xml"}


def _form(form_class, request, **kwargs):
    form = form_class(f.snake_case(json_body(request)), **kwargs)
    if not form.is_valid():
        raise ApiError.from_form(form)
    return form


@api_view(roles=STAFF_ROLES)
def stats(request):
    since = timezone.now() - timedelta(days=30)
    return ok(
        {
            "appointments": Appointment.objects.status_counts(),
            "appointmentsLast30Days": Appointment.objects.filter(created_at__gte=since).count(),
            "upcomingVisits": Appointment.objects.upcoming().count(),
            "newLeads": Lead.objects.filter(status="NEW").count(),
            "patients": User.objects.patients().count(),
            "activeServices": Service.objects.active().count(),
            "doctors": Doctor.objects.bookable().count(),
        }
    )


@api_view(roles=STAFF_ROLES)
def appointments(request):
    qs = Appointment.objects.select_related("service", "doctor").search(request.GET.get("q", "").strip()[:80]).order_by("-created_at")
    if request.GET.get("status"):
        qs = qs.filter(status=request.GET["status"].upper())
    if request.api_user.role == "DOCTOR":
        qs = qs.filter(doctor__user=request.api_user)
    page, limit = page_params(request, 25, 100)
    items, meta = paginate_queryset(qs, page, limit)
    return ok([appointment_view(a, staff=True) for a in items], meta)


@api_view(methods=("PATCH",), roles=STAFF_ROLES)
def appointment_update(request, pk):
    appointment = get_object_or_404(Appointment.objects.select_related("doctor", "service"), pk=pk)
    if not appointment.can_manage(request.api_user):
        raise ApiError(403, "You do not have access to this resource")
    data = _form(f.AppointmentUpdateApiForm, request).cleaned_data
    if not data["status"] and not data["admin_note"]:
        raise ApiError(422, "Nothing to update")
    if data["admin_note"]:
        appointment.staff_note = data["admin_note"]
        appointment.save(update_fields=["staff_note", "updated_at"])
    if data["status"] and data["status"] != appointment.status:
        try:
            services.change_status(appointment, data["status"], by=request.api_user)
        except services.BookingError as error:
            raise ApiError(409, str(error)) from error
    return ok(appointment_view(appointment, staff=True))


@api_view(roles=("ADMIN", "RECEPTIONIST", "DOCTOR", "EDITOR"))
def leads(request):
    qs = Lead.objects.search(request.GET.get("q", "").strip()[:80])
    if request.GET.get("status"):
        qs = qs.filter(status=request.GET["status"].upper())
    page, limit = page_params(request, 25, 100)
    items, meta = paginate_queryset(qs, page, limit)
    return ok([lead_view(x) for x in items], meta)


@api_view(methods=("PATCH",), roles=STAFF_ROLES)
def lead_update(request, pk):
    lead = get_object_or_404(Lead, pk=pk)
    lead.status = _form(f.LeadUpdateApiForm, request).cleaned_data["status"]
    lead.save(update_fields=["status", "updated_at"])
    return ok(lead_view(lead))


@api_view(roles=ADMIN_ROLES)
def users(request):
    qs = User.objects.search(request.GET.get("q", "").strip()[:80])
    if request.GET.get("status"):
        qs = qs.filter(role=request.GET["status"].upper())
    page, limit = page_params(request, 25, 100)
    items, meta = paginate_queryset(qs, page, limit)
    return ok([user_view(u, admin=True) for u in items], meta)


@api_view(methods=("PATCH",), roles=ADMIN_ROLES)
def user_update(request, pk):
    user = get_object_or_404(User, pk=pk)
    data = _form(f.UserUpdateApiForm, request).cleaned_data
    if not data["role"] and data["is_active"] is None:
        raise ApiError(422, "Nothing to update")
    actor = request.api_user
    if actor.pk == user.pk and ((data["role"] and data["role"] != actor.role) or data["is_active"] is False):
        raise ApiError(400, "You cannot change your own role or disable your own account")
    if data["role"]:
        user.role = data["role"]
    if data["is_active"] is not None:
        user.is_active = data["is_active"]
    user.save()
    if user.is_active is False:
        RefreshToken.objects.revoke_all(user)
    logger.info("API user update %s by %s: role=%s active=%s", user.pk, actor.pk, user.role, user.is_active)
    return ok(user_view(user, admin=True))


def _crud(model, form_class, view, request, pk=None):
    instance = get_object_or_404(model, pk=pk) if pk is not None else None
    if request.method == "DELETE":
        instance.delete()
        return no_content()
    form = _form(form_class, request, instance=instance)
    saved = form.save()
    return ok(view(saved)) if pk is not None else created(view(saved))


@api_view(methods=("POST",), roles=EDITOR_ROLES)
def faq_create(request):
    return _crud(Faq, f.FaqApiForm, faq_view, request)


@api_view(methods=("PUT", "DELETE"), roles=EDITOR_ROLES)
def faq_detail(request, pk):
    return _crud(Faq, f.FaqApiForm, faq_view, request, pk)


@api_view(methods=("POST",), roles=EDITOR_ROLES)
def testimonial_create(request):
    return _crud(Testimonial, f.TestimonialApiForm, testimonial_view, request)


@api_view(methods=("PUT", "DELETE"), roles=EDITOR_ROLES)
def testimonial_detail(request, pk):
    return _crud(Testimonial, f.TestimonialApiForm, testimonial_view, request, pk)


# --- Journal posts (post + translations in one transaction) -----------------------------------------
def _validate_post(body):
    errors = []
    slug = str(body.get("slug", ""))
    if not re.fullmatch(r"[a-z0-9-]{1,120}", slug):
        errors.append({"field": "slug", "message": "Use lowercase letters, digits and dashes"})
    if body.get("category") not in PostCategory.values:
        errors.append({"field": "category", "message": f"One of {', '.join(PostCategory.values)}"})
    published = body.get("publishedAt")
    published_at = parse_datetime(str(published)) if published else None
    if published and published_at is None and parse_date(str(published)):
        published_at = timezone.make_aware(parse_datetime(f"{published}T09:00:00"))
    if published_at is None:
        errors.append({"field": "publishedAt", "message": "ISO date required"})
    translations = body.get("translations") or []
    if not isinstance(translations, list) or not any(isinstance(t, dict) and t.get("locale") == "en" for t in translations):
        errors.append({"field": "translations", "message": "An English translation is required"})
    else:
        for i, t in enumerate(translations):
            if t.get("locale") not in settings.CONTENT_LOCALES or len(str(t.get("title", ""))) < 5 or len(str(t.get("excerpt", ""))) < 10 or not t.get("sections"):
                errors.append({"field": f"translations.{i}", "message": "locale, title (5+), excerpt (10+) and sections are required"})
    if errors:
        raise ApiError(422, "Validation failed", errors)
    if published_at and timezone.is_naive(published_at):
        published_at = timezone.make_aware(published_at)
    return slug, published_at, translations


def _save_post(body, existing=None):
    slug, published_at, translations = _validate_post(body)
    author = None
    if body.get("authorSlug"):
        author = Doctor.objects.filter(slug=body["authorSlug"]).first()
        if author is None:
            raise ApiError(400, "Unknown author")
    fields = {
        "slug": slug,
        "category": body["category"],
        "theme": str(body.get("theme", "turquoise"))[:20],
        "icon": str(body.get("icon", "sparkle"))[:20],
        "read_time": int(body.get("readTime", 5)),
        "is_featured": bool(body.get("isFeatured", False)),
        "is_published": bool(body.get("isPublished", True)),
        "published_at": published_at,
        "author": author,
    }
    with transaction.atomic():
        if existing is None:
            if BlogPost.objects.filter(slug=slug).exists():
                raise ApiError(409, "A record with these details already exists")
            post = BlogPost.objects.create(**fields)
        else:
            for key, value in fields.items():
                setattr(existing, key, value)
            existing.save()
            post = existing
        post.translations.all().delete()
        for t in translations:
            post.translations.create(
                locale=t["locale"],
                title=t["title"],
                excerpt=t["excerpt"],
                sections=t["sections"],
                faqs=t.get("faqs"),
                meta_title=t.get("metaTitle", ""),
                meta_description=t.get("metaDescription", ""),
            )
    return {"id": post.pk, "slug": post.slug, "translations": [t["locale"] for t in translations]}


@api_view(methods=("POST",), roles=EDITOR_ROLES)
def post_create(request):
    return created(_save_post(json_body(request)))


@api_view(methods=("PUT", "DELETE"), roles=EDITOR_ROLES)
def post_detail(request, slug):
    post = get_object_or_404(BlogPost, slug=slug)
    if request.method == "DELETE":
        post.delete()
        return no_content()
    return ok(_save_post(json_body(request), existing=post))


@api_view(methods=("POST",), roles=EDITOR_ROLES)
def upload(request):
    file = request.FILES.get("file")
    if file is None:
        raise ApiError(400, "No file uploaded")
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise ApiError(400, "Only JPEG, PNG, WebP, GIF or SVG images are allowed")
    if file.size > settings.UPLOAD_MAX_MB * 1024 * 1024:
        raise ApiError(400, f"File is larger than {settings.UPLOAD_MAX_MB} MB")
    media = Media.objects.create(
        file=file, file_name=file.name[:255], mime_type=file.content_type, size=file.size, alt=request.POST.get("alt", "")[:255], uploaded_by=request.api_user
    )
    return created({"id": media.pk, "url": request.build_absolute_uri(media.file.url), "fileName": media.file_name, "mimeType": media.mime_type, "size": media.size})

