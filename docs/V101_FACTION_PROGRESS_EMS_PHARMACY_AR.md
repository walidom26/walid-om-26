# V101 — EMS progression, faction service points and public pharmacy

## Status and scope
This document records the next approved gameplay specification. It does not claim that the Godot client, live backend, Android build, or public pharmacy purchase flow is already implemented. V41 exposes faction progression. The newer V102 policy uses cumulative faction payroll XP plus unique tasks completed during the current rank stage; service points remain a separate performance ledger and do not gate promotions.

## 1. Canonical EMS rank permissions (zero-based ranks 0–13)
- Rank 0: may sell/issue blood bags through the authorized EMS counter and perform basic support tasks.
- Rank 1: same blood-bag counter access, plus basic patient assistance.
- Rank 2: may begin standard treatment using the required treatment supplies.
- Rank 3: advanced medical support tasks under the required training/supervision.
- Rank 4: may sell/dispense approved medicines through the EMS medicine counter and perform authorized hospital tasks.
- Rank 5: unlocks emergency dispatch duty and ambulance callouts, subject to emergency-driving and field-response training.
- Ranks 6–8: advanced treatment, stabilization, revival and procedures only when the member has the matching server-recorded certification and required consumables.
- Ranks 9–10: clinical/team supervision and department operations.
- Ranks 11–13: faction leadership and medical governance according to existing leadership permissions.

Rank alone never bypasses medical certification, stock checks, duty status, patient proximity, cooldowns, or server approval. A medicine/blood-bag sale is a player-facing commerce transaction; EMS free-issue stock for faction duties remains a separate inventory and must never be charged to the player.

## 2. Legacy service-point reference (not a promotion requirement)
Use the same moderate progression curve for Police, Army, Republican Guard and EMS. Rank 0 starts at 0 points; points are cumulative and are not spent when promoted.

| Rank | Cumulative points |
|---:|---:|
| 0 | 0 |
| 1 | 30 |
| 2 | 80 |
| 3 | 150 |
| 4 | 240 |
| 5 | 350 |
| 6 | 480 |
| 7 | 630 |
| 8 | 800 |
| 9 | 990 |
| 10 | 1,200 |
| 11 | 1,440 |
| 12 | 1,710 |
| 13 | 2,010 |

This historical service-point curve is retained only for performance/economy reference. It is not used to decide promotion eligibility. Use the newer cumulative faction XP thresholds and per-rank-stage unique task counts in `V102_FACTION_TASK_BASED_PROMOTION_AR.md`.

## 3. Task awards and performance quality
Award points only after a server-verified task completion. Suggested base awards:
- Short routine task: 5 points.
- Standard field task: 10 points.
- Multi-step/long task: 15 points.
- Coordinated high-responsibility operation: 20 points.
- Approved practical training: 10 points, once per course completion cycle.

Quality modifier is bounded and must not create an exploit: clean completion with all objectives and no avoidable incident receives the full award; partial but valid completion receives 50%; failed, cancelled, duplicate, fabricated, AFK, or unauthorized reports receive 0. Do not multiply points for repeated submissions. A task's source ID must be unique in the ledger.

Examples of faction task families:
- Police: patrol checkpoints, verified traffic stops, lawful arrests, evidence handling, dispatch response and supervised training.
- Army: base security, convoy escort, logistics delivery, perimeter patrol and approved drills.
- Republican Guard: protected-person escort, government-site security, convoy protection, checkpoint duty and drills.
- EMS: blood-bag counter shifts, patient treatment, hospital support, medicine counter shifts, dispatch responses, ambulance callouts, stabilization and certified procedures.

Each task defines its own faction, minimum rank, unit/training requirements, point value, duty requirement, completion evidence and cooldown. Points are awarded by the server, never supplied by the client.

## 4. Promotion readiness and professional performance
Service points are not a promotion gate. The promotion recommendation checks:
- active membership in the same faction and current server;
- verified duty/task history over a reasonable recent period;
- required training/certificates for the next rank;
- acceptable conduct record and no active disqualifying suspension;
- the required unique tasks completed at the current rank, including minimum task-source variety;
- leadership approval under existing rank 13/12/11 authority rules.

Do not auto-promote. At the threshold show: «مستوفٍ للنقاط — بانتظار قرار القيادة». The authorized leader submits the promotion; the server rechecks all conditions and writes an audit record with actor, target, old/new rank, faction XP, unique task counts, reason and timestamp. Reprimands should affect promotion eligibility through the existing disciplinary policy, not erase earned service points.

## 5. Public pharmacy purchases — separate from EMS faction stock
Create a public pharmacy flow distinct from EMS free-issue inventory:
1. Player opens a pharmacy counter and sees medicine name, use description, price, stock availability and purchase limit.
2. Server validates item availability, player wallet balance, per-item limit and purchase cooldown.
3. A single atomic transaction deducts the price and decrements public pharmacy stock; on any failure neither change is committed.
4. Successful purchase adds the item to the player's personal inventory and writes a transaction receipt.
5. Prevent duplicate requests with an idempotency key; validate prices and quantities from server catalog only.
6. Restock is managed by a controlled stock process with audit history. Do not let the client set prices, stock, wallet balance or inventory quantity.
7. EMS faction warehouse stock remains free for authorized duty use and is not interchangeable with public pharmacy stock.

## 6. UI and player feedback
Use the original WISE CITY RP dark-glass and gold visual identity. The EMS panel shows rank, role unlocks, training locks, current faction XP, next XP threshold, remaining unique tasks, task quality and a concise promotion checklist. Pharmacy UI uses clear product cards and a simple purchase confirmation, with no misleading disabled items or fake stock.

## 7. Acceptance checks before marking implemented
- EMS rank gates match the zero-based table above.
- Rank 0/1 blood-bag access, rank 2 treatment, rank 4 medicine sales, rank 5 emergency dispatch are enforced server-side.
- Medical procedures require certifications, supplies, proximity, duty and cooldowns.
- All four factions use the same cumulative thresholds and server-only award ledger.
- Duplicate task completion and duplicate pharmacy purchase requests cannot grant items or points twice.
- Public pharmacy stock, player wallet and personal inventory update atomically.
- EMS free-issue stock cannot be sold as public pharmacy stock or charged to EMS members.
- Tests cover rank boundaries, invalid training, stock depletion, insufficient funds, concurrent purchases, duplicate requests and manual promotion authorization.
- Godot parser/runtime, backend suite, live service and Android device tests must be reported separately; source-level checks alone do not count as device verification.
