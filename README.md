# Building Enterprise APIs with Django REST Framework — Companion Code

Runnable companion code for the book *Building Enterprise APIs with Django
REST Framework* by Amit Kumar (Book 1 of the *Building Enterprise Systems*
series): a farm-to-hotel supply chain API with multi-tenancy, JWT login with
TOTP two-factor authentication, role-based access control, demand and invoice
workflows, and Excel bulk upload.

This repository matches Book 1 as published. Security hardening from Book 3
(*Securing Enterprise Systems with Kali Linux*) is **not** included here; it
will be published in its own repository.

## Prerequisites

- Python 3.12 or newer (`python3 --version` / `py --version` on Windows)
- Git
- An authenticator app on your phone (Google Authenticator, Microsoft
  Authenticator, or similar) for the 2FA login step

## Step-by-step setup

### 1. Clone the repository

```bash
git clone https://github.com/charayaamit81/building-enterprise-apis-drf.git
cd building-enterprise-apis-drf
```

### 2. Create and activate a virtual environment

macOS / Linux:

```bash
python3 -m venv venv
source venv/bin/activate
```

Windows (PowerShell):

```powershell
py -m venv venv
venv\Scripts\Activate.ps1
```

Windows (Command Prompt): `venv\Scripts\activate.bat`

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. (Optional) Set environment variables

The project runs locally with development defaults. For anything beyond your
own machine, set a real secret key and turn debug off:

macOS / Linux:

```bash
export DJANGO_SECRET_KEY="replace-with-a-long-random-value"
export DJANGO_DEBUG="False"
```

Windows (PowerShell):

```powershell
$env:DJANGO_SECRET_KEY = "replace-with-a-long-random-value"
$env:DJANGO_DEBUG = "False"
```

### 5. Create the database tables

SQLite is used locally, so no database server is needed:

```bash
python manage.py migrate
```

### 6. Create your admin (Super Admin) user

```bash
python manage.py createsuperuser
```

The role is set to Super Admin (`SA`) automatically.

### 7. Run the server

```bash
python manage.py runserver
```

Leave this terminal running. The API is now at http://127.0.0.1:8000/

### 8. Open the API documentation

- Swagger UI: http://127.0.0.1:8000/api/docs/
- OpenAPI schema: http://127.0.0.1:8000/api/schema/
- Django admin: http://127.0.0.1:8000/admin/

### 9. Log in (JWT + 2FA)

First login returns a `setup_required` response containing a QR code
(base64 PNG in the `detail.qr_code` field). Scan it with your authenticator app,
then log in again including the 6-digit `otp`:

```bash
curl -X POST http://127.0.0.1:8000/api/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"username": "your-username", "password": "your-password"}'

curl -X POST http://127.0.0.1:8000/api/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"username": "your-username", "password": "your-password", "otp": "123456"}'
```

A successful login returns `access` and `refresh` JWTs. Send the access
token on later requests as `Authorization: Bearer <access-token>`. Refresh
with `POST /api/auth/refresh/` (tokens rotate; the old refresh token is
blacklisted).

### 10. Try the main endpoints

| Area | Endpoint |
|---|---|
| Users (Super Admin only) | `/api/users/` |
| Hotels | `GET /api/master-data/hotels/` |
| SHGs | `/api/master-data/shgs/` |
| Vegetables | `/api/master-data/vegetables/` |
| Vegetable bulk upload (`.xlsx`, Super Admin) | `POST /api/master-data/vegetables/bulk-upload/` |
| Demands | `/api/supply-chain/demands/` |
| Invoices | `/api/supply-chain/invoices/` |

## Run the tests

```bash
python manage.py test -v 2
python manage.py check
python manage.py spectacular --validate --file schema.yaml
```

All 12 tests should pass.

## Project structure

```text
hotel_project/   Settings, root URLs, error envelope
users/           Custom user, roles, JWT + TOTP login, permissions
master_data/     Hotels, SHGs, vegetables, Excel bulk upload
supply_chain/    Demands, invoices, treasury workflow, pagination, filters
audit/           Audit log model
manage.py        Django command entry point
requirements.txt Pinned dependencies
```

## How the code maps to the book

- Chapters 4–5: project setup, settings, custom user and roles (`users/`)
- Chapter 6: master data models and APIs (`master_data/`)
- Chapter 7: API documentation, CORS, error handling, audit logging
- Chapters 8–10: demands, invoices and treasury workflows (`supply_chain/`)
- Chapter 11: endpoint reference (see Swagger UI)
- Chapter 12: tests (`tests.py` in each app)
- Chapter 13: deployment notes (PostgreSQL/gunicorn packages are listed,
  commented, at the end of `requirements.txt`)

## Troubleshooting

- **`ModuleNotFoundError`** — your virtual environment is not active.
  Re-run the activate command from step 2, then `pip install -r requirements.txt`.
- **PowerShell refuses to run `Activate.ps1`** — run
  `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use
  Command Prompt with `venv\Scripts\activate.bat`.
- **`otp_required` / invalid code** — check your phone clock is set
  automatically; TOTP codes are time-based. Enter the current 6-digit code.
- **Lost your authenticator** — in local development, clear the user's
  `totp_secret` in the Django admin or shell and log in again to re-enrol.
- **Port already in use** — run on another port:
  `python manage.py runserver 8001`.
- **CORS errors from a frontend** — add your frontend origin to
  `CORS_ALLOWED_ORIGINS` in `hotel_project/settings.py` (Chapter 7).

## Licence

MIT — see [LICENSE](LICENSE). The licence covers this code only; the book
text remains © Amit Kumar.
