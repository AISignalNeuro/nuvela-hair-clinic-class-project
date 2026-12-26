"""Public, read-only content endpoints. All accept ?lang=en|tr|ar (or Accept-Language)."""
from datetime import date

from django.db import connection
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.clinic.models import GalleryCase, Package, Service
from apps.core.models import SiteSetting
from apps.doctors.models import Doctor
from apps.doctors.scheduling import free_slots
from apps.journal.models import BlogPost, Faq, Testimonial

from .. import serializers as s
from ..http import ApiError, api_view, ok, page_params, paginate_queryset

CACHE = 60


def health(request):
    database = "ok"
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:  # noqa: BLE001
        database = "unavailable"
    healthy = database == "ok"
    return JsonResponse(
        {"status": "ok" if healthy else "degraded", "framework": "django", "database": database, "time": timezone.now().isoformat()},
        status=200 if healthy else 503,
    )


def _flag(request, name):
    value = request.GET.get(name)
    return None if value not in {"true", "false"} else value == "true"


@api_view(cache_seconds=CACHE)
def services(request):
    qs = Service.objects.active().in_category(request.GET.get("category")).with_translations(request.content_locale)
    if _flag(request, "featured") is not None:
        qs = qs.filter(is_featured=_flag(request, "featured"))
    return ok([s.service_card(x, request.content_locale) for x in qs])


@api_view(cache_seconds=CACHE)
def service_detail(request, slug):
    locale = request.content_locale
    service = get_object_or_404(Service.objects.active().with_translations(locale), slug=slug)
    cases = GalleryCase.objects.published().filter(service=service).select_related("service").with_translations(locale)[:3]
    return ok(s.service_detail(service, locale, cases))


@api_view(cache_seconds=CACHE)
def cases(request):
    locale = request.content_locale
    qs = (
        GalleryCase.objects.published()
        .in_category(request.GET.get("category"))
        .for_service(request.GET.get("service"))
        .select_related("service")
        .with_translations(locale)
    )
    if _flag(request, "featured") is not None:
        qs = qs.filter(is_featured=_flag(request, "featured"))
    query = request.GET.get("q", "").strip()[:80]
    if query:
        qs = qs.filter(translations__locale=locale, translations__highlight__icontains=query).distinct()
    page, limit = page_params(request, 12)
    items, meta = paginate_queryset(qs, page, limit)
    return ok([s.case_view(c, locale) for c in items], meta)


@api_view(cache_seconds=CACHE)
def case_detail(request, slug):
    locale = request.content_locale
    item = get_object_or_404(GalleryCase.objects.published().select_related("service").with_translations(locale), slug=slug)
    data = s.case_view(item, locale)
    data["service"] = s.service_card(Service.objects.with_translations(locale).get(pk=item.service_id), locale)
    return ok(data)


@api_view(cache_seconds=CACHE)
def posts(request):
    locale = request.content_locale
    qs = (
        BlogPost.objects.published()
        .in_category(request.GET.get("category"))
        .search(request.GET.get("q", "").strip()[:80], locale)
        .select_related("author")
        .prefetch_related("author__translations")
        .with_translations(locale)
        .order_by("-published_at")
    )
    page, limit = page_params(request, 9)
    items, meta = paginate_queryset(qs, page, limit)
    return ok([s.post_card(p, locale) for p in items], meta)


@api_view(cache_seconds=CACHE)
def post_detail(request, slug):
    locale = request.content_locale
    post = get_object_or_404(BlogPost.objects.published().select_related("author").prefetch_related("author__translations").with_translations(locale), slug=slug)
    related = BlogPost.objects.published().filter(category=post.category).exclude(pk=post.pk).with_translations(locale)[:3]
    return ok(s.post_detail(post, locale, related))


@api_view(cache_seconds=CACHE)
def blog_categories(request):
    rows = BlogPost.objects.published().order_by().values("category").annotate(count=Count("id"))
    return ok([{"slug": r["category"], "count": r["count"]} for r in rows])


@api_view(cache_seconds=CACHE)
def team(request):
    locale = request.content_locale
    return ok([s.doctor_view(d, locale) for d in Doctor.objects.active().with_translations(locale)])


@api_view(cache_seconds=CACHE)
def team_member(request, slug):
    locale = request.content_locale
    return ok(s.doctor_view(get_object_or_404(Doctor.objects.active().with_translations(locale), slug=slug), locale))


@api_view(cache_seconds=CACHE)
def faqs(request):
    qs = Faq.objects.active().for_locale(request.content_locale)
    if request.GET.get("category"):
        qs = qs.filter(category=request.GET["category"])
    return ok([s.faq_view(f) for f in qs])


@api_view(cache_seconds=CACHE)
def testimonials(request):
    return ok([s.testimonial_view(t) for t in Testimonial.objects.published().for_locale(request.content_locale)])


@api_view(cache_seconds=CACHE)
def packages(request):
    locale = request.content_locale
    return ok([s.package_view(p, locale) for p in Package.objects.active().select_related("technique").with_translations(locale)])


@api_view(cache_seconds=CACHE)
def public_settings(request):
    return ok(SiteSetting.objects.current().data)


# --- Doctors & free slots (online appointments) ---------------------------------------------------
@api_view()
def doctors(request):
    locale = request.content_locale
    qs = (
        Doctor.objects.bookable()
        .search(request.GET.get("q", "").strip()[:80], request.GET.get("specialty", ""))
        .with_rating()
        .with_translations(locale)
        .order_by("sort_order")
    )
    page, limit = page_params(request, 10)
    items, meta = paginate_queryset(qs, page, limit)
    return ok([s.doctor_view(d, locale) for d in items], meta)


@api_view()
def doctor_detail(request, slug):
    locale = request.content_locale
    doctor = get_object_or_404(
        Doctor.objects.active().with_rating().with_translations(locale).prefetch_related("specialties", "services", "working_hours"), slug=slug
    )
    return ok(s.doctor_view(doctor, locale, detail=True))


@api_view()
def doctor_slots(request, slug):
    doctor = get_object_or_404(Doctor.objects.active(), slug=slug)
    try:
        day = date.fromisoformat(request.GET.get("date", ""))
    except ValueError as error:
        raise ApiError(422, "Validation failed", [{"field": "date", "message": "Use YYYY-MM-DD"}]) from error
    return ok({"date": day.isoformat(), "slots": [slot.as_dict() for slot in free_slots(doctor, day)]})


@api_view()
def doctor_reviews(request, slug):
    doctor = get_object_or_404(Doctor.objects.active(), slug=slug)
    qs = doctor.reviews.published().select_related("patient")
    page, limit = page_params(request, 5, 20)
    items, meta = paginate_queryset(qs, page, limit)
    meta["summary"] = qs.summary()
    return ok([s.review_view(r) for r in items], meta)
