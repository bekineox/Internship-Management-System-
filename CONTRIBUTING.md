# Contributing — Team Workflow

This document records the branching, review, issue-tracking and commit rules for the AMU Internship Management System mini project. Every group member is expected to follow it; individual grading relies on commit history, pull requests, and issue activity, so **every member must contribute regularly**.

## 1. Branching strategy

- **`main` is protected.** Direct pushes are not allowed. All changes enter `main` only through a reviewed Pull Request with green CI.
- Create a **feature branch** for every task, branched from an up-to-date `main` (or from the branch it depends on, when work is intentionally stacked).
- Use clear, descriptive branch names with a type prefix:

  | Prefix | Use for | Example |
  |---|---|---|
  | `feat/` | New feature or module | `feat/auth-rbac`, `feat/eligibility-verification` |
  | `fix/` | Bug or defect fix | `fix/clash-detection`, `fix/null-room-capacity` |
  | `docs/` | Documentation only | `docs/srs-update`, `docs/contributing-workflow` |
  | `test/` | Test-only changes | `test/placement-workflow` |
  | `chore/` | Tooling, CI, dependencies | `chore/ci-pipeline` |

- Keep branches small and focused on one task or issue. Avoid mixing unrelated changes.
- Keep branches short-lived: open the PR early, request review, merge, then delete the branch.
- Never commit directly to another member's branch without coordinating with them.

## 2. Pull requests and code review

- **Every feature or fix enters `main` via a Pull Request (PR).** No exceptions, including documentation and small fixes.
- Every PR must:
  1. Link its GitHub Issue (`Closes #<issue-number>`).
  2. Have a clear summary and list of changes, plus how it was tested (commands and results).
  3. Pass **all CI checks** (backend lint/tests against PostgreSQL, frontend lint/tests/build, Docker build).
  4. Receive **at least one peer review approval from another group member** — the author cannot self-approve.
- Reviewers check:
  - Scope matches the linked issue and milestone.
  - Backend permissions enforce role and department/ownership scope (never trust the frontend).
  - No secrets, `.env` files, credentials or debug values are committed.
  - Tests cover new behaviour and edge cases; no fake data is used for real functionality.
  - Migrations are included and `makemigrations --check` is clean when models change.
  - OpenAPI schema and documentation are updated when API behaviour changes.
- Address review comments by pushing follow-up commits to the same branch; re-request review when ready.
- Use the PR template in `.github/pull_request_template.md`.

### Recommended branch protection for `main` (repository admin)

In **Settings → Branches → Add branch protection rule** for `main`, enable:

- Require a pull request before merging.
- Require approvals: **1** (more for large milestones if agreed).
- Require status checks to pass: **Backend**, **Frontend**, and **Docker** CI jobs.
- Require branches to be up to date before merging.
- Do not allow force pushes or deletions.
- Restrict direct pushes; allow admins only for initial repository setup if strictly necessary.

## 3. Issues and Project Board

- **Every task is tracked as a GitHub Issue** before or while work starts. The Issue describes the task, acceptance criteria, related requirements (e.g., FR-03, NFR-02), and the owning milestone.
- The GitHub Project Board tracks progress with these columns: **To Do → In Progress → In Review → Done**.
  - Move the Issue to **In Progress** when you start working (and when you create its branch).
  - Move it to **In Review** when the PR is open and peer review is requested.
  - Move it to **Done** only after the PR is approved and merged into `main`.
- Reference Issues in commit messages and PR descriptions so activity is linked to the task.
- Use labels consistently (`feature`, `bug`, `docs`, `test`, `backend`, `frontend`, `security`, `milestone-2`, etc.) and assign the Issue to the member doing the work.
- Issues templates are provided in `.github/ISSUE_TEMPLATE/`.

## 4. Commit standards

- Write clear, meaningful, imperative commit messages with a type prefix:

  | Prefix | Meaning | Example |
  |---|---|---|
  | `feat:` | New feature | `feat: add prerequisite validation rule` |
  | `fix:` | Bug fix | `fix: handle null room capacity` |
  | `test:` | Adding or updating tests | `test: cover coordinator scope escalation` |
  | `docs:` | Documentation only | `docs: add milestone 2 report` |
  | `chore:` | Build, CI, tooling, config | `chore: run migrations in docker entrypoint` |
  | `refactor:` | Behaviour-preserving code change | `refactor: extract eligibility selector` |

- Describe **what changed and why**, keep the subject line under ~72 characters, and use the body when context is needed.
- Avoid vague messages such as `update`, `changes`, `final`, `fix stuff`, or `commit`.
- Make small, atomic commits (a logical change per commit) so history is reviewable and individual contributions are visible.
- Never commit secrets, `.env`, virtual environments, `node_modules`, build output, or local database files.
- Do not rewrite history of shared branches (`main` or branches others are reviewing) with force pushes.

Examples:

```text
feat: enforce one active approved application per student
fix: prevent coordinator from creating accounts outside their department
test: add login throttling and CSRF tests
docs: record conflict resolution for file uploads
```

## 5. Checks to run before opening a PR

From `src/backend` (using the project virtual environment):

```bash
ruff check .
python -m pytest -q
python manage.py makemigrations --check --dry-run --settings=config.settings.test
python manage.py spectacular --validate --settings=config.settings.test --file schema.yaml
```

From `src/frontend`:

```bash
npm run lint
npm test
npm run build
```

Report the actual commands and results in the PR. Never claim a check passed without running it. If Docker or PostgreSQL is not available locally, note that and rely on the CI jobs to verify those paths.

## 6. Milestone workflow

1. Create or update Issues for the milestone's acceptance criteria.
2. Implement on clearly named feature branches, one focused slice per branch/PR.
3. Open PRs early; request peer review; ensure CI is green.
4. After merge, update `docs/roadmap.md` and add/refresh the milestone report under `docs/` with executed verification results.
5. Keep the two authoritative source documents in the repository root unchanged.
