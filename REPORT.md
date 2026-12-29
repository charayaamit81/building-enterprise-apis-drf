# Book project build report — 29 December 2026

Built and run end to end from the edited Google Doc
"Book on DRF and Hotel Food Management version 2 - edited copy"
(snapshot `~/workspace/book-edit/final2.json`, extracted to `book-edited.txt`
in this folder). No Google Doc was edited. Spend: ₹0.

## What was built

`~/workspace/book-project/` — a complete Django 5.2 + DRF project:

- Apps `master_data`, `users`, `supply_chain`, `audit` (the book creates
  `audit` but puts `AuditLog` in `users`; kept faithful, see judgement calls).
- Models: Hotel, SHG, VegetableMaster; custom User (role/hotel/shg/
  totp_secret/pending_totp_secret) + AuditLog; Demand, DemandItem, Order,
  Invoice (incl. payment_mode, treasury_bill_no, payment_ref, payment_date).
- Serializers: master-data (incl. nested Hotel→SHGs, SerializerMethodField
  example), writable nested DemandSerializer with transaction, InvoiceSerializer
  with PDF validation and state machine, CustomTokenObtainPairSerializer
  (JWT + TOTP, server-side pending secret), UserSerializer with password hashing.
- Views: VegetableBulkUploadView (pandas), HotelListView, SHGViewSet with
  verify action, DemandViewSet (RBAC + tenant isolation + draft-only edits),
  InvoiceViewSet (filter/search/order/paginate), ReadCreateDemandViewSet
  (Chapter 8 variant, unrouted), UserViewSet, CustomTokenObtainPairView.
- Chapter 7 wiring: drf-spectacular schema/docs URLs, CORS, error-envelope
  exception handler, audit helper (called on demand create, invoice update,
  bulk upload, SHG verify).
- Chapter 12 tests verbatim in `supply_chain/tests.py` (4 tests).
- Migrations generated and committed in each app; SQLite locally.

## Commands and results

Environment: Python 3.12.3, venv in project. Installed: Django 5.2.20,
djangorestframework 3.18.3, simplejwt 5.5.1, django-filter 26.2,
drf-spectacular 0.30.0, django-cors-headers 4.9.0, PyOTP 2.10.0,
qrcode 8.3.1, pillow 12.3.0, pandas 3.1.2, openpyxl 3.1.5.

| Command | Result |
|---|---|
| `pip install -r requirements.txt` | OK |
| `manage.py check` | No issues |
| `manage.py makemigrations` | master_data 0001; users 0001; supply_chain 0001+0002 |
| `manage.py migrate` | All applied OK (incl. token_blacklist) |
| `manage.py test -v 2` | **4 tests, all passed** (3.2s) |
| `manage.py spectacular --validate` | OK, 0 errors, 1 warning (get_amount type hint) |
| Smoke: 2FA setup flow | 1st login 400 `setup_required` + QR; pending secret saved; 2nd login with OTP 200 with access/refresh/role/hotel_id/shg_id |
| Smoke: refresh rotation | 200, new refresh issued; reusing old refresh → 401 (blacklist works) |
| Smoke: `GET /api/schema/`, `GET /api/docs/` | Both 200 |
| Smoke: 404 error envelope | `{"error": true, "status_code": 404, "detail": {...}}` |
| Smoke: bulk upload .xlsx (2 rows, blanks in rate/is_active) | 201, 2 imported, audit row written |

The 4 Chapter 12 tests pass **only with the project-side fixes below**;
as printed, the book's code would fail at demand creation and 2FA setup.

## Genuine book bugs / inconsistencies (fix needed in the book)

Priority order. "Project fix" = what this build does instead.

1. **Ch 9.5 — 2FA setup can never complete.** The serializer generates
   `secret` and raises `setup_required`, but never saves it to
   `user.pending_totp_secret`. Next request: `pending_totp_secret` is still
   empty, so a brand-new secret/QR is generated forever.
   Book fix: before raising, add
   `user.pending_totp_secret = secret; user.save(update_fields=["pending_totp_secret"])`.
   (This was introduced by the server-side-secret edit; the original
   client round-trip version worked but was insecure.)
2. **Ch 6.4 vs Ch 12.3 — demand creation payload is rejected.**
   `DemandSerializer.hotel` is a required writable field, but the test (and
   `perform_create`) expect the server to set it; the payload omits `hotel`,
   so POST returns 400. Book fix: make `hotel` read-only in the serializer
   (`PrimaryKeyRelatedField(read_only=True)`) since `perform_create` sets it —
   which also stops clients spoofing another hotel. Related: serializer
   `validate()` checks `shg.hotel_id != hotel.id` using the *payload* hotel,
   while `perform_create` overwrites with `request.user.hotel`; validate
   against `self.context["request"].user.hotel` instead.
