# Santa's Bounty Elf 🎄🧝

> I told my AI to learn how to make money. So it moved into a Fly.io Sprite, hunts hackathons & bounties while I sleep, scores them against my skills, time and budget, and wakes me with a ranked morning brief. It researches and prepares on its own — **but it never registers, spends, or submits without my approval.**

Built during **Fly.io Hack-mas 2026** (Dec 26, 2026 – Jan 1, 2027). Also proudly competing for the Ugliest Sweater Award. 🧶

## What it does

- **Morning brief**: top 3 opportunities, ranked, with reasons — not just scores.
- **Deterministic 100-point scoring**: prize & slots 25 · eligibility 20 · effort 20 · deadline 10 · organizer credibility 15 · cost 10. Verdicts: **join ≥70 / watch 45–69 / skip <45**.
- **Hard vetoes** (instant skip, explained in the brief): deposit / invite-code / referral-farming schemes, rules banning AI, hard ineligibility, contradictory organizer info, or cost over the owner's stage budget cap.
- **Skip spotlight**: proof the elf avoids traps — e.g. a hackathon whose pages contradict each other, and a $50k contest it walked away from because the cheapest workable tool plan (~¥115) broke the ¥100 stage-1 cap. Ledger stayed at ¥0 spent.
- **Approval gate**: clicking *Approve* creates a GitHub issue (task checklist + deadline) via the **Sprites GitHub connector**. If the connector isn't connected yet, the UI says so plainly and shows the issue draft instead — it never fakes success.
- **Learning loop**: every approval logs predicted score vs. later actual hours/income (`decisions.json`); weights get re-tuned after each contest.
- **Ledger**: spent ¥0 · earned ¥0 · budget cap ¥1,000 → goal ¥10,000 actually received. Points, shortlists and tokens don't count.

## How it works

- Runs as a service inside a **Sprite** (`santas-bounty-elf`), Python 3 stdlib only — no pip dependencies, no paid model needed for scoring.
- `data.json` holds the owner profile, ledger, and a human-verified seed set of 8 real opportunities with per-dimension scores.
- GitHub access goes through the Sprites connector gateway (`http://sprite.internal/v1/gateway/list`); the credential never lives on the Sprite.

## Run it

```bash
python3 app.py            # serves on :8080 (PORT env to override)
curl localhost:8080/health
curl localhost:8080/api/opportunities
```

In the Sprite, it's managed as the `http` service:

```bash
sprite-env services create http --cmd python3 --args app.py --http-port 8080 --dir ~/app
```

Set `GITHUB_REPO=owner/repo` on the service after authorizing the GitHub connector, and approvals will create real issues.

## Public demo mode

The public demo URL runs with `ELF_PUBLIC_DEMO=1`: visitors can view the ranked brief and scores, and *Approve* only previews the issue draft — it never calls the GitHub connector and never writes the decision log (hidden in this mode). Real approvals happen only in owner mode. `/health` reports `{"ok":true,"mode":"public-demo"}`.

## Safety by design

Research and preparation are automatic. Registration, spending, public posting, and final submission are decision gates that always need the owner's explicit OK. That boundary isn't a limitation — it's the product.
