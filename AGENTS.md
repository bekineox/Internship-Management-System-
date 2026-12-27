# AGENTS.md

Repository workflow rules for the **Software Engineering Tools and Practices Mini Project (2019 E.C.)**. All agents and contributors must follow these rules when working in this repository.

## Branching Strategy

- `main` must be protected (no direct pushes allowed).
- Create feature branches named clearly with a type prefix (e.g., `feat/login`, `fix/clash-detection`, `docs/srsupdate`).

## Pull Requests & Code Reviews

- Every feature/fix must enter `main` via a Pull Request (PR).
- Each PR requires at least one peer review approval from another group member and passing CI checks before merging.

## Issues & Project Board

- Track tasks using GitHub Issues and a GitHub Project Board (`To Do` → `In Progress` → `In Review` → `Done`).

## Commit Standards

- Use clear, meaningful commit messages (e.g., `feat: add prerequisite validation rule`, `fix: handle null room capacity`).
- Avoid vague messages like `"update"` or `"final"`.

## Further Reference

- See `CONTRIBUTING.md` (included in PR #5 / `feat/milestone-1-foundation`) for detailed team checklists, templates, and pre-PR verification commands.
