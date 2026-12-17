# WISE CITY RP — Quick Actions Acceptance Batch (V72)

## Delivered in this batch

- Added a dedicated **الإنعاش** action to the EMS quick-action dock.
- The action is rank-gated in the menu and uses the existing authenticated EMS revival API path.
- Added regression contracts for the complete quick-action security boundary:
  - same live room;
  - fresh position samples for both players;
  - server-verified 12-metre proximity;
  - official-faction invitation rank threshold (public ranks 10–13);
  - document request consent and revalidation of the issuing member's faction and duty;
  - EMS seller duty, inventory, buyer balance and two-sided wallet ledger settlement;
  - serialized medical-sale acceptance.

## Existing action coverage retained

- All-player emotes and interaction menu.
- Police / Army / Republican Guard document requests, with explicit target consent.
- Police and Republican Guard restraint, fines and custody actions.
- Official faction invitations with target acceptance.
- Gang invitations and threat notice.
- EMS treatment, revival and consent-based medical item offers.

## Verification boundary

The added Python checks are static source-contract tests. They do **not** prove a Godot runtime session, successful Android touch interaction, live multiplayer proximity, or real production database settlement. Those remain CI/runtime and physical-device acceptance requirements. Do not mark the feature production-ready solely because static checks pass.
