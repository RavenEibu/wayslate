---
name: create-verification
description: Generate a local end-to-end verification skill for a project or service that has no automated real-behavior tests (startup, health check, driving it as a user, evidence and cleanup). Only when the user asks, for example "create verification for this repo".
disable-model-invocation: true
---

# Create a verification skill

Every serious project needs a reproducible way to start the real app/CLI/service, exercise it as a user and capture verifiable evidence.

## Steps

1. **Survey the repository.**
   - **Surface:** web UI, CLI/TUI, API, daemon or library.
   - **Startup:** the real start command from a clean state, ports, variables and seed data.
   - **Control:** how to drive it programmatically (HTTP/curl, PTY/tmux, Playwright, direct CLI).
   - **Evidence and isolation:** logs, outputs, exit codes or screenshots; confirm it can run isolated without clobbering active sessions.
2. **Write the local skill** (in `.agents/skills/verify-<app>/SKILL.md` or the project's skills directory) with:
   - **Launch** (exact command and a real ready signal, not just an open port) and **Teardown** (kill only the PID/unit that was launched).
   - **Doctor** (quick health/version/port check before running).
   - **Drive & Evidence** (a real walk through 3 to 5 main flows in `features/`, without internal mocks, saving evidence outside the code).
3. **Test the skill before handing it over.** Run launch, doctor, at least one full real flow and teardown end to end, and check the evidence survived teardown. A generated skill that was never run is a draft, not a deliverable. For static web pages, also verify a narrow viewport (320-390 px) with scripting disabled and confirm that primary navigation links are visible, not just present in the DOM.

Adapted from `create-verification-skill` (cursor/plugins, pstack, MIT).
