"""Model → JSON (camelCase keys, same shapes as the original Express API)."""


def iso(value):
    return value.isoformat() if value else None


def _copy(translation, fields):
    if translation is None:
        return {"locale": "en"}
    data = {camel: getattr(translation, attr) for camel, attr in fields.items()}
    data["locale"] = translation.locale
    return data


SERVICE_CARD = {"title": "title", "shortTitle": "short_title", "tagline": "tagline", "summary": "summary", "metaTitle": "meta_title", "metaDescription": "meta_description"}
SERVICE_BODY = {"intro": "intro", "sections": "sections", "benefits": "benefits", "candidates": "candidates", "steps": "steps", "faqs": "faqs"}


def service_card(s, locale):
    return {
        "id": s.pk,
        "slug": s.slug,
        "category": s.category,
        "icon": s.icon,
        "art": s.art,
        "sortOrder": s.sort_order,
        "isFeatured": s.is_featured,
        "isPopular": s.is_popular,
        "priceFrom": s.price_from,
        "priceUnit": s.price_unit or None,
        "currency": s.currency,
        "facts": s.facts,
        **_copy(s.tr(locale), SERVICE_CARD),
    }


def service_detail(s, locale, cases=()):
    return {**service_card(s, locale), **_copy(s.tr(locale), SERVICE_BODY), "cases": [case_view(c, locale) for c in cases]}


def case_view(c, locale, with_service=True):
    data = {
        "id": c.pk,
        "slug": c.slug,
        "art": c.art,
        "grafts": c.grafts,
        "age": c.age,
        "gender": c.gender or None,
        "country": c.country or None,
        "monthsAfter": c.months_after,
        "severity": c.severity,
        "seed": c.seed,
        "isFeatured": c.is_featured,
        "sortOrder": c.sort_order,
        **_copy(c.tr(locale), {"highlight": "highlight", "tags": "tags"}),
    }
    if with_service:
        data["service"] = {"slug": c.service.slug, "category": c.service.category, "icon": c.service.icon}
    return data


def doctor_view(d, locale, detail=False):
    t = d.tr(locale)
    data = {
        "id": d.pk,
        "slug": d.slug,
        "name": d.name,
        "initials": d.initials,
        "years": d.years_experience,
        "languages": d.languages,
        "hue": d.hue,
        "sortOrder": d.sort_order,
        "role": t.role if t else "",
        "bio": t.bio if t else "",
        "specialties": t.specialties if t else [],
        "acceptsAppointments": d.accepts_appointments,
        "locale": t.locale if t else "en",
    }
    if hasattr(d, "rating_avg"):
        data["rating"] = {"average": round(d.rating_avg, 2) if d.rating_avg else None, "count": d.rating_count}
    if detail:
        data.update(
            specialtyTags=[{"slug": s.slug, "name": s.name} for s in d.specialties.all()],
            services=[s.slug for s in d.services.all()],
            consultationFee=d.consultation_fee,
            workingHours=[
                {"weekday": w.weekday, "day": w.get_weekday_display(), "start": w.start_time.strftime("%H:%M"), "end": w.end_time.strftime("%H:%M"), "slotMinutes": w.slot_minutes}
                for w in d.working_hours.all()
                if w.is_active
            ],
        )
    return data


POST_CARD = {"title": "title", "excerpt": "excerpt"}


def post_card(p, locale):
    data = {
        "id": p.pk,
        "slug": p.slug,
        "category": p.category,
        "theme": p.theme,
        "icon": p.icon,
        "readTime": p.read_time,
        "isFeatured": p.is_featured,
        "publishedAt": iso(p.published_at),
        **_copy(p.tr(locale), POST_CARD),
    }
    data["author"] = doctor_view(p.author, locale) if p.author_id and p.author else None
    return data


def post_detail(p, locale, related=()):
    t = p.tr(locale)
    return {
        **post_card(p, locale),
        "sections": t.sections if t else [],
        "faqs": t.faqs if t else None,
        "metaTitle": (t.meta_title or None) if t else None,
        "metaDescription": (t.meta_description or None) if t else None,
        "related": [{k: v for k, v in post_card(r, locale).items() if k != "author"} for r in related],
    }


def faq_view(f):
    return {"id": f.pk, "locale": f.locale, "category": f.category, "question": f.question, "answer": f.answer, "sortOrder": f.sort_order, "isActive": f.is_active}


def testimonial_view(t):
    return {
        "id": t.pk,
        "locale": t.locale,
        "patientName": t.patient_name,
        "country": t.country or None,
        "rating": t.rating,
        "serviceSlug": t.service_slug or None,
        "content": t.content,
        "isPublished": t.is_published,
        "sortOrder": t.sort_order,
    }


def package_view(p, locale):
    return {
        "id": p.pk,
        "slug": p.slug,
        "priceFrom": p.price_from,
        "currency": p.currency,
        "technique": p.technique.slug if p.technique_id else None,
        "includes": p.includes,
        "isPopular": p.is_popular,
        "sortOrder": p.sort_order,
        **_copy(p.tr(locale), {"name": "name", "tagline": "tagline"}),
    }


def user_view(u, admin=False):
    data = {
        "id": str(u.pk),
        "phone": u.phone,
        "email": u.email,
        "fullName": u.full_name or None,
        "avatarUrl": u.avatar_url or None,
        "role": u.role,
        "locale": u.locale,
        "emailVerified": u.email_verified,
        "phoneVerified": u.phone_verified,
        "createdAt": iso(u.date_joined),
    }
    if admin:
        data.update(isActive=u.is_active, provider=u.provider)
    return data


def appointment_view(a, staff=False):
    data = {
        "id": str(a.pk),
        "reference": a.reference,
        "status": a.status,
        "serviceSlug": a.service.slug if a.service_id and a.service else None,
        "doctorSlug": a.doctor.slug if a.doctor_id and a.doctor else None,
        "doctorName": a.doctor.name if a.doctor_id and a.doctor else None,
        "startsAt": iso(a.starts_at),
        "endsAt": iso(a.ends_at),
        "fullName": a.full_name,
        "phone": a.phone,
        "email": a.email or None,
        "country": a.country or None,
        "contactChannel": a.contact_channel,
        "preferredDate": iso(a.preferred_date),
        "companions": a.companions,
        "airport": a.airport or None,
        "concern": a.concern or None,
        "hairLossDuration": a.hair_loss_duration or None,
        "previousTransplant": a.previous_transplant,
        "note": a.note or None,
        "source": a.source or None,
        "locale": a.locale,
        "createdAt": iso(a.created_at),
        "updatedAt": iso(a.updated_at),
    }
    if staff:
        data["adminNote"] = a.staff_note or None
    return data


def lead_view(lead):
    return {
        "id": str(lead.pk),
        "reference": lead.reference,
        "fullName": lead.full_name,
        "email": lead.email,
        "phone": lead.phone or None,
        "subject": lead.subject,
        "message": lead.message,
        "locale": lead.locale,
        "status": lead.status,
        "createdAt": iso(lead.created_at),
        "updatedAt": iso(lead.updated_at),
    }


def review_view(r):
    name = r.patient.full_name or "Patient" if r.patient_id else "Patient"
    return {"id": r.pk, "rating": r.rating, "comment": r.comment, "patient": name.split(" ")[0], "createdAt": iso(r.created_at)}
