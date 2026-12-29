# Farm-to-Hotel Supply Chain API

Runnable project assembled from *Building Enterprise APIs with Django REST
Framework* (edited copy of "Book on DRF and Hotel Food Management version 2").
See `REPORT.md` for what was built, test results, book bugs found, and the
judgement calls made where the book shows fragments or variants.

## Run it

```bash
cd ~/workspace/book-project
python3 -m venv venv            # already created; skip if present
./venv/bin/pip install -r requirements.txt
./venv/bin/python manage.py migrate
./venv/bin/python manage.py createsuperuser   # role is set to SA automatically
./venv/bin/python manage.py runserver
```

- API docs (Swagger UI): http://127.0.0.1:8000/api/docs/
- OpenAPI schema: http://127.0.0.1:8000/api/schema/
- Login (JWT + TOTP 2FA): `POST /api/auth/login/` — first login returns
  `setup_required` with a QR code; scan it, then post again with `otp`.
- Refresh: `POST /api/auth/refresh/` (rotates; old refresh token is blacklisted)
- Demands / invoices: `/api/supply-chain/demands/`, `/api/supply-chain/invoices/`
- Master data: `/api/master-data/hotels/`, `/api/master-data/shgs/`,
  `/api/master-data/vegetables/`, bulk upload at
  `POST /api/master-data/vegetables/bulk-upload/` (Super Admin, `.xlsx`)
- Users (Super Admin only): `/api/users/`

## Test it

```bash
./venv/bin/python manage.py test -v 2
./venv/bin/python manage.py spectacular --validate --file /tmp/schema.yaml
```

SQLite is used locally. Settings read `DJANGO_SECRET_KEY` / `DJANGO_DEBUG`
from the environment with development defaults.
