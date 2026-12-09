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
