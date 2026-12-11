# API (Phase 1)

Base path `/api/v1/`. Machine-readable schema: `GET /api/v1/schema/` (OpenAPI 3), Swagger UI at `/api/v1/docs/`.
Auth: `Authorization: Bearer <access token>`. Lists are paginated (`?page=N`, 50 per page).

Errors: 400 validation, 401 unauthenticated, 403 wrong role (or visible-but-read-only), 404 not found **or not yours**, 409 conflict.

| Method | Path | Who | Notes |
|---|---|---|---|
| POST | `auth/otp/request/` | anyone | `{phone}`; 5 requests/hour/phone; dev code prints to the backend console |
| POST | `auth/register/` | anyone | `{phone, otp, name, role}`; role must be self-service; 409 if registered |
| POST | `auth/login/` | anyone | `{phone, otp}` → `{access, refresh, user}` |
| POST | `auth/token/refresh/` | anyone | `{refresh}` → `{access}` |
| GET/PATCH | `auth/me/` | any user | includes `role`, `farmer_profile_id`, `fpo_ids`, `is_demo_data` |
| GET | `roles/` | anyone | self-service roles (register screen) |
| GET | `units/` | any user | measurement units |
| GET | `farmers/`, `farmers/{id}/` | farmer (self), fpo (consented), admin | |
| GET/PATCH | `farmers/me/` | farmer | |
| PATCH | `farmers/{id}/` | owner or admin | |
| GET/POST | `farms/` | farmer, fpo (read; write needs `manage` consent + `farmer` id), admin | GeoJSON `location` (Point), optional `boundary` (Polygon), `[lng, lat]` order |
| GET/PATCH/DELETE | `farms/{id}/` | same | other farmers' farms are 404 |
| GET/POST | `fpos/` | fpo registers (one each); farmer sees FPOs that invited them | |
| GET/POST | `memberships/` | fpo invites by `{farmer_phone}`; farmer lists own | invitation grants no access |
| POST | `memberships/{id}/grant-consent/` | farmer | `{scope: read\|manage}`; re-grant after revoke allowed |
| POST | `memberships/{id}/revoke-consent/` | farmer | effective immediately; 409 if not active; history kept |
| GET | `memberships/{id}/history/` | farmer, fpo | append-only consent log |
| GET/POST | `documents/` | farmer (own), admin (list) | multipart; PDF/JPEG/PNG ≤ 5 MB; never returns a file path |
| GET | `documents/{id}/signed-url/` | owner, admin | admin must pass `?reason=KYC_REVIEW\|DISPUTE\|SCHEME_VERIFICATION\|SUPPORT_REQUEST`, which writes an `AuditLog` row |
| GET | `documents/download/?token=` | token holder | 120 s signed token; `Cache-Control: private, no-store` |
| GET | `notifications/` | any user | own only |
| POST | `notifications/{id}/mark-read/` | owner | |

Every resource carries `is_demo_data`. Writing a `status` field is rejected (`400`); state changes are named action endpoints.

## Equipment and storage (`/api/v1/equipment/`, khetisadhan)
| Method + path | Who | Notes |
|---|---|---|
| `GET categories/` | any signed-in | reference data |
| `GET resources/` | farmer, FPO, provider, admin | filters: `category`, `kind`, `lat`+`lng`+`radius_km` (PostGIS), `free_from`+`free_to` (ISO 8601 with zone), `mine=1`. Active resources only (a provider also sees their own). |
| `POST resources/`, `PATCH/DELETE resources/{id}/` | machinery provider, owner only | storage categories need `capacity_quantity` + `capacity_unit` |
| `GET/POST resources/{id}/availability/`, `DELETE availability/{id}/` | owner writes | no windows = always bookable |
| `GET bookings/?scope=mine\|incoming` | farmer, FPO, provider | each booking carries `transitions`: the actions the caller may take now |
| `POST bookings/` | farmer, FPO | `Idempotency-Key` header makes it retry-safe. Machinery: refused 409 up front if a confirmed booking overlaps. Storage: `quantity` required. |
| `POST bookings/{id}/approve/` `reject/` `complete/` | provider (owner) | **approve returns 409 `booking_conflict` with `{resource, starts_at, ends_at}` of the conflicting window**, or 409 `storage_capacity_exceeded` with `{free}` |
| `POST bookings/{id}/cancel/` | requester or provider | |
Errors: `{detail, code, params}`; `status` is never writable. Emits `booking.confirmed` / `booking.cancelled` on the outbox.

## Crop plans (`/api/v1/plans/`, fasalmitra; farmers only, owner-only)
| Method + path | Notes |
|---|---|
| `GET/POST plans/`, `GET plans/{id}/` | create needs `crop`, `harvest_date`; detail carries `commitments` (from `order.confirmed`), `suggested_machinery` (from khetisadhan) and `bookings` (live state from khetisadhan) |
| `POST plans/{id}/change-harvest-date/` `{harvest_date, reason?}` | the only way to move the date (PATCH ignores it). Returns the plan plus `flagged`: every live dependent booking, each marked `needs_reconfirmation`; times and status untouched. Emits `harvest.date_changed` |
| `POST plans/{id}/bookings/` `{booking_id, purpose?}` | attach one of your own machinery/labour bookings (403 if not yours, 409 if already attached) |
| `POST equipment/bookings/{id}/reconfirm/` | provider clears the flag (409 `booking_not_flagged` otherwise); `complete` is refused 409 `booking_needs_reconfirmation` while flagged |

## Quote and payments on bookings (added 2026-12-11)
- `POST /equipment/resources/{id}/quote/` `{starts_at, ends_at, quantity?}` -> `{billing_unit, units, hours, heads, rate, total}` (empty object for storage, which the provider quotes). Same code that prices the booking.
- Booking fields: `billed_units`, `billing_unit`, `payment_status`, `amount_declared`, `amount_remaining`, `payments[]`.
- `POST /equipment/bookings/{id}/payments/` `{amount, method, upi_reference?}` (requester; confirmed or completed bookings; idempotent) -> the booking. 409 `payment_exceeds_total` with `params.declared` / `params.remaining`.
- `POST /equipment/bookings/{id}/acknowledge-payment/` `{payment}` (resource owner).
- Order payments are unchanged in shape (`POST /market/orders/{id}/payments/`, `POST /market/payments/{id}/acknowledge/`) but are now rows of the shared ledger.
