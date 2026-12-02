# Identity, sessions, and tenant isolation

## Architecture

Finora uses opaque server-side sessions for its browser application. A single cookie survives frontend navigation, and PostgreSQL can revoke the associated record immediately. This avoids distributing access tokens, maintaining a refresh-token lifecycle, or keeping authentication credentials in browser storage.

Argon2id comes from argon2-cffi. Session tokens come from Python's cryptographic random generator and have 256 bits of entropy. The database stores a SHA-256 digest. Cookies are host-only, HttpOnly, SameSite=Lax, and scoped to /. Production uses Secure and the __Host- prefix. The default absolute expiry is 12 hours and can be configured from 5 minutes to 24 hours. The backend checks expiry and revocation on protected requests. Login issues a fresh credential. Password changes verify the current password, revoke all previous sessions, and issue a replacement in one transaction. Session mutations take locks in user-then-session order.

All write endpoints require a designated browser Origin and the X-Finora-CSRF header. The header is a marker, with browser preflight and the explicit Origin check enforcing the boundary. GET endpoints are read-only. CORS permits credentials only from configured origins. Account and organization API responses use Cache-Control: no-store.

The authentication rate limiter updates PostgreSQL counters atomically across application instances, using 15-minute windows and HMAC-pseudonymized keys. Login permits up to 40 requests per peer and eight per account, including successful attempts. Registration is limited to ten per peer. Password and membership mutations apply peer and account limits. Invalid and unknown credentials share status and response shape. Registration returns the same accepted response for a new or existing address, and does not sign anyone in automatically.

## Data model

| Table | Purpose and relationships |
|---|---|
| users | UUID identity, unique normalized login address, display name, Argon2id PHC password hash, and UTC creation time. |
| organizations | UUID, name, and UTC creation time. Names may repeat across independent organizations. |
| organization_memberships | Composite primary key of organization and user UUIDs. Foreign keys enforce association integrity. A check constraint restricts roles. |
| sessions | UUID record ID used for management, user foreign key, unique credential digest, optional active-organization foreign key, expiry, and revocation timestamp. |
| security_audit_events | UUID, event kind, UTC timestamp, and optional user and organization foreign keys. |
| auth_rate_counters | UUID and unique scope/key pair for atomic rate counters. |

Revision `0001_identity` creates the schema. Organization creation, owner membership, active selection, and the audit event commit atomically. Membership lookups use the authenticated user and the requested organization UUID together. The active organization is a session preference and does not grant membership. The demo ledger continues to use browser-local storage and has no identity API bypass.

## Permissions

| Action | Owner | Admin | Member | Outsider |
|---|---|---|---|---|
| List own organizations and select a membership | Yes | Yes | Yes | Own memberships only |
| View an organization's member names and roles | Yes | Yes | No | No |
| Add an existing account as Admin or Member | Yes | No | No | No |
| Create an independent organization | Yes | Yes | Yes | Requires an account |
| Change password or manage sessions | Own account | Own account | Own account | Requires an account |

The owner confirms the recipient's account UUID through a trusted channel before granting membership. This avoids granting access based on an unverified email address. Roster responses omit email addresses. Role changes and removal of existing memberships are outside this stage.

## API

All routes below are under `/api/v1`. OpenAPI is available at `/docs`. Errors use `{"error":{"code":"..."}}`. Server-side validation returns 422. Protected requests missing a valid session return 401. Role and CSRF denials return 403. A foreign organization or session ID returns 404. Throttled requests return 429 with Retry-After.

| Method | Path | Result |
|---|---|---|
| POST | /auth/register | 202, generic accepted result |
| POST | /auth/login | 204, new session cookie |
| POST | /auth/logout | 204, revoke current session and clear the cookie |
| GET | /auth/me | 200, profile and valid active organization |
| POST | /auth/password | 204, update password and rotate session |
| GET | /auth/sessions | 200, unexpired sessions for the current account |
| DELETE | /auth/sessions/{session_id} | 204, revoke a session owned by the current account |
| POST | /organizations | 201, create and select organization |
| GET | /organizations | 200, list current account memberships |
| POST | /organizations/{org_id}/select | 204, select a verified membership |
| GET | /organizations/{org_id}/members | 200, owner/admin roster |
| POST | /organizations/{org_id}/members | 202, owner-only assignment of Admin or Member |

## Production configuration

Run the migration with a dedicated schema-owner role. Configure the application with a separate PostgreSQL login that has only the permissions needed for its tables. Keep PostgreSQL on a private network and use TLS for non-local database connections. Store FINORA_SECRET_KEY and FINORA_DATABASE_URL in the deployment secret manager. Set FINORA_ENVIRONMENT=production and FINORA_CORS_ORIGINS to the exact HTTPS frontend origin. The local Compose file is for development.

Prefer one HTTPS public origin, with the reverse proxy routing /api to FastAPI. Build the frontend with VITE_API_BASE_URL set to the empty string for a relative API origin. Enforce TLS and HSTS, request size and concurrency limits, and trusted proxy configuration at the ingress. Configure Uvicorn to trust forwarded addresses only from that proxy to retain reliable peer rate limits. Keep the API service port private. Limit access to OpenAPI in production when appropriate.

## Threat model and residual risk

Identity records, membership assignments, session credentials and audit events are the assets. The browser/API, network proxy and database form the trust boundaries. The review follows the [OWASP Top 10:2025](https://top10.owasp.org/2025/en/).

- **A01 and A06 — Access control and design.** Server-side membership checks, own-session filters, schema whitelists and explicit role checks address IDOR, BOLA and mass assignment. The test suite uses two independent organizations. Future financial models require their own tenant predicates and tests.
- **A02 and A04 — Configuration and cryptography.** Exact credentialed CORS, browser CSRF checks, hardened cookie settings, standard cryptography and isolated database networking address common misconfiguration and disclosure avenues. Production TLS and least-privilege PostgreSQL grants depend on deployment.
- **A03 and A08 — Supply chain and integrity.** Dependency audits, strict build checks, reviewed migrations and database constraints guard the build and schema. Keep the dependency and image audit process in place before release.
- **A05 — Injection.** SQLAlchemy uses bound parameters. React escapes names and API error codes omit raw input. Nginx restricts framing, objects, base URL and form submission. XSS in a trusted origin could still act with the user's session. A restrictive script CSP and security monitoring belong in deployment.
- **A07 — Authentication.** Argon2id, opaque session rotation, generic failure responses and persistent rate limiting mitigate password guessing, fixation and credential leakage. Password-only authentication, unverified email, fixed-window exhaustion, and distributed attempts remain risks. MFA, recovery, and email verification are deferred.
- **A09 and A10 — Logging and failure handling.** Events include successful and rejected logins, failed password checks, logout, revocation, password change, throttling, organization creation and membership assignment. Events exclude passwords, raw tokens, cookies and financial data. Production needs retention and cleanup for expired sessions, old rate counters and audit records, plus monitoring and alerting.
