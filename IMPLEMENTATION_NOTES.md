# Implementation notes

Source baseline: `backend/app/core/auth.py`, `backend/app/models/subscription.py`, `backend/app/core/config.py`, frontend `usePlan.ts`, Account, Billing and AdminRoute references, plus the Phase 1 architecture blueprint.

Identity owns the replacement for the `profiles` application fields: Keycloak subject, email/display name, admin flag and plan. Keycloak remains the authentication authority; this service does not store passwords or issue tokens. `/identity/me` lazily provisions a minimal profile on first authenticated access. The plan/role claim mapper must be configured so services can validate claims without making synchronous profile lookups. This repository supplies the profile and entitlement API, but does not itself implement a Keycloak Admin API client or protocol mapper.

Plan entitlements are centralized: Free has basic currency scores; Starter includes all currencies, macro history, COT, pair comparison and scorecard; Pro adds trading journal. This mapping is inferred from monolith auth comments and feature gates and must be checked against the actual frontend plan gating before release.

Subscription fields mirror the existing Pydantic subscription model, including Lemon Squeezy identifiers, but there is no verified webhook/client implementation in the monolith. No billing automation or payment verification is fabricated here. Subscription write/webhook handling remains a separate integration task.

Admin profile changes require the Keycloak `admin` role. Production rollout requires a controlled bootstrap procedure for the first admin; do not let a user self-assign admin. Proposed schema only; compare with live profiles/subscriptions tables before migration.


Role/claim integration boundary: this service validates Keycloak-issued tokens but does not provision Keycloak users or mutate realm roles. The Keycloak protocol mapper/service-account workflow must publish the Identity-owned plan and admin role into signed claims; first-admin bootstrap and role assignment remain explicit platform/identity-provider setup tasks. Do not expose a self-service admin toggle.
