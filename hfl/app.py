#!/usr/bin/env python3
"""HFL — First Light Keeper.
A personal AI companion that grows a living world around you.

Adapted and extended during Fly.io Hack-mas 2026 (Dec 26, 2026 - Jan 1, 2027).
Runs in a Fly.io Sprite. Long-term memory lives OUTSIDE the Sprite:
every memory and creation is written through the Sprites GitHub connector
gateway into a structured JSON file in a GitHub repo. The GitHub credential
never enters the Sprite — the gateway attaches it. Kill or sleep the Sprite,
start a fresh session, and the Keeper recalls what you told it, with source
and timestamp.

Honesty notes (also shown in the UI):
- No paid model is called. Exploration recommendations come from a
  deterministic, keyword/rule engine and are labeled "rule-based demo".
- World content is hand-written and labeled FACT / SPECULATION / GENERATED.
- If the connector is unreachable (e.g. local dev), state falls back to a
  local file and the UI says so. It never fakes a connector write.

Python standard library only. Zero dependencies.
"""
import base64, copy, hashlib, html, json, os, re, secrets, threading, time, urllib.error, urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BASE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", "8080"))
GITHUB_REPO = os.environ.get("GITHUB_REPO", "suliwen176-stack/santas-bounty-elf")
STATE_PATH = os.environ.get("HFL_STATE_PATH", "hfl/state.json")
LOCAL_STATE = os.path.join(BASE, "state.local.json")
# Public judge mode: when 1, visitor writes NEVER reach the GitHub connector.
# Each browser gets an isolated in-memory session seeded with demo content;
# the owner's real connector-backed memory is not read or exposed either.
PUBLIC_SANDBOX = os.environ.get("HFL_PUBLIC_SANDBOX") == "1"
SANDBOX_TTL = 6 * 3600
_sessions, _sessions_lock = {}, threading.Lock()
GATEWAY_LISTS = ["http://sprite.internal/v1/gateway/list",
                 "https://api.sprites.dev/v1/gateway/list"]

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def new_id(prefix, text):
    return prefix + "-" + hashlib.sha256((text + now() + str(time.time_ns())).encode()).hexdigest()[:10]

# ---------------------------------------------------------------- connector
_gw_cache = {"url": None, "ts": 0}

def github_gateway():
    """Discover the GitHub connector gateway_base_url from inside the Sprite."""
    if time.time() - _gw_cache["ts"] < 60 and _gw_cache["url"]:
        return _gw_cache["url"]
    for url in GATEWAY_LISTS:
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                payload = json.load(r)
        except Exception:
            continue
        for c in payload.get("connections", []) or []:
            if c.get("provider") == "github" and c.get("gateway_base_url"):
                _gw_cache.update(url=c["gateway_base_url"].rstrip("/"), ts=time.time())
                return _gw_cache["url"]
    _gw_cache.update(url=None, ts=time.time())
    return None

