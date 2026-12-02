# Production readiness

## Verified locally

- Loopback-only HTTP ports 5173 and 8000. PostgreSQL remains unpublished. Ollama listens on Windows loopback.
- Separate liveness and database readiness endpoints. Rebuilt containers and checked the Alembic schema.
- Scoped authorization regression matrix and the principal synthetic browser journey.
- Isolated performance baseline, automated accessibility samples and measured test coverage.
- Package advisory checks and targeted Git history patterns without printing credentials.

## Required before public deployment

1. Configure HTTPS, HSTS, explicit production origins and Secure cookies behind a boundary that overwrites forwarding headers. Route the frontend to the production API and adjust the development CSP connect allowlist. Validate proxy and client identity behavior before enabling trusted forwarding.
2. Provision managed secrets, database credentials, backup retention and restore drills. Review private chat and exported-document retention. Confirm least privilege and explicit network egress policies.
3. Audit container OS packages and base image digests. Establish repeatable release scanning, image updates and supported patch baselines.
4. Define how accounts are provisioned and recovered. Public enrollment requires a policy for absent MFA, e-mail verification and password recovery.
5. Test concurrent workers with distributed export and inference capacity limits. Review fixed-window rate semantics, storage growth, query timeouts, alerting and pool sizing.
6. Expand UI coverage and run manual assistive-technology checks. Validate production rollback and fault recovery behind the intended proxy.

See [Security audit](SECURITY_AUDIT.md), [QA results](QUALITY_ASSURANCE.md), and [performance](PERFORMANCE.md). These are Stage 9 handoff items only.


## Stage 8.1 follow-up

The isolated release suite now checks the principal write operations through browser controls and confirms recovery after stopping the backend and pausing PostgreSQL. Release evidence is kept separate from coverage. Public infrastructure, deployment-specific load and image scanning, and manual assistive-technology verification remain distinct readiness requirements.


## Stage 8.2 disposition

The project owner accepted 71.46% frontend line coverage for a local portfolio demonstration with fictitious data, considering the automated tests, 27 E2E journeys and documented residual risks. This acceptance is limited to that demonstration and grants no security certification, WCAG conformance claim or commercial deployment approval. The portfolio audit is closed with limitations. Manual Narrator or NVDA verification was not performed and remains required before commercial deployment. Commercial deployment still requires the operational and identity controls above, inclusive accessibility testing, capacity validation and deployment-specific review. See [QA closure and Windows review](QUALITY_ASSURANCE.md#stage-82-closure).


## Stage 9 distinction

The static portfolio artifact is prepared for a future authorized publication and contains fictitious data. The Full Stack application remains local. The local backup drill and correlated logs are operational evidence. The commercial controls above, including manual assistive-technology verification, remain open.
