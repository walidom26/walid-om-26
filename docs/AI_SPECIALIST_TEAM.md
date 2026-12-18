# WISE CITY RP — Specialist roster (46 profiles)

This roster contains reusable GitHub Copilot custom-agent profile files under `.github/agents/`. These files define focused roles and instructions; they do **not** launch agents, create independent workers, or run in the background by themselves.

## Leadership, architecture and integration
- WISE CITY Lead — `wise-city-lead.agent.md`
- Godot Core Engineer — `godot-core.agent.md`
- Integration & PR Reviewer — `integration-review.agent.md`
- Database & Data Migration Engineer — `database-data.agent.md`
- Build & Import Pipeline Engineer — `build-import.agent.md`
- Reliability & Observability Engineer — `observability.agent.md`
- Release & Product Quality Manager — `release-product.agent.md`

## Gameplay, factions and player services
- Gameplay Systems Engineer — `gameplay-systems.agent.md`
- Factions & Command Engineer — `factions-command.agent.md`
- Army & Republican Guard Specialist — `army-guard.agent.md`
- Police & Justice Systems Engineer — `police-law.agent.md`
- EMS & Medical Gameplay Engineer — `ems-medical.agent.md`
- Gangs & Territory Engineer — `gangs-territory.agent.md`
- Jobs & Mission Designer — `jobs-missions.agent.md`
- Racing & Live Events Engineer — `racing-events.agent.md`
- Administration & Moderation Engineer — `admin-tools.agent.md`
- NPC & Pedestrian AI Engineer — `npc-ai.agent.md`
- Character Animation & Rigging Engineer — `animation-character.agent.md`
- Interiors & Interaction Engineer — `interiors-interaction.agent.md`

## Accounts, networking and online services
- Account & Identity Engineer — `account-identity.agent.md`
- Character Creation Engineer — `character-creator.agent.md`
- Server Browser & Sharding Engineer — `server-selection.agent.md`
- OAuth & Provider Integration Engineer — `authentication-oauth.agent.md`
- Voice & Proximity Chat Engineer — `voice-proximity.agent.md`
- Realtime Network Synchronization Engineer — `network-sync.agent.md`
- Backend & Multiplayer Engineer — `backend-multiplayer.agent.md`
- Anti-Cheat & Abuse Engineer — `anti-cheat.agent.md`
- Privacy & Data Governance Reviewer — `privacy-compliance.agent.md`

## World, vehicles and economy
- World & Level Design Engineer — `world-map.agent.md`
- Map, GPS & Navigation Engineer — `map-gps.agent.md`
- Environment & Weather Engineer — `environment-weather.agent.md`
- Vehicles & Economy Engineer — `vehicles-economy.agent.md`
- Vehicle Physics & Handling Engineer — `vehicle-physics.agent.md`
- Vehicle Catalog & Licensing Engineer — `vehicle-catalog.agent.md`
- Fuel, Repair & Garage Engineer — `fuel-garage.agent.md`
- Housing & Property Engineer — `housing-property.agent.md`
- Businesses & Shops Engineer — `businesses-shops.agent.md`

## Art, audio and player experience
- 3D Assets & Visual Quality Auditor — `art-assets.agent.md`
- Audio & Sound Design Engineer — `audio-mix.agent.md`
- Arabic UI/UX Engineer — `ui-arabic.agent.md`
- Localization & RTL Quality Engineer — `localization.agent.md`
- Mobile Accessibility Engineer — `accessibility.agent.md`

## Quality, security and delivery
- Security & Authority Reviewer — `security-review.agent.md`
- QA & Test Automation Engineer — `qa-automation.agent.md`
- Android Performance Engineer — `android-performance.agent.md`
- CI & Release Engineer — `ci-release.agent.md`

## Working rules
1. Inspect current implementation and open pull requests before proposing edits.
2. Assign bounded tasks with explicit acceptance criteria and file ownership.
3. Require code changes, tests, logs and commit references; plans alone do not count as completion.
4. Keep money, inventory, ranks, ownership, movement, custody and rewards server-authoritative.
5. Preserve the connected 9 × 8.5 km world target, Arabic RTL, Android performance constraints, six NPC showroom categories and player-to-player used-car market.
6. Use only assets with verifiable licenses; never copy proprietary OneState assets or branding.
7. Never weaken tests, claim unrun checks passed, or merge failing/unverified changes.
8. Avoid paid infrastructure and services unless the project owner explicitly approves them.

## Activation limitation
Custom-agent profile files are reusable instructions, not active workers. GitHub Copilot cloud-agent execution and custom-agent features require an eligible plan. On a free/mobile-only workflow, these profiles can guide work when an eligible agent environment is available, but they do not provide a free always-on parallel AI team. Work can still be carried out through repository edits and GitHub Actions, with each change reviewed and tested.
