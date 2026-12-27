## Summary

<!-- What changed and why? Reference the milestone or requirement (e.g., FR-02, NFR-06). -->

## Related issue

Closes #

## Type of change

- [ ] `feat:` new feature
- [ ] `fix:` bug fix
- [ ] `test:` tests only
- [ ] `docs:` documentation only
- [ ] `chore:` tooling / CI / configuration
- [ ] `refactor:` behaviour-preserving change

## How has this been tested?

<!-- List the exact commands you ran and their actual results. Do not claim checks you did not run. -->

- Backend:
  - `ruff check .`
  - `python -m pytest -q`
- Frontend:
  - `npm run lint`
  - `npm test`
  - `npm run build`

## Screenshots (if UI changed)

<!-- Add before/after screenshots for visible UI changes. -->

## Checklist

- [ ] Branch name follows the convention (`feat/...`, `fix/...`, `docs/...`, `test/...`, `chore/...`)
- [ ] PR is linked to an Issue and the Project Board item is in **In Review**
- [ ] Scope is focused on the linked Issue
- [ ] Backend tests and lint pass locally or in CI
- [ ] Frontend tests, lint, and build pass locally or in CI
- [ ] Permission and department/ownership checks are enforced on the backend
- [ ] Tests added or updated for the new behaviour
- [ ] Migrations included and `makemigrations --check --dry-run` is clean (if models changed)
- [ ] OpenAPI schema / README / docs updated if API or behaviour changed
- [ ] No secrets, `.env` files, credentials, or generated artifacts committed
- [ ] At least one peer approval from another group member obtained
- [ ] CI checks are green (backend, frontend, Docker build)
