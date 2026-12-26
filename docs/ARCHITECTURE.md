# Architecture

## Overview

```
Browser ──► GitHub Pages (static React build)
              │
              │  VITE_API_URL set?  no ─► demo mode (localStorage)
              │                     yes
              ▼
           Django (/api/v1 JSON + patient portal templates) ──► PostgreSQL
```

The frontend is fully usable on its own. All content is bundled at build time, and the
service layer (`frontend/src/services/clinicService.js`) switches between the real API and a
browser-only demo store depending on `VITE_API_URL`.

## Frontend

### Routing and languages

- Every page lives under a language prefix: `/:lang/...` with `lang ∈ {en, tr, ar}`.
- `/` redirects to the visitor's saved or browser language. A path without a prefix
  (`/services`) is redirected to the same path with a prefix.
- `LocaleLayout` validates the prefix, wraps the tree in `I18nProvider` and renders the header,
  footer, floating contact dock, booking modal and toasts.
- `index.html` sets `lang`/`dir` before the first paint so Arabic never flashes left-to-right.
- On GitHub Pages, `404.html` is a copy of `index.html`, so deep links such as
  `/tr/services/dhi-hair-transplant` load the app, which then routes client-side.

### Content model

| Layer | Location | Contains |
|---|---|---|
| Shared data | `src/content/shared/*.js` | slugs, prices, facts, categories, case parameters, team, packages |
| Localized copy | `src/locales/<lang>/*.js` | UI strings, treatment pages, journal posts, FAQ, reviews, page copy |
| Merge | `src/content/index.js` | joins both by slug, falls back to English for anything missing |

English is bundled with the main chunk because it is also the fallback; Turkish and Arabic are
separate chunks loaded on demand. `t("path.to.key", { vars })` resolves UI strings with the same
fallback.

### UI system

- Design tokens in `styles/tokens.css` (turquoise / gold palette, radii, shadows, type scale).
- CSS logical properties (`margin-inline-start`, `inset-inline-end`, …) so one stylesheet works for
  LTR and RTL. Directional icons are mirrored automatically in RTL.
- Framer Motion variants in `config/motion.js` (reveal, stagger, float, modal, page transition).
- `ScalpArt` draws before/after visuals in SVG from a seed, a severity level and a variant
  (scalp, female part line, beard, eyebrow). Strands are merged into one `<path>` per layer to keep
  the DOM small.

### SEO

`<Seo>` uses React 19's built-in head hoisting for `<title>`, meta tags, canonical and
`hreflang` links, and emits JSON-LD. `scripts/postbuild.mjs` writes a sitemap with alternates for
every page in every language.

## Backend (Django 5.2)

### Request flow

```
URL (config/urls.py → apps/<app>/urls.py)
  → middleware: security, sessions, CSRF, auth, ContentLanguageMiddleware (lang cookie), RequestLogMiddleware
  → view (class-based: ListView / DetailView / FormView / View; API: function views with @api_view)
  → form (validation) → service function (business rules, e-mail/SMS, logging)
  → model manager / queryset (ORM) → PostgreSQL
  → template (base.html + partials) or JSON { status, data, meta }
```

### Apps

