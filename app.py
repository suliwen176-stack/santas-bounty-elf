#!/usr/bin/env python3
"""Santa's Bounty Elf — a personal agent that lives in a Fly.io Sprite,
hunts hackathons/bounties, scores them deterministically (100 pts),
and never registers, spends, or submits without owner approval.
Python stdlib only. Built during Hack-mas 2026 (Dec 26 - Jan 1).
"""
import json, os, html, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = json.load(open(os.path.join(BASE, "data.json"), encoding="utf-8"))
LOG_PATH = os.path.join(BASE, "decisions.json")
WEIGHTS = {"prize": 25, "eligibility": 20, "effort": 20, "deadline": 10, "credibility": 15, "cost": 10}
GATEWAY_LIST = "http://sprite.internal/v1/gateway/list"
GITHUB_REPO = os.environ.get("GITHUB_REPO", "")  # e.g. owner/repo, set after connector auth
# Public demo mode (ELF_PUBLIC_DEMO=1): visitors can view rankings/scores and
# preview an issue draft, but Approve NEVER calls the GitHub connector and
# NEVER writes the decision log. Owner mode (default) keeps real behavior.
PUBLIC_DEMO = os.environ.get("ELF_PUBLIC_DEMO", "") == "1"

def score(opp):
    total = sum(min(opp["scores"].get(k, 0), w) for k, w in WEIGHTS.items())
    if opp.get("vetoes"):
        verdict = "skip"
    elif total >= 70:
        verdict = "join"
    elif total >= 45:
        verdict = "watch"
    else:
        verdict = "skip"
    return total, verdict

def ranked():
    out = []
    for o in DATA["opportunities"]:
        t, v = score(o)
        out.append({**o, "total": t, "verdict": v})
    return sorted(out, key=lambda x: (x["verdict"] == "skip", -x["total"]))

