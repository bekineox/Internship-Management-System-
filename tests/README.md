# Top-level tests

This directory is reserved for **system and end-to-end tests** (critical workflow journeys, mobile responsiveness checks, performance and security checks) that exercise the running frontend and backend together.

- Backend unit, service, API, permission and workflow tests live next to their Django apps in `src/backend/apps/<app>/tests/`.
- Frontend component, form, auth-state and role-navigation tests live next to their features in `src/frontend/src/`.
- The manual/system test case table (`Test ID | Scenario | Input | Expected Output | Actual Output | Status`) will be maintained under `docs/testing/` from Phase 4 (Milestone 9).

Milestones 1–8 are implemented (backend APIs/workflows plus React SPA screens and component tests). End-to-end/system tests in this directory are planned for Milestone 9; backend tests currently total 245 and frontend Vitest tests total 32 across 13 files.