| App | Main views | Managers / querysets |
|---|---|---|
| `accounts` | RegisterView, LoginView (remember me), PhoneLoginView + PhoneLoginVerifyView (SMS code), VerifyEmailView, VerifyPhoneView, ProfileView, PasswordChangeView | `UserManager` (create by e-mail/phone, `patients()`, `doctors()`, `clinic_staff()`, `verified()`, `search()`), `OtpCodeManager` (`issue()` with throttling, `latest_usable()`), `RefreshTokenManager` (`issue()`, `rotate()`, `revoke_all()`) |
| `clinic` | ServiceListView, ServiceDetailView, GalleryView | `ServiceQuerySet` (`active()`, `featured()`, `in_category()`), `GalleryCaseQuerySet`, `PackageQuerySet`; all extend `TranslatableQuerySet.with_translations(locale)` |
| `doctors` | DoctorListView (search + pagination + session), DoctorDetailView (calendar, reviews, map), DoctorSlotsView (AJAX JSON), ReviewCreateView | `DoctorQuerySet` (`bookable()`, `search(q, specialty)`, `with_rating()`), `WorkingHourQuerySet.for_date()`, `ReviewQuerySet` (`published()`, `summary()`) |
| `appointments` | BookAppointmentView, AppointmentDetailView, CancelAppointmentView, ConsultationRequestView, ContactView | `AppointmentManager` (`create_with_reference()`, `upcoming()`, `for_patient()`, `for_doctor()`, `on_day()`, `due_for_reminder()`, `status_counts()`), `LeadManager` |
| `journal` | PostListView, PostDetailView, FaqView | `BlogPostQuerySet` (`published()`, `search()`), `FaqQuerySet` / `TestimonialQuerySet` (`for_locale()` with English fallback) |
| `dashboard` | Patient, Doctor (+ schedule formset, profile, patient info), Staff (filters, stats), Leads, Users, Editor, AppointmentStatusView / LeadStatusView / ReviewToggleView (AJAX) | – |
| `api` | content, auth, bookings, admin modules | – |

Managers keep query rules in one place: the slot calculator, the dashboards, the reminder command and the API all use the same `upcoming()` / `due_for_reminder()` / `bookable()` definitions.

### Online appointments

- Doctors define weekly `WorkingHour` blocks (weekday, start, end, slot length) and `DayOff` dates.
- `doctors/scheduling.py` computes free slots: working hours − days off − active appointments − times less than 60 minutes away; the booking window is 60 days.
- `appointments/services.book_visit()` locks the doctor row (`select_for_update`), re-checks the slot and creates the appointment; a partial unique index on `(doctor, starts_at)` for non-canceled rows is the final guard against double booking.
- Status flow: `PENDING → CONFIRMED → COMPLETED`, `PENDING/CONFIRMED → CANCELED`. Patients may cancel until 12 hours before; staff and the doctor at any time.
- Confirmation, cancellation and a 24-hour reminder (`send_appointment_reminders`) go out by e-mail and SMS.

### Sessions, cookies and logging

- Sessions are stored in PostgreSQL (`django_session`, cookie `nuvela_sid`, HttpOnly, SameSite=Lax, Secure in production). "Keep me signed in" sets a 14-day expiry, otherwise the session ends with the browser.
- The session remembers the last doctor search, the recently viewed doctors and the SMS sign-in step.
- `nuvela_lang` cookie stores the content language chosen with `?lang=` (the API ignores it and stays stateless).
- Log files in `backend/logs/`: `nuvela.log` (all apps), `requests.log` (one line per request), `security.log` (sign-ins, failures, denied access, rate limits), `sms.log`, `errors.log`.

### Roles and permissions

Each role is a Django `Group` with model and custom permissions (`apps/accounts/roles.py`, synced after `migrate`).

| Role | Access |
|---|---|
| ADMIN | everything, users and roles (`accounts.manage_users`), Django admin |
| EDITOR | content models, review moderation (`doctors.moderate_reviews`), Django admin |
| RECEPTIONIST | all appointments (`appointments.manage_appointments`), patient info, clinic stats, contact messages |
| DOCTOR | own schedule and profile (`doctors.manage_own_schedule`), own appointments and their patients |
| PATIENT | book (`appointments.add_appointment`), review (`doctors.add_review`), own appointments |

### API authentication

The React frontend uses `/api/v1` with a 15-minute JWT access token and a 30-day refresh token stored hashed, single-use and rotated on every refresh. SMS codes are stored as HMAC, expire after 5 minutes, allow 5 attempts and at most 3 codes per number per 10 minutes, plus IP rate limits.