def log_decision(entry):
    log = []
    if os.path.exists(LOG_PATH):
        try: log = json.load(open(LOG_PATH, encoding="utf-8"))
        except Exception: log = []
    entry["ts"] = datetime.now(timezone.utc).isoformat()
    log.append(entry)
    json.dump(log, open(LOG_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return log

def read_log():
    if os.path.exists(LOG_PATH):
        try: return json.load(open(LOG_PATH, encoding="utf-8"))
        except Exception: return []
    return []

def github_connection():
    """Return gateway_base_url if GitHub connector is connected to this Sprite, else None."""
    try:
        with urllib.request.urlopen(GATEWAY_LIST, timeout=5) as r:
            payload = json.load(r)
    except Exception:
        return None
    for c in payload.get("connections", []) or []:
        if c.get("provider") == "github" and c.get("gateway_base_url"):
            return c["gateway_base_url"].rstrip("/")
    return None

def issue_draft(opp):
    t, v = score(opp)
    return (f"Title: [{v.upper()} {t}/100] {opp['name']} — deadline {opp['deadline']}\n\n"
            f"Prize: {opp['prize']}\nWhy: {opp['reason']}\n"
            f"Estimated effort: ~{opp['est_hours']}h · Estimated cost: ¥{opp['est_cost_cny']}\n\n"
            f"Checklist:\n- [ ] Re-verify official rules & eligibility\n"
            f"- [ ] Confirm budget (stage-1 cap ¥100) with owner\n"
            f"- [ ] Build MVP\n- [ ] Record demo\n"
            f"- [ ] Owner approval before any registration / spending / submission\n")

def approve(opp):
    """Approval gate: only creates a GitHub issue if connector connected + repo set.
    Otherwise returns an honest not-connected state with a draft. Never fakes success."""
    draft = issue_draft(opp)
    if PUBLIC_DEMO:
        # Hard gate: no connector call, no decision-log write in public mode.
        return {"status": "public_demo_draft",
                "message": "Public demo mode: this is the issue draft the elf would create for its owner. Nothing was created and nothing was logged — real approvals only happen in owner mode.",
                "draft": draft}
    gw = github_connection()
    if not gw:
        result = {"status": "connector_not_connected",
                  "message": "GitHub connector is not connected yet. Owner must authorize it in the Fly.io dashboard. Issue draft generated below — nothing was created.",
                  "draft": draft}
    elif not GITHUB_REPO:
        result = {"status": "repo_not_set",
                  "message": "GitHub connector connected, but GITHUB_REPO env is not set on the service. Issue draft generated below.",
                  "draft": draft}
    else:
        body = json.dumps({"title": draft.split("\n")[0].replace("Title: ", ""),
                           "body": "\n".join(draft.split("\n")[2:])}).encode()
        req = urllib.request.Request(f"{gw}/repos/{GITHUB_REPO}/issues", data=body,
                                     headers={"Content-Type": "application/json", "Accept": "application/vnd.github+json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                created = json.load(r)
            result = {"status": "issue_created", "message": "GitHub issue created via Sprites connector.",
                      "issue_url": created.get("html_url"), "draft": draft}
        except Exception as e:
            result = {"status": "issue_failed", "message": f"Connector call failed: {e}. Draft kept below.", "draft": draft}
    t, v = score(opp)
    log_decision({"type": "approval", "opportunity": opp["id"], "predicted_score": t,
                  "verdict": v, "result": result["status"], "actual_hours": None, "actual_income_cny": None})
    return result

CSS = """
body{font-family:'Comic Sans MS','Chalkboard SE',cursive,sans-serif;background:repeating-linear-gradient(45deg,#0a5c2e 0 40px,#c0392b 40px 80px,#f7e017 80px 90px);margin:0;padding:24px;color:#222}
.wrap{max-width:920px;margin:auto;background:#fff8e7;border:8px dashed #c0392b;border-radius:24px;padding:28px;box-shadow:0 0 0 6px #0a5c2e,0 12px 40px rgba(0,0,0,.5)}
h1{color:#c0392b;text-shadow:2px 2px #f7e017;font-size:42px;margin:0}
h2{color:#0a5c2e;border-bottom:4px dotted #c0392b;padding-bottom:6px}
.card{background:#fff;border:3px solid #0a5c2e;border-radius:16px;padding:16px;margin:12px 0}
.skip{border-color:#999;background:#f2f2f2}
.badge{display:inline-block;padding:2px 12px;border-radius:999px;color:#fff;font-weight:bold}
.join{background:#0a5c2e}.watch{background:#e67e22}.skipb{background:#888}
.score{font-size:34px;font-weight:bold;color:#c0392b}
button{background:#c0392b;color:#fff;border:3px solid #f7e017;border-radius:999px;padding:10px 22px;font-size:16px;cursor:pointer;font-family:inherit}
button:hover{background:#0a5c2e}
table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:6px 8px;text-align:left}
pre{background:#222;color:#7CFC00;padding:14px;border-radius:12px;white-space:pre-wrap}
.ledger{font-size:20px;background:#f7e017;border-radius:12px;padding:12px;text-align:center;font-weight:bold}
.small{color:#555;font-size:14px}
"""

def opp_card(o, approve_btn=True):
    dims = " · ".join(f"{k} {o['scores'][k]}/{w}" for k, w in WEIGHTS.items())
    veto = "".join(f"<p>🚫 <b>Hard veto:</b> {html.escape(v)}</p>" for v in o.get("vetoes", []))
    label = "✅ Approve (public demo) — preview issue draft" if PUBLIC_DEMO else "✅ Approve — create GitHub issue"
    btn = f'<form method="post" action="/approve?id={o["id"]}"><button>{label}</button></form>' if approve_btn and o["verdict"] != "skip" else ""
    return f"""<div class="card {'skip' if o['verdict']=='skip' else ''}">
<span class="score">{o['total']}</span>/100 <span class="badge {'skipb' if o['verdict']=='skip' else o['verdict']}">{o['verdict'].upper()}</span>
<h3>{html.escape(o['name'])}</h3>
<p>🏆 {html.escape(o['prize'])} · ⏰ Deadline {html.escape(o['deadline'])} · ⏳ ~{o['est_hours']}h · 💸 est. ¥{o['est_cost_cny']}</p>
<p>{html.escape(o['reason'])}</p>{veto}<p class="small">{dims}</p>{btn}</div>"""

def page(result=None):
    ops = ranked()
    top3 = [o for o in ops if o["verdict"] != "skip"][:3]
    skips = [o for o in ops if o["verdict"] == "skip"]
    led = DATA["ledger"]; log = [] if PUBLIC_DEMO else read_log()
    if PUBLIC_DEMO:
        gh_state = "🧪 PUBLIC DEMO MODE — rankings and scores are live; Approve only previews an issue draft. Visitors cannot create GitHub issues or write the decision log; that only happens in owner mode via the Sprites GitHub connector."
    else:
        gh = github_connection()
        gh_state = "🟢 GitHub connector connected" if gh else "🟡 GitHub connector not connected yet — approvals generate an issue draft instead of creating one."
    result_html = ""
    if result:
        result_html = f"""<div class="card"><h2>Approval result: {html.escape(result['status'])}</h2>
<p>{html.escape(result['message'])}</p>
{f'<p><a href="{html.escape(result["issue_url"])}">{html.escape(result["issue_url"])}</a></p>' if result.get('issue_url') else ''}
<pre>{html.escape(result['draft'])}</pre></div>"""
    if PUBLIC_DEMO:
        log_rows = '<tr><td colspan="4">Decision log is owner-only and hidden in public demo mode.</td></tr>'
    else:
        log_rows = "".join(f"<tr><td>{html.escape(str(e.get('ts',''))[:19])}</td><td>{html.escape(str(e.get('opportunity','')))}</td><td>{e.get('predicted_score','')}</td><td>{html.escape(str(e.get('result','')))}</td></tr>" for e in log[-10:]) or '<tr><td colspan="4">No decisions logged yet — approve one above.</td></tr>'
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Santa's Bounty Elf</title><style>{CSS}</style></head><body><div class="wrap">
<h1>🎄 Santa's Bounty Elf 🧝</h1>
<p><b>I hunt hackathons &amp; bounties while my owner sleeps, score them against their skills, time and budget — and I never register, spend, or submit without approval.</b></p>
<p class="small">{gh_state}</p>
<div class="ledger">💰 Ledger: spent ¥{led['spent_cny']} · earned ¥{led['earned_cny']} · budget cap ¥{led['budget_cap_cny']} → goal ¥{led['goal_cny']} (only money actually received counts)</div>
{result_html}
<h2>🌅 Morning brief — top 3</h2>{''.join(opp_card(o) for o in top3)}
<h2>📋 Full ranked list</h2>{''.join(opp_card(o) for o in ops)}
<h2>🚫 Skip spotlight — the elf avoids traps</h2>{''.join(opp_card(o, approve_btn=False) for o in skips)}
<h2>🔁 Learning loop — predictions vs reality</h2>
<p>Every approval logs the predicted score; after each contest we record actual hours/income and re-tune the weights. Santa Auditions was predicted tempting but vetoed on cost — ledger stayed ¥0.</p>
<table><tr><th>When (UTC)</th><th>Opportunity</th><th>Predicted</th><th>Result</th></tr>{log_rows}</table>
<p class="small">Scoring: prize 25 · eligibility 20 · effort 20 · deadline 10 · credibility 15 · cost 10. Join ≥70, watch 45–69, skip &lt;45 or any hard veto (deposit/invite-code schemes, AI banned, hard ineligibility, contradictory organizer info, over budget cap). Deterministic rules — no paid model needed. Living in a Fly.io Sprite for Hack-mas 2026. 🧶 Ugliest Sweater Award, here we come.</p>
</div></body></html>"""

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        p = urlparse(self.path)
        if p.path == "/api/opportunities":
            self._send(json.dumps({"opportunities": ranked(), "ledger": DATA["ledger"],
                                   "mode": "public-demo" if PUBLIC_DEMO else "owner",
                                   "github_connected": False if PUBLIC_DEMO else bool(github_connection())}, ensure_ascii=False), "application/json")
        elif p.path == "/health":
            self._send(json.dumps({"ok": True, "mode": "public-demo" if PUBLIC_DEMO else "owner"}), "application/json")
        else:
            self._send(page(), "text/html; charset=utf-8")
    def do_POST(self):
        p = urlparse(self.path)
        if p.path == "/approve":
            oid = parse_qs(p.query).get("id", [""])[0]
            opp = next((o for o in DATA["opportunities"] if o["id"] == oid), None)
            if not opp:
                self._send(page({"status": "not_found", "message": "Unknown opportunity.", "draft": ""}), "text/html; charset=utf-8")
            else:
                self._send(page(approve(opp)), "text/html; charset=utf-8")
        else:
            self.send_response(404); self.end_headers()
    def _send(self, body, ctype):
        b = body.encode()
        self.send_response(200); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(f"Santa's Bounty Elf listening on {port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
