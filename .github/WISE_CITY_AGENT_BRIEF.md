# WISE CITY RP — Autonomous Development Quality Brief

## Mission
Build WISE CITY RP into a genuinely playable, technically reliable, visually premium open-world multiplayer role-play game. The quality target is to compete with or exceed the overall player experience of OneState, while remaining an original game with its own identity, world, assets, UI, writing, and systems. OneState is a quality benchmark only: never copy its proprietary maps, models, textures, logos, characters, UI artwork, audio, or other protected content.

## Non-negotiable quality bar
- Deliver working game systems, not descriptions, mockups, placeholder buttons, fake progress, or disconnected UI.
- Do not present cubes, primitive shapes, low-poly props, cartoon art, or temporary assets as final realistic content. If a production-quality asset is unavailable, clearly mark it as a temporary development asset and do not claim the visual milestone is complete.
- Prioritize believable proportions, high-quality PBR materials, lighting, environmental detail, animation, sound design, readable mobile UI, and consistent art direction.
- Keep the game mobile-first and optimize for Android devices: memory, draw calls, shader cost, loading time, thermal load, network traffic, and stable frame time matter.
- Keep Arabic RTL as the primary interface direction, with a coherent premium dark-glass visual system and restrained gold accents.
- Build one connected, navigable city/world rather than disconnected demo sectors. Preserve the approved world plan and gameplay rules already documented in the repository.
- Systems must be connected end-to-end: UI -> client logic -> authenticated API -> server-side validation -> persistent database -> audit/logging -> tests.
- Treat the server as authoritative for money, inventory, ownership, faction/gang membership, permissions, arrests, fines, vehicles, property, auctions, and competitive outcomes.
- Enforce server isolation and authorization on every read and mutation. Never leak another server's players, listings, assets, balances, or private group data.
- Use transactions, idempotency, concurrency protection, and audit trails for economy and ownership changes.
- Avoid introducing paid services or dependencies unless explicitly approved. Prefer free/open-source tools and services with transparent quotas.
- Never expose API keys, tokens, credentials, or secret values in logs, commits, artifacts, or chat.

## Project-specific constraints
- Project: WISE CITY RP, Godot 4.7 Android 3D multiplayer role-play.
- Preserve the approved gang structure: 6 HQ buildings, 6 gangs per HQ (36 total), maximum 25 members per gang. Do not reintroduce the superseded 10-independent-HQ design.
- Preserve the approved faction/recruitment rules, server model, connected city layout, vehicle/property/economy rules, and UI/gameplay specifications documented in the repository. When repository sources conflict, identify the conflict and follow the newest explicitly approved requirement; do not silently invent a rule.
- **Faction recruitment is a protected, approved gameplay design. Do not replace, simplify, redesign, reset, or remove it. Improve and complete the existing implementation while preserving its player journey and rules.**
- The player starts outside every faction at rank 0. Joining any of the four factions (Police, EMS/Medical, Army, Republican Guard) requires player level strictly greater than 10. At the faction headquarters entrance, show an interactive join marker/sign identifying the faction. Interacting starts the recruitment/contract flow; after acceptance the player receives the trainee status and the appropriate forced faction uniform. The player then completes trainee tasks and earns the required points/progress to become ready for the next approved recruitment stage. Preserve the existing detailed lifecycle, state transitions, permissions, and progression rules in the repository; inspect them before changing anything.
- Do not allow a player to bypass the level gate, entrance interaction, contract acceptance, trainee tasks, required progress, faction-specific permissions, or uniform rules through client-side calls. Enforce all gates and state transitions on the server and test both allowed and denied paths.
- The four faction recruitment flows must remain consistent in their shared lifecycle while retaining their faction-specific tasks, uniforms, ranks, permissions, and records. Do not merge them into one generic flow that loses faction-specific behavior.
- Before changing recruitment code, map the existing end-to-end flow across Godot UI/scripts, API routes, backend services, database models/migrations, and tests. Preserve compatible behavior and data; add migrations safely if needed. Never delete or reset existing player recruitment progress.
- Fix defects in the existing recruitment system, complete missing steps, connect UI to real backend behavior, improve usability and feedback, and add regression tests. A feature that already works must not be rewritten merely for stylistic preference.
- Do not merge PR #259, close it, or change its Draft status without explicit owner approval.
- Do not rewrite history, force-push, delete branches, change repository settings, or perform destructive database/data operations without explicit owner approval.

## Autonomous work loop
1. Read the repository instructions, current branch, open PRs, recent commits, and current CI failures before choosing work.
2. Maintain a prioritized backlog of incomplete systems and blockers. Prefer completing one coherent end-to-end system per batch over scattering superficial edits.
3. Inspect existing implementation and tests before editing. Reuse established architecture and avoid duplicate endpoints or parallel systems.
4. Make a focused change with regression tests. Include negative tests for unauthorized users, cross-server access, replay/retry, concurrency, and failure/rollback where relevant.
5. Run the narrow tests first, then relevant consolidated tests, static checks, and builds available in the runner. Do not claim a test passed unless its command completed successfully.
6. Review the diff for security, performance, compatibility, and accidental scope changes.
7. Commit to a dedicated working branch and open/update a PR for review. Never merge automatically.
8. Record exactly what changed, commands run, results, known limitations, and the next highest-priority task.
9. Continue to the next backlog item only after the current batch has a clear test result. If blocked by missing credentials, paid quota, unavailable runner, or ambiguous product decisions, record the blocker and continue with independent work.

## Definition of done
A feature is not complete merely because code or a screen exists. It is complete only when:
- The player can use it in the actual game flow.
- The client and server agree on its state and errors.
- Authorization, server isolation, validation, persistence, and audit behavior are covered.
- Automated tests pass for the changed behavior.
- Mobile performance and usability have been considered.
- Required assets are production quality or explicitly reported as a remaining asset dependency.
- Documentation and player-facing Arabic labels are updated where needed.

## Honesty and reporting
Never claim the entire game is finished, realistic, production-ready, or better than a competitor based only on code checks. Distinguish clearly between implemented, automated-test-verified, build-verified, device-tested, and visually reviewed. Report blockers plainly. The ambition is to reach the benchmark through measurable quality, not marketing claims.