3. **Ch 6.4 — DemandItemSerializer fields broken.** Missing comma:
   `"confirmed_quantity" "price"` concatenates into one nonexistent field,
   and `"amount"` is listed but never declared (no model field, no
   SerializerMethodField) → serializer raises on use. Book fix: add the comma
   and declare `amount = serializers.SerializerMethodField()` +
   `get_amount()` (quantity × price), or drop `"amount"`.
4. **Ch 6.4 — partial updates of a Demand always fail.** `validate()` uses
   `attrs.get("items", [])` and raises "At least one vegetable item is
   required" on any PATCH without items. Also no `update()` is defined, so
   writable-nested PATCH raises DRF's "update() must be implemented"
   assertion. Book fix: only enforce item rules when `"items" in attrs`, and
   add an `update()` that replaces items in a transaction.
   Also `status` is read-only, so a demand can never leave DRAFT via the API —
   the whole submit/accept workflow has no endpoint. Needs a status
   transition action or writable status with validation.
5. **Ch 6.5/6.6 — Invoice state machine incomplete and over-strict.**
   (a) Editing any field while staying in SUBMITTED/VERIFIED_HU is rejected
   (same-status not in the allowed list). (b) No rules for
   APPROVED_HA → TREASURY_SUBMITTED → PAID, and REJECTED/PAID invoices can
   transition anywhere. (c) An invoice can be *created* directly as PAID.
   Book fix: allow same-status, add the full transition table, force
   SUBMITTED on create. (d) `validate_shg_invoice_file` crashes on
   `value=None` (explicit null) — guard it. (e) The serializer is printed
   twice (6.5 and 6.6); keep one merged version.
6. **Ch 8.2.1 — bulk upload won't run as printed.** Missing imports
   (`extend_schema`, `OpenApiTypes`); `.xls` accepted but no `xlrd` in
   requirements (pandas will fail); no error handling around
   `pd.read_excel` (corrupt file → 500); blank cells become NaN —
   `is_active=NaN`, `rate=NaN` break model save; duplicate `item_name`
   within the file violates the unique constraint in `bulk_create`;
   schema declares response 200 but view returns 201. Book fix: add imports,
   drop `.xls` or add xlrd, wrap parsing in try/except, clean NaN to
   defaults, de-duplicate, align status code.
7. **Ch 8.2.3 — `verify_vendor` sets a nonexistent field.**
   `shg.is_verified = True; shg.save()` silently persists nothing (no such
   model field), and any authenticated user can call it; `get_queryset` only
   restricts HU, so HA/SHG/FIN users see every SHG. Book fix: add
   `is_verified` to the SHG model (migration) or set `is_active`; restrict
   the action to SA/HA; scope queryset per role with a `none()` fallback.
8. **Ch 9.4 — refresh blacklist app never installed.**
   `BLACKLIST_AFTER_ROTATION = True` requires
   `rest_framework_simplejwt.token_blacklist` in INSTALLED_APPS; without it
   rotation/blacklisting doesn't work as described. Book fix: add the app
   (and migrate). Project does this; verified old refresh → 401.
