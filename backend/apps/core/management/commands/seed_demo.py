"""Loads the website content and realistic demo data into PostgreSQL.

    python manage.py seed_demo            # content + demo accounts + demo bookings (idempotent)
    python manage.py seed_demo --fresh    # also rebuilds the demo bookings, reviews and messages

Content comes from seed_data/site_content.json, exported from the React site's own content files
(node scripts/export_frontend_content.mjs), so the website and the database stay identical.
"""
import json
import os
import random
from datetime import datetime, time, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.appointments.models import Appointment, AppointmentStatus, Lead
from apps.clinic.models import GalleryCase, Package, Service
from apps.core.models import SiteSetting
from apps.doctors.models import Doctor, Review, Specialty, WorkingHour
from apps.doctors.scheduling import free_slots
from apps.journal.models import BlogPost, Faq, Testimonial

User = get_user_model()
CONTENT_FILE = Path(settings.BASE_DIR) / "seed_data" / "site_content.json"

SPECIALTIES = [
    ("hair-transplant", "Hair transplant surgery", "FUE, Sapphire FUE and DHI procedures"),
    ("dermatology", "Dermatology & trichology", "Diagnosis of hair and scalp conditions"),
    ("female-hair-loss", "Female hair loss", "Unshaven techniques and medical plans for women"),
    ("facial-hair", "Beard & eyebrow design", "Facial hair restoration"),
    ("regenerative", "PRP & mesotherapy", "Non-surgical hair treatments"),
    ("patient-care", "International patient care", "Travel, interpreter and aftercare coordination"),
]

# slug → (title, specialties, services, weekly blocks [(weekdays, start, end, slot minutes)], bookable)
DOCTOR_SETUP = {
    "selin-aras": ("Dr.", ["dermatology", "hair-transplant"], ["sapphire-fue", "dhi-hair-transplant", "womens-hair-transplant"],
                   [((0, 1, 2, 3, 4), "09:00", "13:00", 30), ((0, 1, 2, 3, 4), "14:00", "17:00", 30)], True),
    "kerem-yalcin": ("Dr.", ["hair-transplant", "facial-hair"], ["sapphire-fue", "dhi-hair-transplant", "beard-transplant", "eyebrow-transplant"],
                     [((0, 1, 3, 5), "10:00", "16:00", 45)], True),
    "leyla-demir": ("Dr.", ["female-hair-loss", "regenerative"], ["womens-hair-transplant", "prp-therapy", "hair-mesotherapy"],
                    [((1, 2, 3, 4, 5), "11:00", "18:00", 30)], True),
    "ayse-korkmaz": ("", ["patient-care"], [], [], False),
}

STAFF = [
    ("admin@nuvela-clinic.example", "Clinic Admin", "ADMIN", "+905320000001"),
    ("editor@nuvela-clinic.example", "Deniz Editor", "EDITOR", "+905320000002"),
    ("reception@nuvela-clinic.example", "Elif Reception", "RECEPTIONIST", "+905320000003"),
]

PATIENTS = [
    ("james.walker@example.com", "James Walker", "+447700900101", "en"),
    ("markus.hoffmann@example.com", "Markus Hoffmann", "+491701234567", "en"),
    ("omar.alharbi@example.com", "Omar Al-Harbi", "+966501234567", "ar"),
    ("sophie.devries@example.com", "Sophie de Vries", "+31612345678", "en"),
    ("emre.kaya@example.com", "Emre Kaya", "+905321112233", "tr"),
    ("lina.mansour@example.com", "Lina Mansour", "+971501234567", "ar"),
]

REVIEW_TEXTS = [
    (5, "Very clear explanation of my options and an honest graft estimate. No pressure at all."),
    (5, "The doctor took time to design my hairline with me. Highly recommended."),
    (4, "Great consultation; I waited about 15 minutes, otherwise perfect."),
    (5, "Friendly, professional and spoke my language. I felt in safe hands."),
    (4, "Helpful follow-up plan with PRP sessions. Clinic is easy to reach."),
]


def tr_rows(locales, pick):
    """[(locale, copy)] for every locale that has the item."""
    rows = []
    for locale, bundle in locales.items():
        copy = pick(bundle)
        if copy:
            rows.append((locale, copy))
    return rows


