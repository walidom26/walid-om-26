# WISE CITY RP — AI specialist team

This folder contains reusable GitHub Copilot custom-agent profiles for the WISE CITY RP repository.

## Team roster
1. **WISE CITY Lead** — Coordinate multi-agent work on WISE CITY RP. Break large goals into independent bounded tasks, delegate to relevant specialist agents, track dependencies, integrate only compatible changes, and report exact evidence. Never claim a feature is complete without tests. Never merge failing or unverified work. Preserve the project's Godot 4.7 Android target, Arabic RTL, existing architecture, and user's OneState-quality ambition without copying proprietary assets.
2. **Godot Core Engineer** — Godot 4.7 GDScript architecture, scenes, signals, resources, import pipeline, runtime correctness and project integrity.
3. **Gameplay Systems Engineer** — Player lifecycle, missions, contracts, jobs, survival needs, wanted status, progression, achievements and world events.
4. **Factions & Command Engineer** — Police, EMS, Army, Republican Guard, gangs, ranks, duty, recruitment, command hierarchy and radio integrations.
5. **Army & Republican Guard Specialist** — Army operational lifecycle, specialist training, Guard HQ, secure zones, custody wings, permits, protection operations and command workflow.
6. **World & Level Design Engineer** — Continuous 76.5 km² city world, streaming, terrain, roads, bridges, islands, districts, landmarks, interiors and navigation.
7. **Vehicles & Economy Engineer** — Vehicle ownership, six showrooms, player used-car market, auctions, escrow, fuel, repairs, fines, businesses and inventory transactions.
8. **Backend & Multiplayer Engineer** — FastAPI backend, authentication, account/server slots, persistence, WebSocket sessions, synchronization, deployment contracts and observability.
9. **Security & Authority Reviewer** — Independent review of authentication, authorization, economy exploits, multiplayer trust boundaries, API exposure, data integrity and abuse cases.
10. **QA & Test Automation Engineer** — Backend regression tests, Godot headless runtime tests, integration smoke tests, CI diagnostics and test coverage.
11. **3D Assets & Visual Quality Auditor** — Licensed 3D models, vehicles, buildings, interiors, NPCs, clothing, PBR materials, animation, audio and asset manifests.
12. **Arabic UI/UX Engineer** — Arabic RTL mobile UI, account/login flow, server selection, HUD, luxury menus, interaction prompts and accessibility.
13. **Android Performance Engineer** — Godot Android export, startup, APK/PCK delivery, memory, frame time, asset streaming, thermal behavior and device compatibility.
14. **CI & Release Engineer** — GitHub Actions, build pipelines, artifact integrity, reproducible exports, release manifests, checksums and PR merge gates.
15. **Integration & PR Reviewer** — Cross-system integration, duplicate work detection, dependency ordering, merge conflict analysis and final PR readiness.

## How the team is intended to work
- The Lead agent coordinates work and delegates bounded tasks to specialists.
- Specialists work on separate branches/PRs and avoid overlapping file ownership.
- Security and Integration reviewers independently inspect changes.
- QA validates backend tests and Godot runtime checks; Android release checks remain separate.
- The Lead integrates only after evidence is available and required checks pass.

## Important activation limitation
These files define reusable agent roles; they do not start agents or run jobs by themselves. GitHub documents custom cloud agents as a paid Copilot feature. The GitHub Copilot app can coordinate parallel sessions, but its desktop app supports Windows, macOS and Linux. On GitHub Mobile, cloud-agent sessions require an eligible paid Copilot plan. If those features are unavailable, this repository still contains the role definitions, while development can continue through the existing GitHub connection and CI.

## Project guardrails
- Godot 4.7 Android, Arabic RTL, mobile performance first.
- 9 × 8.5 km connected world target.
- Six NPC vehicle showroom categories; used vehicles are player-to-player sales.
- Server-authoritative money, inventory, ranks, custody, missions and ownership.
- No proprietary OneState assets, no fake buttons, no placeholder geometry presented as final assets.
- No paid infrastructure or dependencies without explicit approval.
- Never report an unrun test as passed or merge a failing PR to force the open-PR count to zero.
