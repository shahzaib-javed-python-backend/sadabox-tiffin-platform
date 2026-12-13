# SadaBox

**A full-stack homemade meal and tiffin ordering platform built with Django and PostgreSQL.**

[View Repository](https://github.com/shahzaib-javed-python-backend/sadabox-tiffin-platform)

SadaBox is a bilingual meal delivery management system for daily, weekly, and monthly tiffin plans. It brings customer ordering, subscription management, billing, rider dispatch, payment tracking, and offline retry handling into one application.

<p align="center">
  <img src="static/meals/logo.jpg" alt="SadaBox - Ghar Ka Khana" width="420">
</p>

## Why This Project Stands Out

- **Real operational workflows:** covers customer ordering through billing and rider delivery.
- **Reliable offline behavior:** stores customer and staff actions locally and synchronizes them later.
- **Idempotent writes:** request UUIDs prevent duplicate orders, payments, and dispatch updates.
- **Server-controlled pricing:** totals are calculated from database-backed meal prices and delivery fees.
- **Production-oriented setup:** Docker support, Gunicorn, WhiteNoise, PostgreSQL, HTTPS configuration, and staff-only authorization.
- **Localized experience:** English and Urdu interfaces with RTL support.

## Core Features

### Customer Experience
- Browse available meals and delivery areas.
- Configure one-time, weekly, or monthly meal plans.
- Choose breakfast, lunch, dinner, delivery, no-contact delivery, or takeaway.
- Submit orders through a responsive web interface.
- Queue order requests while offline and sync them when connectivity returns.
- Switch between English and Urdu.

### Subscription & Billing
- Create subscriptions automatically from weekly or monthly orders.
- Generate monthly bills with active-day calculations.
- Apply skipped-meal adjustments and manual credits or debits.
- Track paid, partial, unpaid, and overdue balances.
- Record Cash, Bank, EasyPaisa, and JazzCash payments.
- Generate printable billing statements.

### Dispatch & Operations
- Manage meals, delivery areas, subscriptions, riders, orders, and payments in Django Admin.
- View and update today's dispatch board.
- Assign riders and track delivery status.
- Access staff dashboards and queue dispatch/payment changes offline.
- Prevent stale dispatch updates and duplicate sync operations.

### Connectivity & Integrations
- Progressive Web App with installable manifest and service-worker caching.
- IndexedDB retry queue for orders and staff actions.
- Stable request identifiers for safe API retries.
- Optional WhatsApp provider integration with queued-message fallback.

## Tech Stack

| Area | Technology |
|---|---|
| Backend | Python, Django 5.2 |
| Database | PostgreSQL (SQLite supported for isolated tests) |
| Frontend | Django Templates, HTML, CSS, JavaScript |
| PWA | Service Worker, Web App Manifest, IndexedDB |
| Deployment | Docker Compose, Gunicorn, WhiteNoise |
| Localization | Django i18n, Urdu translation catalog |
| Integrations | Configurable WhatsApp HTTP provider |

## Architecture

- `config/` contains Django project settings and root routing.
- `meals/models.py` contains the subscription, order, rider, billing, payment, and audit models.
- `meals/views.py` serves customer and staff-facing pages.
- `meals/api_views.py` provides menu, sync, dashboard, and notification endpoints.
- `meals/services/` contains server-side pricing and WhatsApp queue logic.
- `meals/management/commands/` provides billing generation, reminders, and demo data seeding.
- `static/meals/` contains PWA assets and offline synchronization JavaScript.

## Engineering Highlights

### Idempotent Synchronization

Every order, dispatch update, and payment carries a unique client request UUID. The server detects repeated requests and does not recreate orders or apply payments twice.

### Conflict-Safe Dispatch

Dispatch updates include the order's last server timestamp. A stale update is rejected when the order has changed elsewhere, prompting staff to reload before retrying.

### Offline-Ready Staff Workflow

Staff snapshots are cached after an authenticated visit, while pending dispatch and payment actions remain in IndexedDB until a matching staff account is online and can synchronize them.

### Server-Side Validation

Client totals are treated as estimates. The backend re-reads active meal prices and service-area fees before accepting an order.

## Quick Start

### Option 1: Docker Compose

Requires Docker Desktop and Docker Compose.

1. Create a local environment file:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Replace the example secret and database values in `.env`.

3. Start PostgreSQL and the web application:

   ```powershell
   docker compose up --build
   ```

4. Open `http://localhost:8000/`.

### Option 2: Local Python Environment

Requires Python 3.11+ and PostgreSQL.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/` for the customer application and `http://127.0.0.1:8000/admin/` for Django Admin.

## Configuration

Copy `.env.example` and configure environment-specific values before running the application.

Important settings include:

- Django secret key, debug mode, allowed hosts, and HTTPS cookies
- PostgreSQL database name, user, password, host, and port
- Optional WhatsApp provider URL and credentials

Do not commit real secrets or `.env` files to source control.

### Heroku

The Heroku build runs Django's `collectstatic` command, which loads project
settings. Set `DJANGO_SECRET_KEY` as a Heroku config var before deploying. To
generate a secret in PowerShell and copy it to the clipboard:

```powershell
$secret = python -c "import secrets; print(secrets.token_urlsafe(50))"
Set-Clipboard -Value $secret
```

In the Heroku Dashboard, open your app, go to **Settings** > **Config Vars** >
**Reveal Config Vars**, and add `DJANGO_SECRET_KEY` with the clipboard value.
Alternatively, if you have the Heroku CLI installed, run:

```powershell
heroku config:set "DJANGO_SECRET_KEY=$secret"
```

Keep the generated value private and do not add it to the repository. Clear
your clipboard after setting the config var. The project pins Python to 3.13
in `.python-version` so Heroku does not select an untested default version.

## Billing Commands

Generate monthly bills:

```powershell
python manage.py generate_monthly_bills 2026-11
```

Queue configured WhatsApp billing reminders:

```powershell
python manage.py send_bill_reminders 2026-11
```

## Tests

Run Django checks and the meal application test suite:

```powershell
python manage.py check
python manage.py test meals
```

For isolated SQLite tests:

```powershell
$env:DB_ENGINE="sqlite"
$env:DJANGO_SECRET_KEY="development-test-secret"
python manage.py test meals
```

## API Overview

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/menu/` | Public meals and active service areas |
| `POST` | `/api/sync/orders/` | Public order submission and retry sync |
| `GET` | `/api/dashboard/` | Staff dashboard snapshot |
| `POST` | `/api/sync/assignments/` | Staff rider and delivery updates |
| `POST` | `/api/sync/payments/` | Staff payment recording |
| `POST` | `/api/notifications/flush/` | Process queued WhatsApp notifications |

Staff-only endpoints require Django authentication and staff authorization.

## Project Status

SadaBox is a portfolio and operational prototype focused on demonstrating full-stack Django development, domain modeling, resilient data synchronization, billing workflows, and PWA capabilities.