def gh(method, path, body=None):
    gw = github_gateway()
    if not gw:
        raise RuntimeError("GitHub connector not reachable from this Sprite")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(gw + path, data=data, method=method,
        headers={"Content-Type": "application/json", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

EMPTY = {"memories": [], "creations": []}
SEED = {"memories": [{"id": "mem-seed-demo",
        "text": "Demo seed: I keep thinking about ancient civilisations and the ocean.",
        "kind": "interest", "created_at": "2026-12-27T00:00:00+00:00",
        "source": "seeded demo memory (sandbox only)"}], "creations": []}

def sandbox_state(session_id):
    """Return (state, is_new) for this visitor's isolated sandbox session."""
    now_ts = time.time()
    with _sessions_lock:
        for k in [k for k, v in _sessions.items() if now_ts - v["ts"] > SANDBOX_TTL]:
            del _sessions[k]
        if session_id and session_id in _sessions:
            _sessions[session_id]["ts"] = now_ts
            return _sessions[session_id]["state"], False
        while len(_sessions) >= 500:  # bound memory: evict least-recently-used session
            del _sessions[min(_sessions, key=lambda k: _sessions[k]["ts"])]
        sid = secrets.token_urlsafe(24)
        _sessions[sid] = {"ts": now_ts, "state": copy.deepcopy(SEED)}
        return _sessions[sid]["state"], sid

def load_state():
    """Return (state, backend, sha). Backend is 'github-connector' or 'local-file'."""
    if github_gateway():
        try:
            f = gh("GET", f"/repos/{GITHUB_REPO}/contents/{STATE_PATH}")
            state = json.loads(base64.b64decode(f["content"]).decode())
            for k in EMPTY: state.setdefault(k, [])
            return state, "github-connector", f["sha"]
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return dict(EMPTY), "github-connector", None
            raise
    if os.path.exists(LOCAL_STATE):
        return json.load(open(LOCAL_STATE, encoding="utf-8")), "local-file", None
    return dict(EMPTY), "local-file", None

def save_state(state, sha, message):
    """Persist state. Returns (backend, commit_url_or_None). Never fakes success."""
    if github_gateway():
        body = {"message": message,
                "content": base64.b64encode(json.dumps(state, ensure_ascii=False, indent=1).encode()).decode()}
        if sha: body["sha"] = sha
        res = gh("PUT", f"/repos/{GITHUB_REPO}/contents/{STATE_PATH}", body)
        return "github-connector", (res.get("commit") or {}).get("html_url")
    json.dump(state, open(LOCAL_STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return "local-file", None

def mutate(message, fn, sandbox=None):
    if sandbox is not None:  # public judge session: memory-only, no connector write
        return fn(sandbox), "public-sandbox", None
    state, backend, sha = load_state()
    result = fn(state)
    backend, commit = save_state(state, sha, message)
    return result, backend, commit

# ------------------------------------------------------------------- world
# Hand-written content. FACT = well-established; SPECULATION = open question;
# GENERATED = fiction of the city itself, labeled as such.
WORLD = {
 "city": "First Light City · 初光之城",
 "event": {
   "title": "Today's Opening — The Tide Archive is unsealing a new shelf",
   "label": "GENERATED",
   "body": "In the fiction of this city, the Tide Archive opens one shelf a day. "
           "Today's shelf holds messages humans sent to the future. One real example "
           "waits inside: the Voyager Golden Record, launched in 1977, still travelling "
           "through interstellar space with sounds and images of Earth.",
   "fact": "FACT: Voyager 1 & 2 launched in 1977 carrying the Golden Record; both are now in interstellar space (NASA)."},
 "places": [
  {"id":"tide-archive","name":"The Tide Archive","cn":"潮汐档案馆","icon":"🌊",
   "hook":"Messages sent to the future — and what they say about the senders.",
   "body":"Time capsules, golden records, cave paintings: every civilisation writes "
          "letters it will never see opened. Start with the Golden Record, then ask: "
          "what would you put on yours?",
   "label":"FACT","note":"The Golden Record (1977) carries greetings in 55 languages, music, and natural sounds."},
  {"id":"gear-garden","name":"The Gear Garden","cn":"齿轮花园","icon":"⚙️",
   "hook":"A 2,000-year-old computer, recovered from a shipwreck.",
   "body":"The Antikythera mechanism predicted eclipses with bronze gears, centuries "
          "before anything like it appears again. What knowledge has your own field "
          "forgotten and re-invented?",
   "label":"FACT","note":"Recovered in 1901 from a Roman-era wreck; dated to roughly the 2nd century BCE."},
  {"id":"dark-forest","name":"The Listening Forest","cn":"聆听之森","icon":"🌲",
   "hook":"Trees trade sugar through fungal networks. How much do they 'talk'?",
   "body":"Mycorrhizal fungi link tree roots and move carbon and nutrients between "
          "plants. Whether this is communication or chemistry is still argued — "
          "a live example of science mid-sentence.",
   "label":"SPECULATION","note":"Nutrient transfer via fungal networks is measured; 'tree talk' interpretations remain contested."},
  {"id":"light-well","name":"The Light Well","cn":"光井","icon":"✨",
   "hook":"Living light: how animals make photons from chemistry.",
   "body":"Bioluminescence evolved independently many times — fireflies, deep-sea "
          "fish, fungi. In the dark ocean it is the rule, not the exception.",
   "label":"FACT","note":"Most deep-sea animals are thought to produce or use bioluminescence."},
  {"id":"unfinished-tower","name":"The Unfinished Tower","cn":"未完之塔","icon":"🗼",
   "hook":"A tower the city refuses to finish — residents add one room each.",
   "body":"This is the city's creation quarter. Every room is someone's work in "
          "progress: a story, a garden plan, a small invention. Yours can be next; "
          "there is no deadline and no ranking.",
   "label":"GENERATED","note":"Fiction of First Light City — the rooms below, however, are real and yours to edit."},
 ],
 "open_projects": [
  {"id":"golden-record-2026","title":"Golden Record 2026","place":"The Tide Archive",
   "body":"Curate 10 sounds/images that represent your life today, with one line each on why.",
   "seed":"My Golden Record 2026\n\n1. (a sound) — why it matters:\n2. (a place) — \n3. (a person, described not named) — \n...\n\nMessage to whoever finds this:"},
  {"id":"forgotten-knowledge","title":"The Forgotten Knowledge Shelf","place":"The Gear Garden",
   "body":"Document one skill or fact your field once knew, lost, and is relearning.",
   "seed":"Forgotten knowledge\n\nWhat it was:\nWho knew it:\nHow it was lost:\nHow it is coming back:"},
  {"id":"room-in-tower","title":"A Room in the Unfinished Tower","place":"The Unfinished Tower",
   "body":"Design one room: what happens there, who it is for, what grows in it.",
   "seed":"My room in the Unfinished Tower\n\nName of the room:\nWhat happens here:\nWho it welcomes:\nWhat is growing:"},
 ]}

# ------------------------------------------------- exploration rule engine
# Deterministic keyword rules. Labeled in the UI as rule-based demo; no model.
PATHS = [
 {"keys":["ocean","sea","tide","water","海洋","海"],"title":"Letters to the Future",
  "why":"You mentioned the sea/water — the Tide Archive is built for exactly that curiosity.",
  "look":"The Golden Record's track list, then one modern time-capsule project.",
  "join":"Start 'Golden Record 2026' in the Creation Studio.","place":"The Tide Archive"},
 {"keys":["history","ancient","civilization","文明","历史","古代"],"title":"Machines Before Their Time",
  "why":"Ancient civilisations keep surprising us — start with the Antikythera mechanism.",
  "look":"How eclipse prediction worked with bronze gears, no electronics.",
  "join":"Add an entry to 'The Forgotten Knowledge Shelf'.","place":"The Gear Garden"},
 {"keys":["nature","forest","tree","plant","garden","自然","森林","植物"],"title":"The Forest Is a Network",
  "why":"Your interest in living things meets a genuinely open scientific question.",
  "look":"Mycorrhizal networks: what is measured vs. what is metaphor.",
  "join":"Design a growing room in the Unfinished Tower.","place":"The Listening Forest"},
 {"keys":["space","star","astronomy","universe","宇宙","星"],"title":"Postcards from Interstellar Space",
  "why":"Voyager is still phoning home from beyond the Sun's bubble.",
  "look":"What the Golden Record chose to say about us — and what it left out.",
  "join":"Curate your own Golden Record in the Studio.","place":"The Tide Archive"},
 {"keys":["art","music","story","write","paint","艺术","音乐","故事","创作"],"title":"Rooms People Build",
  "why":"You create — the Unfinished Tower exists so works can stay unfinished, together.",
  "look":"Browse the open projects; steal a structure, change everything else.",
  "join":"Claim a room and draft it in the Studio.","place":"The Unfinished Tower"},
 {"keys":["ai","agent","code","software","人工智能","编程"],"title":"Tools That Remember",
  "why":"You think about AI — this very city is an experiment in agent memory.",
  "look":"How this Keeper stores memory through a connector, credential outside the Sprite.",
  "join":"Tell the Keeper an interest, restart the session, ask it back.","place":"The Gear Garden"},
 {"keys":["city","future","urban","城市","未来"],"title":"Cities That Grow Like Gardens",
  "why":"First Light City is a sketch of a future that mixes ecology and technology.",
  "look":"Real biophilic design: buildings that host ecosystems instead of replacing them.",
  "join":"Design a room or a street in the Studio.","place":"The Unfinished Tower"},
]
DEFAULT_PATHS = [PATHS[1], PATHS[2], PATHS[4]]

def recommend(texts):
    blob = " ".join(texts).lower()
    hits = [p for p in PATHS if any(k in blob for k in p["keys"])]
    seen, out = set(), []
    for p in hits + DEFAULT_PATHS:
        if p["title"] not in seen:
            seen.add(p["title"]); out.append(p)
    return out[:3], bool(hits)

def draft_from_idea(idea):
    title = idea.strip().split("\n")[0][:60] or "Untitled work"
    return title, (f"{title}\n\nThe idea, in your words:\n{idea.strip()}\n\n"
                   "— Keeper's scaffold (rule-based template, edit freely) —\n"
                   "What this could become:\nWho it is for:\nFirst small step:\n"
                   "What would make it feel alive:\n")

# -------------------------------------------------------------------- page
CSS = """
*{box-sizing:border-box}body{margin:0;font-family:Georgia,'Times New Roman',serif;color:#1d2a2e;
background:linear-gradient(180deg,#fdf3e0 0,#e8f3ec 45%,#dcefe8 100%);min-height:100vh}
.wrap{max-width:960px;margin:auto;padding:28px 20px 60px}
.hero{text-align:center;padding:36px 10px 8px}
.sun{font-size:54px}h1{font-size:44px;margin:6px 0;color:#14532d}
.sub{font-style:italic;color:#40655a;font-size:18px}
.banner{border-radius:14px;padding:12px 16px;margin:18px 0;font-size:15px}
.ok{background:#e3f4e5;border:1px solid #7fb98a}.warn{background:#fdf0d5;border:1px solid #d9b45b}
h2{color:#14532d;border-bottom:2px solid #b7d8c2;padding-bottom:6px;margin-top:36px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}
.card{background:rgba(255,255,255,.82);border:1px solid #c4ddcd;border-radius:16px;padding:16px;
box-shadow:0 4px 18px rgba(20,83,45,.08)}
.card h3{margin:4px 0}.cn{color:#6b8f7d;font-size:14px}
.chip{display:inline-block;font-size:11px;letter-spacing:.08em;padding:2px 9px;border-radius:999px;
background:#14532d;color:#fff;font-family:Helvetica,Arial,sans-serif}
.chip.spec{background:#b45309}.chip.gen{background:#5b6abf}.chip.rule{background:#374151}
.note{font-size:13px;color:#56705f;font-style:italic}
textarea,input[type=text]{width:100%;padding:11px;border:1px solid #a9c8b4;border-radius:10px;
font-family:inherit;font-size:15px;background:#fff}
button{background:#14532d;color:#fff;border:0;border-radius:999px;padding:10px 20px;font-size:15px;
cursor:pointer;font-family:inherit}button:hover{background:#1c6b3c}
button.ghost{background:#fff;color:#14532d;border:1px solid #14532d}
button.small{padding:5px 13px;font-size:13px}
.mem{border-left:4px solid #7fb98a;background:#fff;border-radius:0 12px 12px 0;padding:10px 14px;margin:9px 0}
.meta{font-size:12px;color:#6b8f7d;font-family:Helvetica,Arial,sans-serif}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:10px}
label{font-size:14px}.foot{margin-top:44px;font-size:13px;color:#56705f;text-align:center}
"""

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>HFL — First Light Keeper</title><style>__CSS__</style></head><body><div class="wrap">
<div class="hero"><div class="sun">🌅</div><h1>HFL — First Light Keeper</h1>
<p class="sub">An AI companion that grows a living world around you. 初光之城</p>
<p>You don't work for the AI here. The Keeper remembers what makes you curious,
suggests where to wander, and helps you make things — at your pace, no streaks, no rankings.</p></div>
<div id="backend" class="banner warn">Checking where my memory lives…</div>

<h2>🌅 Today's Opening</h2><div class="card" id="event"></div>

<h2>🗺️ Places in First Light City</h2><div class="grid" id="places"></div>

<h2>💬 Tell the Keeper</h2><div class="card">
<p>What are you curious about lately? What do you want to explore or create?
Only what you explicitly save is remembered.</p>
<textarea id="interest" rows="3" placeholder="e.g. I keep thinking about ancient civilisations and the ocean…"></textarea>
<div class="row"><label><input type="checkbox" id="consent"> Save this to my long-term memory
(owner mode: via the GitHub connector; public sandbox: your session only — no secrets either way)</label></div>
<div class="row"><button onclick="tell()">Tell the Keeper</button>
<button class="ghost" onclick="explore()">Where should I wander?</button></div>
<p class="note" id="tell-result"></p></div>

<h2>🧭 Exploration Paths <span class="chip rule">RULE-BASED DEMO · NO MODEL CALL</span></h2>
<div class="grid" id="paths"><div class="card">Tell the Keeper an interest, or press
“Where should I wander?” — paths are matched by transparent keyword rules, not a paid model.</div></div>

<h2>🌱 Memory Garden</h2><div class="card">
<p>Everything the Keeper remembers about you — with source and time. Delete anything, any time.
<button class="ghost small" onclick="loadMemories(true)">↻ Recall fresh from connector</button></p>
<div id="memories">Loading…</div></div>

<h2>🗼 Creation Studio — the Unfinished Tower</h2><div class="card">
<p>Open projects you can join (no deadline, no ranking):</p><div id="projects"></div>
<p style="margin-top:18px">Or bring your own idea:</p>
<textarea id="idea" rows="3" placeholder="An idea, a story seed, a room you want to build…"></textarea>
<div class="row"><button onclick="createDraft()">Draft it with the Keeper</button></div>
<div id="editor"></div>
<h3>Your works</h3><div id="works">Loading…</div></div>

<p class="foot">HFL lives in a Fly.io Sprite · memory via Sprites GitHub connector (credential never enters the Sprite)<br>
Built during Hack-mas 2026 · recommendations are rule-based demo · world content labeled FACT / SPECULATION / GENERATED</p>
</div><script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function api(path,body){const r=await fetch(path,{method:body?'POST':'GET',
 headers:{'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});
 return r.json();}
function chip(l){const c=l=='SPECULATION'?'spec':l=='GENERATED'?'gen':'';return `<span class="chip ${c}">${l}</span>`}
async function loadWorld(){const w=await api('/api/world');
 $('event').innerHTML=`<h3>${esc(w.event.title)}</h3>${chip(w.event.label)}<p>${esc(w.event.body)}</p><p class="note">${esc(w.event.fact)}</p>`;
 $('places').innerHTML=w.places.map(p=>`<div class="card"><div style="font-size:30px">${p.icon}</div>
  <h3>${esc(p.name)} <span class="cn">${esc(p.cn)}</span></h3>${chip(p.label)}
  <p><b>${esc(p.hook)}</b></p><p>${esc(p.body)}</p><p class="note">${esc(p.note)}</p></div>`).join('');
 $('projects').innerHTML=w.open_projects.map(p=>`<div class="mem"><b>${esc(p.title)}</b>
  <span class="meta">at ${esc(p.place)}</span><p>${esc(p.body)}</p>
  <button class="small" onclick="joinProject('${p.id}')">Join & draft</button></div>`).join('');}
async function loadBackend(){const h=await api('/health');const b=$('backend');
 if(h.memory_backend=='public-sandbox'){b.className='banner warn';
  b.innerHTML=`🧪 <b>Public sandbox.</b> Try everything: what you save stays in your own
  browser session only and is never written to the owner's memory. The real
  connector-backed persistence (restart-proof, with commit receipts) is shown in the demo video.`;}
 else if(h.memory_backend=='github-connector'){b.className='banner ok';
  b.innerHTML=`🟢 <b>Memory lives outside this Sprite.</b> Long-term memory is written through the
  Sprites <b>GitHub connector</b> gateway into <code>${esc(h.state_path)}</code> in
  <code>${esc(h.repo)}</code>. The GitHub credential never enters the Sprite.
  Sleep or restart me — I will still remember.`;}
 else{b.className='banner warn';b.innerHTML=`🟡 Connector not reachable here — memory is in a
  local file only (dev mode). Nothing is faked: connector writes are not claimed.`;}}
async function loadMemories(fresh){const d=await api('/api/memories'+(fresh?'?fresh=1':''));
 $('memories').innerHTML=(d.memories.length?d.memories.map(m=>`<div class="mem">${esc(m.text)}
  <div class="meta">remembered ${esc(m.created_at)} · source: ${esc(m.source)} · backend: ${esc(d.backend)}
  <button class="ghost small" onclick="delMemory('${m.id}')">Forget this</button></div></div>`).join('')
  :'<p class="note">Nothing remembered yet. Tell the Keeper something above and consent to save it.</p>')
  +`<p class="meta">Recalled at ${esc(d.recalled_at)} from ${esc(d.backend)}${d.commit?` · last write commit: <a href="${esc(d.commit)}">${esc(d.commit)}</a>`:''}</p>`;}
async function tell(){const text=$('interest').value.trim();if(!text)return;
 if(!$('consent').checked){$('tell-result').textContent=
  'Not saved — tick the consent box if you want me to remember this. You can still explore below.';
  explore(text);return;}
 const d=await api('/api/memories',{text,kind:'interest',consent:true});
 $('tell-result').innerHTML=d.ok?`🌱 Remembered via <b>${esc(d.backend)}</b> at ${esc(d.memory.created_at)}.
  ${d.commit?`Commit: <a href="${esc(d.commit)}">${esc(d.commit)}</a>`:''}
  Now restart the session and press “Recall fresh” — I will still know.`:'Save failed: '+esc(d.error);
 $('interest').value='';loadMemories(true);explore(text);}
async function delMemory(id){await api('/api/memories/delete',{id});loadMemories(true);}
async function explore(extra){const d=await api('/api/explore',{text:extra||$('interest').value});
 $('paths').innerHTML=d.paths.map(p=>`<div class="card"><span class="chip rule">RULE-BASED</span>
  <h3>${esc(p.title)}</h3><p class="meta">at ${esc(p.place)}</p><p><b>Why:</b> ${esc(p.why)}</p>
  <p><b>Look closer:</b> ${esc(p.look)}</p><p><b>Take part:</b> ${esc(p.join)}</p></div>`).join('')
  +`<p class="note">${esc(d.note)}</p>`;}
let current=null;
function showEditor(c){current=c;$('editor').innerHTML=`<h3>✏️ Editing: ${esc(c.title)}</h3>
 <p class="meta">id ${esc(c.id)} · version ${c.versions.length} · updated ${esc(c.updated_at)}</p>
 <input type="text" id="ctitle" value="${esc(c.title)}">
 <textarea id="cbody" rows="10" style="margin-top:8px">${esc(c.body)}</textarea>
 <div class="row"><button onclick="saveWork()">Save version</button>
 <span class="note" id="save-result"></span></div>`;}
async function createDraft(){const idea=$('idea').value.trim();if(!idea)return;
 const d=await api('/api/creations',{idea});if(d.ok){showEditor(d.creation);loadWorks();}}
async function joinProject(id){const d=await api('/api/creations',{project:id});
 if(d.ok){showEditor(d.creation);loadWorks();window.scrollTo(0,document.body.scrollHeight);}}
async function saveWork(){const d=await api('/api/creations/save',
 {id:current.id,title:$('ctitle').value,body:$('cbody').value});
 if(d.ok){showEditor(d.creation);$('save-result').textContent=
  `Saved as version ${d.creation.versions.length} via ${d.backend}. Come back any time — it persists.`;
  loadWorks();}}
async function loadWorks(){const d=await api('/api/creations');
 $('works').innerHTML=d.creations.length?d.creations.map(c=>`<div class="mem"><b>${esc(c.title)}</b>
  <div class="meta">${esc(c.id)} · ${c.versions.length} version(s) · updated ${esc(c.updated_at)}</div>
  <button class="ghost small" onclick="openWork('${c.id}')">Reopen & continue</button>
  <button class="ghost small" onclick="delWork('${c.id}')">Delete</button></div>`).join('')
  :'<p class="note">No works yet — join an open project or draft your own idea.</p>';}
async function openWork(id){const d=await api('/api/creations');const c=d.creations.find(x=>x.id==id);
 if(c)showEditor(c);}
async function delWork(id){await api('/api/creations/delete',{id});$('editor').innerHTML='';loadWorks();}
loadWorld();loadBackend();loadMemories(false);loadWorks();
</script></body></html>"""

# ------------------------------------------------------------------ server
class H(BaseHTTPRequestHandler):
    def _send(self, body, ctype="application/json", code=200):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code); self.send_header("Content-Type", ctype)
        if getattr(self, "_new_cookie", None):
            self.send_header("Set-Cookie",
                f"hfl_session={self._new_cookie}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SANDBOX_TTL}")
        self.send_header("Content-Length", str(len(b))); self.end_headers()
        self.wfile.write(b)
    def _json(self, obj, code=200):
        self._send(json.dumps(obj, ensure_ascii=False), code=code)
    def _session(self):
        """In sandbox mode return (state, new_cookie_value_or_None); else (None, None)."""
        if not PUBLIC_SANDBOX: return None, None
        sid = None
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "hfl_session": sid = v
        state, new = sandbox_state(sid)
        return state, (new if isinstance(new, str) else None)
    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try: return json.loads(self.rfile.read(n) or b"{}")
        except Exception: return {}

    def do_GET(self):
        p = urlparse(self.path)
        sandbox, self._new_cookie = self._session()
        try:
            if p.path == "/health":
                gw = None if PUBLIC_SANDBOX else github_gateway()
                self._json({"ok": True, "app": "HFL — First Light Keeper",
                            "memory_backend": "public-sandbox" if PUBLIC_SANDBOX else ("github-connector" if gw else "local-file"),
                            "repo": GITHUB_REPO, "state_path": STATE_PATH})
            elif p.path == "/api/world":
                self._json(WORLD)
            elif p.path == "/api/memories":
                state, backend = (sandbox, "public-sandbox") if sandbox is not None else load_state()[:2]
                self._json({"memories": state["memories"], "backend": backend,
                            "recalled_at": now(),
                            "commit": (f"https://github.com/{GITHUB_REPO}/commits/HEAD/{STATE_PATH}"
                                       if backend == "github-connector" else None)})
            elif p.path == "/api/creations":
                state, backend = (sandbox, "public-sandbox") if sandbox is not None else load_state()[:2]
                self._json({"creations": state["creations"], "backend": backend})
            else:
                self._send(PAGE.replace("__CSS__", CSS), "text/html; charset=utf-8")
        except Exception as e:
            self._json({"ok": False, "error": str(e)}, 500)

    def do_POST(self):
        p, body = urlparse(self.path), self._body()
        sandbox, self._new_cookie = self._session()
        try:
            if p.path == "/api/memories":
                if body.get("consent") is not True:
                    return self._json({"ok": False, "error": "explicit consent required"}, 403)
                text = (body.get("text") or "").strip()[:2000]
                if not text: return self._json({"ok": False, "error": "empty"}, 400)
                if sandbox is not None and len(sandbox["memories"]) >= 20:
                    return self._json({"ok": False, "error": "sandbox memory limit (20) reached"}, 429)
                mem = {"id": new_id("mem", text), "text": text,
                       "kind": body.get("kind", "interest"), "created_at": now(),
                       "source": "user told the Keeper in First Light City (consented)"}
                _, backend, commit = mutate(f"HFL memory: {text[:60]}",
                    lambda s: s["memories"].append(mem), sandbox)
                self._json({"ok": True, "memory": mem, "backend": backend, "commit": commit})
            elif p.path == "/api/memories/delete":
                mid = body.get("id")
                removed, backend, commit = mutate(f"HFL forget memory {mid}",
                    lambda s: s.update(memories=[m for m in s["memories"] if m["id"] != mid]) or True, sandbox)
                self._json({"ok": True, "backend": backend, "commit": commit})
            elif p.path == "/api/explore":
                state, backend = (sandbox, "public-sandbox") if sandbox is not None else load_state()[:2]
                texts = [m["text"] for m in state["memories"]] + [body.get("text") or ""]
                paths, matched = recommend(texts)
                self._json({"paths": paths, "matched_memory": matched, "backend": backend,
                    "note": "Rule-based demo: keyword rules over your saved interests. "
                            "No AI model was called. " +
                            ("Matched against your long-term memory." if matched
                             else "No keyword match yet — showing the city's favourite paths.")})
            elif p.path == "/api/creations":
                proj = next((x for x in WORLD["open_projects"] if x["id"] == body.get("project")), None)
                if proj:
                    title, text = proj["title"], proj["seed"]
                else:
                    idea = (body.get("idea") or "").strip()[:2000]
                    if not idea: return self._json({"ok": False, "error": "empty idea"}, 400)
                    title, text = draft_from_idea(idea)
                c = {"id": new_id("work", title), "title": title, "body": text,
                     "created_at": now(), "updated_at": now(),
                     "versions": [{"v": 1, "body": text, "ts": now()}]}
                if sandbox is not None and len(sandbox["creations"]) >= 10:
                    return self._json({"ok": False, "error": "sandbox works limit (10) reached"}, 429)
                _, backend, commit = mutate(f"HFL creation created: {title}",
                    lambda s: s["creations"].append(c), sandbox)
                self._json({"ok": True, "creation": c, "backend": backend, "commit": commit})
            elif p.path == "/api/creations/save":
                if sandbox is not None:
                    cur = next((x for x in sandbox["creations"] if x["id"] == body.get("id")), None)
                    if cur and len(cur["versions"]) >= 50:
                        return self._json({"ok": False, "error": "sandbox version limit (50) reached"}, 429)
                def save(s):
                    c = next(x for x in s["creations"] if x["id"] == body.get("id"))
                    c["title"] = (body.get("title") or c["title"])[:120]
                    c["body"] = (body.get("body") or "")[:20000]
                    c["updated_at"] = now()
                    c["versions"].append({"v": len(c["versions"]) + 1, "body": c["body"], "ts": now()})
                    return c
                c, backend, commit = mutate("HFL creation saved (new version)", save, sandbox)
                self._json({"ok": True, "creation": c, "backend": backend, "commit": commit})
            elif p.path == "/api/creations/delete":
                cid = body.get("id")
                _, backend, commit = mutate(f"HFL creation deleted {cid}",
                    lambda s: s.update(creations=[c for c in s["creations"] if c["id"] != cid]) or True, sandbox)
                self._json({"ok": True, "backend": backend, "commit": commit})
            else:
                self._json({"ok": False, "error": "not found"}, 404)
        except Exception as e:
            self._json({"ok": False, "error": str(e)}, 500)

    def log_message(self, *a): pass

if __name__ == "__main__":
    print(f"HFL — First Light Keeper listening on {PORT} "
          f"(memory: {'public-sandbox' if PUBLIC_SANDBOX else ('github-connector' if github_gateway() else 'local-file')})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
