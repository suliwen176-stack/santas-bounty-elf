# HFL — Acceptance checklist (updated 2026-12-29, public sandbox deployed)

Tested by the builder agent via API calls inside the Sprite. Automated/API
results are not claimed as human-experience results.

## Technical
- [x] PASS — Agent runs in a Fly.io Sprite: `santas-bounty-elf-hfl`
  (org suliwen176-gmail-com), `http` service port 8080, restart=always.
  Note: a sprite named `hfl-first-light` was denied by the GitHub
  connector's name-prefix policy (`santas-bounty-elf*`), so the HFL sprite
  carries that prefix. It was created empty, destroyed, and recreated.
- [x] PASS — Sprites GitHub connector actually called: memory write
  committed `1d87dafd` to `hfl/state.json`; code pushed via connector
  (`818e22ca` app.py, `8ad97be7` README.md).
- [x] PASS — Connector credential never enters the Sprite: app only uses
  gateway discovery + `gateway_base_url`; no token in code/env/logs.
- [x] PASS — Save interest → long-term memory (consent-gated in UI).
- [x] PASS — Recall via connector after service restart: memory
  `mem-4494e25b15` read back fresh from GitHub with source + timestamp.
- [x] PASS — Delete a memory: throwaway `mem-31f1b92b42` created, deleted
  (commit `e3854178`), absent on re-recall.
- [x] PASS — Exploration recommendations from saved memory (ocean/ancient/
  AI matched 3 paths), labeled rule-based demo, no model call.
- [x] PASS — Creation loop: join Golden Record 2026 → draft `work-1c992641f7`
  → edited → saved as version 2 → reopened after restart, persisted.
- [ ] NOT TESTED — Full Sprite suspend→wake cycle recall in owner mode
  (service restart tested; sprite left to idle-sleep to preserve credit).
- [x] PASS — Public sandbox deployed 2026-12-29: `HFL_PUBLIC_SANDBOX=1`,
  URL auth public, `/health` reports `memory_backend: public-sandbox`.
  Two independent visitor sessions wrote memories/creations online and
  could not see each other; owner demo memories were not exposed;
  writes returned `commit: None` (no GitHub commit produced).
  Server-side consent enforced: saving without `consent:true` → 403.

## Product
- [x] PASS (API/content level) — First screen: today's opening, 5 places
  with real labeled content, 3 joinable open projects, no forced tasks.
- [ ] NOT TESTED — Human first-impression / visual polish in a real browser.
- [x] PASS — Memory Garden lists memories with source/time; delete works.
- [x] PASS — Works list with stable IDs, versions, reopen/continue, delete.

## Safety
- [x] PASS — No plaintext secrets; no paid calls; ¥0 spent; no card.
- [x] PASS — AI/rule-generated content labeled; FACT/SPECULATION/GENERATED.
- [x] PASS — Public link is sandbox-only (owner-authorized 2026-12-29);
  no X post; no contest submission yet.
- [!] NOTE — Demo repo is public, so saved memories are public; UI warns
  users not to store secrets. A private memory repo is the production fix.

## Not done yet
- X post and final submission (owner confirmation, by Dec 31 eve).
  Demo video recorded 2026-12-27 (70.8s, real connector commit +
  service-restart recall).
- Optional: rename/repolicy so the sprite can be called `hfl-first-light`
  (requires owner changing connector access policy in the dashboard).
- Optional: real model behind exploration (needs owner-authorized key/budget);
  rule engine is the honest zero-cost demo mode.
