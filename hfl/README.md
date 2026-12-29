# HFL — First Light Keeper

*An AI companion that grows a living world around you.*

HFL is a personal agent that remembers what makes you curious, helps you
explore the unknown, and grows a persistent creative world — **First Light
City （初光之城）** — around you. No streaks, no rankings, no tasks you must
finish. You don't work for the AI; the Keeper works for your curiosity.

Adapted and extended during **Fly.io Hack-mas 2026** (Dec 26, 2026 – Jan 1, 2027).

## How it works

```
You ──► First Light City (web UI, Python stdlib, one file)
              │  running in a Fly.io Sprite (santas-bounty-elf-hfl)
              ▼
        Keeper agent logic
        ├─ memory: interests you explicitly consent to save
        ├─ exploration: deterministic keyword/rule recommendations
        └─ creation studio: drafts → edits → versioned works
              │
              ▼  Sprites connector gateway (credential held by Fly,
                 never enters the Sprite)
        GitHub repo ── hfl/state.json  (memories + creations, versioned by git)
```

### The connector is the memory

Long-term memory does **not** live in the Sprite. Every memory and creation
is written through the **Sprites GitHub connector** gateway
(`http://sprite.internal/v1/gateway/list` discovery, then the connection's
`gateway_base_url`) into `hfl/state.json` in this repo via the GitHub
Contents API. The Sprite only knows the gateway URL; the GitHub token stays
in Fly's control plane.

Consequence, and the demo: tell the Keeper an interest → it commits to
GitHub → sleep/restart the Sprite or open a fresh session → press
"Recall fresh from connector" → the Keeper reads the memory back from
GitHub, with its source and timestamp. Session context is never passed off
as long-term memory.

If the connector is unreachable (local dev), state falls back to a local
file and the UI says so. Connector writes are never faked.

### Honesty labels

- **No paid model is called.** Exploration paths come from a transparent
  keyword/rule engine over your saved interests, labeled
  `RULE-BASED DEMO · NO MODEL CALL` in the UI.
- World content is hand-written and labeled **FACT** / **SPECULATION** /
  **GENERATED** (city fiction). No invented science or history.
- Memory is saved only with explicit consent, is viewable in the Memory
  Garden, and can be deleted item by item. The demo repo is public, so the
  UI warns: no secrets.

## The world

First Light City opens with a concrete opportunity, not a tutorial:
today's opening at the Tide Archive, five places with real content
(Golden Record, Antikythera mechanism, mycorrhizal networks,
bioluminescence, the Unfinished Tower), and open creative projects anyone
can join — Golden Record 2026, the Forgotten Knowledge Shelf, a Room in
the Unfinished Tower. Creation loop: idea → editable draft → save →
stable ID + version history → reopen and continue, persisted via the
connector.

## Run it

```bash
PORT=8080 GITHUB_REPO=owner/repo python3 app.py   # stdlib only, zero deps
```

In the Sprite it runs as the `http` service (`restart=always`, port 8080).
Public demo (sandbox mode): https://santas-bounty-elf-hfl-calvc.sprites.app

## Acceptance checklist

See `ACCEPTANCE.md` — PASS / FAIL / NOT TESTED, honestly marked.

### Public judge sandbox

With `HFL_PUBLIC_SANDBOX=1`, the public demo link runs in sandbox mode:
each visitor gets an isolated in-browser session (seeded with one clearly
labeled demo memory), visitor memories/creations never reach the GitHub
connector, and the owner's real memories are neither read nor shown. The UI
banner says so plainly and points to the demo video for real cross-restart
persistence. With the switch off, behavior is owner mode as described above.
