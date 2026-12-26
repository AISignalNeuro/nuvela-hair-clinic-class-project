# Nuvela Hair Clinic

A full-stack, multilingual website for a (fictional) hair transplant clinic in Istanbul, Turkey.

**Live demo:** https://aisignalneuro.github.io/nuvela-hair-clinic-class-project/

[![Backend CI](https://github.com/AISignalNeuro/nuvela-hair-clinic-class-project/actions/workflows/backend-ci.yml/badge.svg)](https://github.com/AISignalNeuro/nuvela-hair-clinic-class-project/actions/workflows/backend-ci.yml)
[![Deploy frontend to GitHub Pages](https://github.com/AISignalNeuro/nuvela-hair-clinic-class-project/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/AISignalNeuro/nuvela-hair-clinic-class-project/actions/workflows/deploy-pages.yml)

![Nuvela home page](docs/screenshots/home-hero.jpg)

**Contents:** [UI / UX & visual design](#ui--ux--visual-design) · [Backend (Django)](#backend-django) · [Database](#database) · [Features](#features) · [Project structure](#project-structure) · [Getting started](#getting-started) · [API](#api-overview) · [Deployment](#deployment)

| | |
|---|---|
| **Languages** | English, Türkçe, العربية (full RTL) |
| **Frontend** | React 19, Vite 7, React Router 7, Framer Motion |
| **Backend** | Python, Django 5.2, PostgreSQL (Django templates portal + REST API) |
| **Auth** | E-mail + password with e-mail verification, SMS code, Google; sessions (portal) and JWT + rotating refresh tokens (API) |
| **Hosting** | Frontend on GitHub Pages (static), Django via Docker (gunicorn + WhiteNoise) |

> Nuvela, its doctors, reviews, prices and contact details are fictional and exist only for this portfolio project.

---

## UI / UX & visual design

### Design goals

| Goal | How the interface answers it |
|---|---|
| **Trust before price** | Doctor-led messaging, licensing and guarantee badges, real recovery timelines, transparent package comparison and a visible demo/medical disclaimer |
| **One clear next step** | Every page ends in a single primary action (free assessment) with WhatsApp as the secondary path; a floating contact dock stays one tap away |
| **International patients** | Three languages with a native RTL layout for Arabic, localized prices, dates and country names via `Intl`, and travel-focused content (airports, hotel, interpreter) |
| **Calm, premium feel** | Deep navy + Istanbul turquoise with a warm gold accent, generous whitespace, glass panels and an illustrated skyline instead of stock photos |
| **Privacy by design** | Before/after results are SVG illustrations drawn from each case's data, so no patient photo is ever published |
| **Fast on phones** | Mobile-first layouts, code-split routes, lazy locale bundles, no image payload for illustrations |

### Design system

![Design system: palette, gradient, radii and typography](docs/design/palette.svg)

- **Tokens** live in [`frontend/src/styles/tokens.css`](frontend/src/styles/tokens.css): colors, gradients, radii (12 / 18 / 26 / 34 px), elevation and spacing.
- **Typography:** Fraunces for display headings, Plus Jakarta Sans for interface text (full Turkish support), IBM Plex Sans Arabic for RTL pages.
- **Components:** buttons (primary, gold, glass, ghost, WhatsApp), chips, badges, cards (service, case, package, journal, doctor), accordion, modal, drawer, toasts, before/after slider, breadcrumbs, language switcher.
- **Iconography:** a hand-made 24 px line icon set; directional icons mirror automatically in RTL.
- **Illustration:** an Istanbul skyline (Galata Tower, Bosphorus Bridge, mosque silhouettes), Iznik-inspired cover patterns for journal posts and the procedural scalp/beard/brow artwork.
- **Motion:** shared Framer Motion variants for scroll reveals, staggered grids, floating cards, spring modals and page transitions; `prefers-reduced-motion` turns them off.

### Screens

| Home & treatments | Treatment detail |
|---|---|
| ![Mega menu](docs/screenshots/mega-menu.jpg) | ![Treatment detail page](docs/screenshots/treatment-detail.jpg) |
| **Before / after gallery** | **Packages & comparison** |
| ![Gallery](docs/screenshots/gallery.jpg) | ![Packages](docs/screenshots/packages.jpg) |
| **Consultation wizard** | **Journal article** |
| ![Booking wizard](docs/screenshots/booking-wizard.jpg) | ![Journal article](docs/screenshots/journal-article.jpg) |
| **Arabic (RTL)** | **Turkish** |
| ![Arabic RTL home](docs/screenshots/arabic-rtl.jpg) | ![Turkish treatments page](docs/screenshots/turkish-services.jpg) |

**Mobile** (home, Arabic treatment page, case details, Turkish booking wizard, navigation drawer):

![Mobile screens](docs/screenshots/mobile-screens.jpg)

<details>
<summary>Full home page</summary>

![Full home page](docs/screenshots/home-full.jpg)

</details>

### UX details

- **Navigation:** sticky header that turns from transparent to frosted glass on scroll, a treatments mega menu grouped by category with prices, and a full-height mobile drawer with the language switcher.
- **Conversion paths:** quick booking modal (opens pre-filled with the treatment you came from), a 5-step wizard with progress, inline validation and an editable summary, plus WhatsApp deep links with a pre-written message and the booking reference.
- **Content structure:** treatment pages follow a fixed pattern (intro, how it works, benefits vs. candidates, procedure steps, FAQ) with a sticky table of contents and a sticky price card; articles add a reading-progress bar, author card and related posts.
- **Accessibility:** semantic landmarks, skip link, visible focus rings, `aria` states on menus, tabs and accordions, focus moved into and restored from dialogs, Escape to close, keyboard-operable before/after slider.
- **States:** loading, empty search results, form errors, success screens with a reference number, and a clear demo-mode notice when no backend is connected.

---

## Backend (Django)

The backend is a **Django 5.2** project on **PostgreSQL** (`backend/`). It serves two things:

1. **The patient portal** – server-rendered Django templates for online appointments: search doctors by name or specialty, see free times in a calendar, book and cancel visits, reviews, and a dedicated dashboard for every user type.
2. **REST API `/api/v1`** – JSON + JWT, with the same paths and response shapes the React website already used, so the frontend works unchanged.

### Web applications

| App | Responsibility | Models |
|---|---|---|
| `core` | Shared base models, site settings, uploads, middleware (content language cookie, request log), notifications (e-mail/SMS), template tags, `seed_demo` | `SiteSetting`, `Media` |
| `accounts` | Users and roles, registration, sign-in with password or SMS code, e-mail and phone verification, profile | `User`, `OtpCode`, `RefreshToken` |
| `clinic` | Treatments, packages, before/after gallery (EN/TR/AR) | `Service`, `Package`, `GalleryCase` + translations |
| `doctors` | Doctor profiles and specialties, weekly working hours, days off, free-slot calculation, reviews | `Doctor`, `DoctorTranslation`, `Specialty`, `WorkingHour`, `DayOff`, `Review` |
| `appointments` | Booking a free slot, consultation requests, cancellation, status changes, reminders, contact messages | `Appointment`, `Lead` |
| `journal` | Articles, FAQ, testimonials | `BlogPost` + translation, `Faq`, `Testimonial` |
| `dashboard` | Patient, doctor, receptionist/admin and editor dashboards (AJAX status updates) | – |
| `api` | REST API v1 for the React frontend (JWT access + rotating refresh tokens) | – |

### Course requirements → where they are

| Requirement | Implementation |
|---|---|
| Models, views, URLs, templates, forms | `apps/*/models.py`, `views.py`, `urls.py`, `forms.py`, `templates/` (base template + partials + 40 pages) |
| Test data | `python manage.py seed_demo` (site content in 3 languages + demo doctors, patients, bookings, reviews) |
| Managers | `UserManager`, `OtpCodeManager`, `RefreshTokenManager`, `DoctorQuerySet`, `AppointmentManager`, `ReviewQuerySet`, `TranslatableQuerySet` … (`managers.py` in each app) |
| Session & cookie management | DB sessions in PostgreSQL, "keep me signed in" (14 days vs. browser session), recently viewed doctors and last search in the session, `nuvela_lang` language cookie |
| Logging | `LOGGING` in `config/settings.py`: `logs/nuvela.log`, `requests.log` (every request), `security.log` (sign-ins, denied access), `sms.log`, `errors.log`; every app logs under `nuvela.<app>` |
| E-mail verification | Signed, expiring link (`accounts/tokens.py`); booking needs a verified e-mail or phone |
| Tests | 81 tests (`apps/*/tests.py`) – `python manage.py test` |
| SMS verification (bonus) | 6-digit SMS code, stored as HMAC, 5-minute expiry, attempt limit and throttling; pluggable SMS backend |
| Permissions (bonus) | One Django `Group` per role with model + custom permissions (`accounts/roles.py`), `PermissionRequiredMixin`, object-level checks |
| Pagination (bonus) | Doctors, reviews, gallery, journal, dashboards and API lists |
| Fetch/AJAX (bonus) | Free slots of a day, appointment status, contact-message status, review moderation |
| Dashboard per user type (bonus) | Patient, doctor (schedule, profile, patients), receptionist/admin (stats, filters, users & roles), editor |
| Topic bonuses (online appointments) | E-mail/SMS confirmation, reminder 24 h before (`send_appointment_reminders`), clinic on a map (Leaflet + OpenStreetMap), doctor ratings and reviews, calendar of free times |

## Database

PostgreSQL schema defined with Django models; migrations live in `backend/apps/*/migrations`. Content tables keep language-neutral fields and store copy in a `*_translations` table with one row per locale (`en`, `tr`, `ar`); lookups fall back to English. A plain-SQL backup of the seeded database is in [`backend/db_backup/`](backend/db_backup/).

```mermaid
erDiagram
    USER ||--o{ APPOINTMENT : "books (patient)"
    USER ||--o| DOCTOR : "signs in as"
    USER ||--o{ REVIEW : writes
    USER ||--o{ REFRESH_TOKEN : has
    USER ||--o{ OTP_CODE : receives
    DOCTOR ||--o{ WORKING_HOUR : "works"
    DOCTOR ||--o{ DAY_OFF : "is off"
    DOCTOR }o--o{ SPECIALTY : has
    DOCTOR }o--o{ SERVICE : performs
    DOCTOR ||--o{ APPOINTMENT : sees
    DOCTOR ||--o{ REVIEW : receives
    DOCTOR ||--o{ BLOG_POST : writes
    APPOINTMENT ||--o| REVIEW : "rated by"
    SERVICE ||--o{ APPOINTMENT : "requested for"
    SERVICE ||--o{ GALLERY_CASE : "shown in"
    SERVICE ||--o{ PACKAGE : "technique of"

    USER { uuid id PK
        string email UK
        string phone UK
        enum role "ADMIN EDITOR DOCTOR RECEPTIONIST PATIENT"
        datetime email_verified_at
        datetime phone_verified_at }
    DOCTOR { int id PK
        uuid user_id FK
        string slug UK
        bool accepts_appointments }
    WORKING_HOUR { int doctor_id FK
        int weekday
        time start_time
        time end_time
        int slot_minutes }
    APPOINTMENT { uuid id PK
        string reference UK
        uuid patient_id FK
        int doctor_id FK
        datetime starts_at
        enum status "PENDING CONFIRMED COMPLETED CANCELED" }
    REVIEW { int doctor_id FK
        uuid patient_id FK
        uuid appointment_id FK "unique"
        int rating "1-5" }
```

Key constraints: one active appointment per doctor and start time (partial unique index), `ends_at > starts_at`, working hours `end > start`, rating 1–5, one translation per entity and locale, users need an e-mail or a phone.

## Features

**Website**
- Home, treatments, treatment detail pages, packages & prices, before/after gallery, journal, about, FAQ, contact
- 5-step consultation wizard, quick booking modal, patient sign-in (OTP / Google) and profile with request history
- Language-prefixed URLs (`/en`, `/tr`, `/ar`), automatic language detection, RTL layout for Arabic
- Before/after visuals are SVG illustrations drawn in code from each case's graft count and hair-loss pattern, so no patient photos are needed
- SEO: per-page titles and descriptions, canonical + `hreflang` alternates, Open Graph, JSON-LD (`MedicalClinic`, `MedicalProcedure`, `Article`, `FAQPage`, `BreadcrumbList`) and a generated multilingual `sitemap.xml`
- Code-split routes and lazily loaded locale bundles; vendor libraries in separate long-cache chunks
- Accessible components: keyboard-friendly slider, focus-managed modals, skip link, reduced-motion support

---

## Project structure

```
├── frontend/                 React app (deployed to GitHub Pages)
├── backend/                  Django project
│   ├── config/               settings (env-driven), urls, wsgi/asgi
│   ├── apps/                 core · accounts · clinic · doctors · appointments · journal · dashboard · api
│   ├── templates/            base.html, partials/, one folder per app, e-mails
│   ├── static/               portal.css, portal.js (fetch/AJAX)
│   ├── seed_data/            site content exported from the React content files
│   ├── scripts/              export_frontend_content.mjs
│   └── db_backup/            PostgreSQL dump of the seeded database
├── docs/                     architecture (apps, processes, managers, views), screenshots
├── docker-compose.yml        PostgreSQL + Django
└── .github/workflows/        Pages deploy + Django CI
```

## Getting started

### Frontend

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
```

Without `VITE_API_URL` the site runs in **demo mode** (no backend needed). To use Django, create `frontend/.env.local` with `VITE_API_URL=http://localhost:8000/api/v1`.

### Backend

Requirements: Python 3.12+ and PostgreSQL 14+ (or Docker).

```bash
cd backend
python -m venv .venv && .venv/Scripts/activate      # Windows (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env                                 # set DATABASE_URL and DJANGO_SECRET_KEY
python manage.py migrate
python manage.py seed_demo                           # content + demo accounts and bookings
python manage.py runserver                           # http://localhost:8000
```

Or with Docker: `docker compose up --build`, then `docker compose exec api python manage.py seed_demo`.

Demo accounts (local only; password from `SEED_DEMO_PASSWORD` in `.env`, see `.env.example`): `admin@`, `editor@`, `reception@nuvela-clinic.example`, doctors `selin-aras@` / `kerem-yalcin@` / `leyla-demir@nuvela-clinic.example`, patients such as `james.walker@example.com`. In development, e-mails are printed to the console and SMS codes are written to `logs/sms.log` and shown on the page.

Restore the database backup instead of seeding: `psql "$DATABASE_URL" -f backend/db_backup/nuvela_backup.sql`.

### Tests

```bash
cd backend
python manage.py test        # 81 tests, run against PostgreSQL
```

Reminders are sent by `python manage.py send_appointment_reminders` (schedule it every 15 minutes).

## API overview

Base URL: `/api/v1` (same contract as before; responses `{ status: "ok", data, meta? }`, errors `{ status: "error", message, errors? }`).

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Service and database status |
| GET | `/services`, `/services/:slug`, `/gallery/cases`, `/gallery/cases/:slug` | Treatments and cases (filters, pagination) |
| GET | `/blog/posts`, `/blog/posts/:slug`, `/blog/categories`, `/team`, `/faqs`, `/testimonials`, `/packages`, `/settings/public` | Content |
| GET | `/doctors`, `/doctors/:slug`, `/doctors/:slug/slots?date=`, `/doctors/:slug/reviews` | Doctors, free slots, reviews |
| POST | `/appointments` | Consultation request, or book a doctor's slot (`doctorSlug` + `startsAt`, signed in) |
| GET / POST | `/appointments/my`, `/appointments/:reference/cancel` | Patient's own appointments |
| POST | `/contact` | Contact message |
| POST | `/auth/request-otp`, `/auth/verify-otp`, `/auth/login`, `/auth/register`, `/auth/google`, `/auth/refresh`, `/auth/logout` | Sign-in and tokens |
| GET/PATCH | `/auth/me` | Current user |
| * | `/admin/...` | Stats, appointments, leads, users, FAQ, testimonials, journal posts, uploads (role-protected) |

## Deployment

- **Frontend:** every push to `main` builds `frontend/` and publishes it to GitHub Pages (`.github/workflows/deploy-pages.yml`).
- **Backend:** `docker build -t nuvela-django backend/` and run it with `DATABASE_URL`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and SMTP settings. Migrations run on start, static files are served by WhiteNoise.

## Customizing for a real clinic

1. Update `frontend/src/content/shared/site.js` (name, phone, WhatsApp, address, map, hours, socials).
2. Edit treatments, prices and cases in `frontend/src/content/shared/*` and the copy in `frontend/src/locales/*`.
3. Replace the demo disclaimer in the footer strings and add real photos where appropriate.
4. Configure `VITE_API_URL`, `GOOGLE_CLIENT_ID`, SMTP and an SMS backend (`SMS_BACKEND`, see `backend/apps/core/sms.py`).

## License

MIT