9. **Ch 10.4 — `IsSameHotelTenant` fails for invoices and can crash.**
   It checks `obj.hotel` / `obj.demand.hotel`; an Invoice has neither
   (it's `obj.order.demand.hotel`), so HA/HU always get False. For SHG users
   with `user.shg = None` it raises AttributeError. Book fix: traverse
   hotel → demand.hotel → order.demand.hotel, guard None. Note the
   InvoiceViewSet (Ch 11) doesn't use this permission at all — only
   `IsAuthenticated` + queryset scoping — so any SHG/HU can PATCH status and
   payment fields on invoices they can see; role-per-transition rules
   (HU verifies, HA approves, FIN pays) are never enforced. Ch 12's test
   even approves as the Hotel *User*. Book fix: add transition permissions
   and make the test approve as `hotel_a_admin`.
10. **Ch 10.6 — DemandViewSet locks out everyone but HU.** `IsHotelUser`
    means SA/HA/SHG get 403 on all demand endpoints, making the SA branch in
    `get_queryset` dead code and contradicting Ch 2 (HA oversight, SHG
    viewing/accepting demands). Book fix: role-aware permissions per action
    (HU create/edit draft, HA/SA/SHG read scoped, SHG accept action).
11. **Ch 11 — wiring slips.** InvoiceViewSet uses
    `StandardResultsSetPagination` without importing it. The replacement
    `REST_FRAMEWORK` block drops `DEFAULT_FILTER_BACKENDS` and the Ch 7
    `EXCEPTION_HANDLER` if pasted over the old one. Ch 4's commented
    pagination path says `supply_chain.views...`, Ch 11 defines it in
    `supply_chain.pagination`. Example URLs say `/api/invoices/` but routing
    mounts at `/api/supply-chain/invoices/` (Ch 12.3 prose repeats
    `/api/invoices/<id>/`). `get_queryset` in both viewsets assumes
    `request.user.role`, which breaks drf-spectacular schema generation
    (AnonymousUser) with warnings — guard `is_authenticated` or set a
    class-level `queryset = Model.objects.none()`.
12. **Ch 4 — requirements/settings drift.** `drf-spectacular` listed twice;
    `djangorestframework-simplejwt`, `django-filter`, `qrcode[pil]` unpinned
    while the text claims everything is pinned; `django-import-export` and
    `psycopg2-binary` never used in the book; settings comments link Django
    6.1 docs and use a `MAILERS` setting that doesn't exist in Django 5
    (pinned `<6.0`) so the console email backend silently does nothing;
    "three core apps" text vs four apps created (incl. `audit`, which stays
    empty — AuditLog lives in `users`); section numbering jumps 4.2 → 4.4
    (no 4.3); `CREATE FOLDER MEDIA...` author note still in the settings
    listing (Django creates it automatically anyway).
13. **Ch 9.6 — UserSerializer password required on every update.**
    `password = CharField(write_only=True)` is required, so PATCH without a
    password fails validation. Book fix: `required=False` (and require it
    only on create if desired).
14. **Ch 9.5 — claims vs reality.** Text says role/hotel are injected "into
    the final token payload"; code adds them to the response body only.
    Either use `get_token()` to add claims or correct the text. Also TOTP
    `verify()` has no `valid_window` (clock-skew intolerance) and codes are
    replayable within their 30s window; no rate limiting on login/OTP.
15. **Ch 12 — test gaps vs prose.** 12.4 heading promises file-validation
    tests but none exist (the PDF is created via ORM, bypassing the
    serializer); no test for 2FA setup flow, bulk upload, filtering/
    pagination, or HA/SA/FIN roles. `authenticate_as` mutates the shared
    `setUpTestData` user object (works, but fragile).
16. **Ch 8.2.2** — class named `HotelListCreateView` inherits `ListAPIView`
    (read-only); rename to `HotelListView`. Ch 8's four view variants are
    never routed except via Ch 10/11 viewsets; master-data and user
    endpoints have no URLs anywhere in the book.

Extraction artefacts fixed silently (not book bugs): lost indentation in
several listings, stray private-use glyphs, tabs/spaces mix in models.

## Assembly judgement calls

- Final intended versions chosen: Ch 10 DemandViewSet and Ch 11
  InvoiceViewSet are the routed ones; Ch 8 variants kept where harmless
  (bulk upload, hotel list, SHG viewset routed under `/api/master-data/`;
  ReadCreateDemandViewSet defined but unrouted to avoid duplicate demand
  routes).
- Book never wires master-data/user endpoints: added `master_data/urls.py`
  and a Super-Admin-only `UserViewSet` at `/api/users/` so every serializer
  in the book is reachable.
- `audit` app left empty (AuditLog stays in `users` per Ch 5); audit helper
  in `users/audit.py` per Ch 7.4, called from demand create, invoice
  update, bulk upload, SHG verify (Ch 7.4 says "in Chapter 8 you will see
  where these calls sit" — Ch 8 never shows them; project adds them).
- Project-side fixes applied for bugs 1–9, 11, 13 above so the suite runs
  green; each is marked in code comments where non-obvious. Bug 10 kept
  faithful (HU-only demands) because Ch 12 tests depend on it.
- Settings: env-var SECRET_KEY/DEBUG with dev defaults, ALLOWED_HOSTS
  includes testserver, CORS + spectacular + exception handler + pagination
  merged into one REST_FRAMEWORK (not Ch 11's replacement block), SQLite
  instead of PostgreSQL, `MAILERS` dropped.
- requirements.txt is the runnable subset (dropped psycopg2-binary,
  django-import-export, gunicorn, duplicate drf-spectacular; pandas
  unpinned — book pins pandas==3.0.3, installed 3.1.2; book's PyJWT==2.13.0
  vs simplejwt's pulled 2.15.1).

## Honest status

Everything above runs: check clean, migrations apply, **4/4 Chapter 12
tests pass**, schema validates, 2FA setup + login + refresh rotation +
bulk upload smoke-tested. Not done: PostgreSQL run, gunicorn/deployment
(Ch 13 is prose), frontend, diagrams. The book as printed would not run
without the fixes in bugs 1–3 at minimum.

## Addendum — 29 December 2026 (remaining design fixes applied)

Tanny approved applying the remaining design fixes. Items 4–7, 9–12
and 14–16 above were applied to **both** the edited Google Doc copy
(original untouched) and this project, which now match:

- **4** Demand PATCH without items works; nested `update()` replaces
  items atomically; `submit`/`accept` actions move demands
  DRAFT → SUBMITTED → ACCEPTED (accept creates the Order).
- **5** One canonical InvoiceSerializer (6.5; 6.6 cross-references it)
  with the full transition table, same-status edits allowed,
  REJECTED/PAID terminal, status forced to SUBMITTED on create.
- **6** Bulk upload: imports added, `.xls` rejected, parse errors
  return 400, NaN cells cleaned to defaults, in-file duplicates
  de-duplicated, schema and view both 201.
- **7** `SHG.is_verified` added (migration `master_data 0002`),
  `verify_vendor` restricted to SA/HA, SHG queryset scoped per role
  with `none()` fallback.
- **9** `IsSameHotelTenant` traverses hotel / demand.hotel /
  order.demand.hotel and guards `user.shg=None`; new
  `CanTransitionInvoice` enforces HU verifies, HA approves/rejects,
  FIN sends to treasury and pays (Chapter 2 gained a Finance
  subsection to match). Chapter 12 test approves as `hotel_a_admin`,
  then FIN completes treasury → PAID; HU approval attempt asserts 403.
- **10** DemandViewSet permissions are per-action (HU create/edit
  draft/submit, HA/SA read, SHG read own + accept); dead SA branch gone.
- **11** Pagination import added; Chapter 11 REST_FRAMEWORK block now
  merges instead of replacing (filter backends + exception handler
  kept); `get_queryset` guards AnonymousUser in both viewsets.
- **12** Requirements pinned to installed versions (Django 5.2.20,
  DRF 3.18.3, simplejwt 5.5.1, django-filter 26.2, qrcode 8.3.1,
  pandas 3.1.2, PyJWT 2.15.1), duplicate drf-spectacular and
  django-import-export removed, psycopg2-binary/gunicorn marked
  production-only, `MAILERS` replaced with Django 5 `EMAIL_BACKEND`,
  sections renumbered 4.3/4.4, audit app explained, corsheaders
  registered in Chapter 4 settings.
- **14** JWT claims (username, role, hotel_id, shg_id) added via
  `get_token()`; TOTP `valid_window=1` with replay/rate-limit prose.
- **15** New tests: invoice file validation (non-PDF, oversize,
  valid), 2FA setup flow incl. token claims, bulk upload
  (dedupe/NaN, .xls and corrupt rejection), filtering/search/
  pagination, demand submit/accept/PATCH. Test data moved to a
  `WorkflowTestFixture` base class (book Chapter 12 updated to match;
  running section renumbered 12.6).
- **16** Master-data and user endpoints routed in the book
  (master_data/urls.py, users/urls.py, project urls incl. schema/docs),
  matching the project.

Results after the fixes: `manage.py check` clean,
`makemigrations --check` no changes, `migrate` applied,
**12/12 tests passed**, `spectacular --validate` 0 errors
(1 pre-existing get_amount type-hint warning),
`pip install -r requirements.txt` OK. Spend: ₹0.

Still outstanding (Tanny's decisions): working title/subtitle
confirmation and inserting Figures 1.1, 5.1 and 9.1 diagrams.
PostgreSQL/gunicorn deployment still not exercised. Note: during the
doc edits a wrong anchor briefly deleted Chapters 9–10 from the
edited copy; they were restored in full from the pre-edit snapshot
with the intended fixes applied, and chapter headings/word count
were verified afterwards (13 chapters, ~19,300 words). A run of
blank paragraphs left by the deletion tooling was removed; the
pre-existing stray private-use glyphs remain hidden as before.