class Command(BaseCommand):
    help = "Seed site content (EN/TR/AR), doctors, demo accounts and demo appointments."

    def add_arguments(self, parser):
        parser.add_argument("--fresh", action="store_true", help="Rebuild demo appointments, reviews and messages.")
        parser.add_argument("--no-demo", action="store_true", help="Only load content (no demo users or bookings).")

    def handle(self, *args, fresh=False, no_demo=False, **options):
        content = json.loads(CONTENT_FILE.read_text(encoding="utf-8"))
        self.locales = content["locales"]
        self.rng = random.Random(2026)
        self.password = os.environ.get("SEED_DEMO_PASSWORD", "Nuvela!2026")
        with transaction.atomic():
            SiteSetting.objects.update_or_create(pk=1, defaults={"data": content["site"]})
            self.seed_services(content["services"])
            self.seed_cases(content["cases"])
            self.seed_doctors(content["doctors"])
            self.seed_packages(content["packages"])
            self.seed_posts(content["posts"])
            self.seed_faqs_and_testimonials(content["testimonials"])
            if not no_demo:
                self.seed_accounts()
        if not no_demo:
            self.seed_bookings(fresh)
        self.report()

    # --- Content ------------------------------------------------------------------------------
    def seed_services(self, services):
        for index, s in enumerate(services):
            service, _ = Service.objects.update_or_create(
                slug=s["slug"],
                defaults={
                    "category": s["category"],
                    "icon": s["icon"],
                    "art": s["art"],
                    "sort_order": index,
                    "is_featured": bool(s.get("featured")),
                    "is_popular": bool(s.get("popular")),
                    "price_from": s["priceFrom"],
                    "price_unit": s.get("priceUnit") or "",
                    "duration_minutes": 20 if s["category"] == "treatment" else 30,
                    "facts": s["facts"],
                },
            )
            for locale, t in tr_rows(self.locales, lambda b, slug=s["slug"]: b["services"].get(slug)):
                service.translations.update_or_create(
                    locale=locale,
                    defaults={
                        "title": t["title"],
                        "short_title": t["shortTitle"],
                        "tagline": t["tagline"],
                        "summary": t["summary"],
                        "intro": t["intro"],
                        "sections": t["sections"],
                        "benefits": t["benefits"],
                        "candidates": t["candidates"],
                        "steps": t["steps"],
                        "faqs": t["faqs"],
                        "meta_title": t["metaTitle"],
                        "meta_description": t["metaDescription"],
                    },
                )

    def seed_cases(self, cases):
        services = {s.slug: s for s in Service.objects.all()}
        for index, c in enumerate(cases):
            case, _ = GalleryCase.objects.update_or_create(
                slug=c["slug"],
                defaults={
                    "service": services[c["service"]],
                    "art": c["art"],
                    "grafts": c["grafts"],
                    "age": c.get("age"),
                    "gender": c.get("gender") or "",
                    "country": c.get("country") or "",
                    "months_after": c["months"],
                    "severity": c["severity"],
                    "seed": c["seed"],
                    "is_featured": bool(c.get("featured")),
                    "sort_order": index,
                },
            )
            for locale, t in tr_rows(self.locales, lambda b, slug=c["slug"]: b["cases"].get(slug)):
                case.translations.update_or_create(locale=locale, defaults={"highlight": t["highlight"], "tags": t["tags"]})

    def seed_doctors(self, doctors):
        specialties = {}
        for index, (slug, name, description) in enumerate(SPECIALTIES):
            specialties[slug], _ = Specialty.objects.update_or_create(slug=slug, defaults={"name": name, "description": description, "sort_order": index})
        services = {s.slug: s for s in Service.objects.all()}
        for index, d in enumerate(doctors):
            title, spec_slugs, service_slugs, blocks, bookable = DOCTOR_SETUP.get(d["slug"], ("", [], [], [], False))
            doctor, _ = Doctor.objects.update_or_create(
                slug=d["slug"],
                defaults={
                    "name": d["name"],
                    "initials": d["initials"],
                    "title": title,
                    "years_experience": d["years"],
                    "languages": d["languages"],
                    "hue": d["hue"],
                    "accepts_appointments": bookable,
                    "sort_order": index,
                },
            )
            doctor.specialties.set([specialties[s] for s in spec_slugs])
            doctor.services.set([services[s] for s in service_slugs])
            for locale, t in tr_rows(self.locales, lambda b, slug=d["slug"]: b["doctors"].get(slug)):
                doctor.translations.update_or_create(locale=locale, defaults={"role": t["role"], "bio": t["bio"], "specialties": t["specialties"]})
            if not doctor.working_hours.exists():
                for weekdays, start, end, minutes in blocks:
                    for weekday in weekdays:
                        WorkingHour.objects.create(doctor=doctor, weekday=weekday, start_time=start, end_time=end, slot_minutes=minutes)

    def seed_packages(self, packages):
        services = {s.slug: s for s in Service.objects.all()}
        for index, p in enumerate(packages):
            package, _ = Package.objects.update_or_create(
                slug=p["slug"],
                defaults={"price_from": p["priceFrom"], "technique": services.get(p["technique"]), "includes": p["includes"], "is_popular": p["popular"], "sort_order": index},
            )
            for locale, bundle in self.locales.items():
                package.translations.update_or_create(
                    locale=locale, defaults={"name": bundle["packages"]["names"][p["slug"]], "tagline": bundle["packages"]["taglines"][p["slug"]]}
                )

    def seed_posts(self, posts):
        authors = {d.slug: d for d in Doctor.objects.all()}
        tz = timezone.get_current_timezone()
        for p in posts:
            published = datetime.combine(datetime.fromisoformat(p["publishedAt"]).date(), time(9, 0), tzinfo=tz)
            post, _ = BlogPost.objects.update_or_create(
                slug=p["slug"],
                defaults={
                    "category": p["category"],
                    "theme": p["theme"],
                    "icon": p["icon"],
                    "read_time": p["readTime"],
                    "is_featured": bool(p.get("featured")),
                    "published_at": published,
                    "author": authors.get(p.get("author")),
                },
            )
            for locale, t in tr_rows(self.locales, lambda b, slug=p["slug"]: b["blog"].get(slug)):
                post.translations.update_or_create(locale=locale, defaults={"title": t["title"], "excerpt": t["excerpt"], "sections": t["sections"], "faqs": t.get("faqs")})

    def seed_faqs_and_testimonials(self, testimonials):
        # One row per locale, so these are replaced as a whole.
        Faq.objects.all().delete()
        Testimonial.objects.all().delete()
        for locale, bundle in self.locales.items():
            Faq.objects.bulk_create(
                Faq(locale=locale, category=f["category"], question=f["q"], answer=f["a"], sort_order=i) for i, f in enumerate(bundle["faqs"])
            )
            Testimonial.objects.bulk_create(
                Testimonial(
                    locale=locale,
                    patient_name=t["name"],
                    country=t["country"],
                    rating=t["rating"],
                    service_slug=t["service"],
                    content=bundle["testimonials"][t["id"]],
                    sort_order=i,
                )
                for i, t in enumerate(testimonials)
            )

    # --- Demo accounts ---------------------------------------------------------------------------
    def _account(self, email, full_name, role, phone, locale="en"):
        user = User.objects.filter(email=email).first() or User(email=email)
        user.full_name, user.role, user.phone, user.locale = full_name, role, phone, locale
        user.provider = "PASSWORD"
        user.is_active = True
        user.email_verified_at = user.email_verified_at or timezone.now()
        user.phone_verified_at = user.phone_verified_at or timezone.now()
        user.is_superuser = role == "ADMIN"
        user.set_password(self.password)
        user.save()
        return user

    def seed_accounts(self):
        for email, name, role, phone in STAFF:
            self._account(email, name, role, phone)
        for doctor in Doctor.objects.filter(accepts_appointments=True):
            user = self._account(f"{doctor.slug}@nuvela-clinic.example", doctor.name, "DOCTOR", None)
            if doctor.user_id != user.pk:
                doctor.user = user
                doctor.save(update_fields=["user"])
        self.patients = [self._account(email, name, "PATIENT", phone, locale) for email, name, phone, locale in PATIENTS]

    # --- Demo bookings ---------------------------------------------------------------------------
    def seed_bookings(self, fresh):
        if fresh:
            Review.objects.filter(patient__in=self.patients).delete()
            Appointment.objects.filter(source__startswith="seed").delete()
            Lead.objects.filter(email__endswith="@example.com").delete()
        if Appointment.objects.filter(source__startswith="seed").exists():
            return
        tz = timezone.get_current_timezone()
        today = timezone.localdate()
        doctors = list(Doctor.objects.bookable().prefetch_related("services", "working_hours"))
        rng = self.rng

        def create(patient, doctor, start, minutes, status, source="seed"):
            service = rng.choice(list(doctor.services.all())) if doctor.services.exists() else None
            return Appointment.objects.create_with_reference(
                patient=patient,
                doctor=doctor,
                service=service,
                starts_at=start,
                ends_at=start + timedelta(minutes=minutes),
                status=status,
                full_name=patient.full_name,
                phone=patient.phone or "",
                email=patient.email or "",
                contact_channel=rng.choice(["WHATSAPP", "PHONE", "EMAIL"]),
                locale=patient.locale,
                source=source,
                confirmation_sent_at=start - timedelta(days=3),
            )

        # Past visits (completed, a few canceled) on the doctors' real working days.
        review_texts = iter(REVIEW_TEXTS * 3)
        for days_back in range(3, 40, 3):
            day = today - timedelta(days=days_back)
            for doctor in doctors:
                blocks = list(doctor.working_hours.filter(weekday=day.weekday()))
                if not blocks or rng.random() < 0.35:
                    continue
                block = blocks[0]
                start = datetime.combine(day, block.start_time, tzinfo=tz) + timedelta(minutes=block.slot_minutes * rng.randint(0, 3))
                patient = rng.choice(self.patients)
                status = AppointmentStatus.CANCELED if rng.random() < 0.15 else AppointmentStatus.COMPLETED
                visit = create(patient, doctor, start, block.slot_minutes, status)
                if status == AppointmentStatus.COMPLETED and rng.random() < 0.7:
                    rating, text = next(review_texts)
                    review = Review.objects.create(doctor=doctor, patient=patient, appointment=visit, rating=rating, comment=text)
                    Review.objects.filter(pk=review.pk).update(created_at=start + timedelta(days=1))

        # Upcoming visits in real free slots (confirmed).
        for patient in self.patients:
            doctor = rng.choice(doctors)
            for offset in range(1, 15):
                slots = free_slots(doctor, today + timedelta(days=offset))
                if slots:
                    slot = rng.choice(slots)
                    create(patient, doctor, slot.start, int((slot.end - slot.start).total_seconds() // 60), AppointmentStatus.CONFIRMED)
                    break

        # Consultation requests from the website wizard (no doctor yet).
        for name, phone, country, slug, status in [
            ("Daniel Kelly", "+353851234567", "IE", "sapphire-fue", AppointmentStatus.PENDING),
            ("Fatima Rahman", "+447700900222", "GB", "womens-hair-transplant", AppointmentStatus.PENDING),
            ("Youssef Benali", "+33612345678", "FR", "beard-transplant", AppointmentStatus.CONFIRMED),
        ]:
            Appointment.objects.create_with_reference(
                full_name=name,
                phone=phone,
                email=f"{name.split()[0].lower()}@example.com",
                country=country,
                service=Service.objects.get(slug=slug),
                preferred_date=today + timedelta(days=rng.randint(20, 60)),
                companions=rng.randint(0, 2),
                airport=rng.choice(["IST", "SAW"]),
                concern="hairline",
                hair_loss_duration="3-5",
                previous_transplant=False,
                status=status,
                source="seed-website-wizard",
            )

        for name, email, subject, message in [
            ("Anna Schmidt", "anna.schmidt@example.com", "pricing", "Is the Comfort package available in March for two people?"),
            ("Ali Hassan", "ali.hassan@example.com", "travel", "Can you arrange a transfer from Sabiha Gökçen airport at night?"),
            ("Tom Becker", "tom.becker@example.com", "consultation", "I had FUE five years ago. Can I do a second session?"),
        ]:
            Lead.objects.create_with_reference(full_name=name, email=email, subject=subject, message=message)

    def report(self):
        rows = [
            ("services (+ translations)", Service.objects.count()),
            ("gallery cases", GalleryCase.objects.count()),
            ("doctors / specialties", f"{Doctor.objects.count()} / {Specialty.objects.count()}"),
            ("working-hour blocks", WorkingHour.objects.count()),
            ("packages", Package.objects.count()),
            ("journal posts", BlogPost.objects.count()),
            ("FAQ rows / testimonials", f"{Faq.objects.count()} / {Testimonial.objects.count()}"),
            ("users", User.objects.count()),
            ("appointments", Appointment.objects.count()),
            ("reviews", Review.objects.count()),
            ("contact messages", Lead.objects.count()),
        ]
        self.stdout.write(self.style.SUCCESS("Seed complete:"))
        for label, value in rows:
            self.stdout.write(f"  {label:<28} {value}")
