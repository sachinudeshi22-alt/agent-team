"""The control room: a page on this computer that shows every agent and lets the owner answer, accept and send back.
It only reads the files in runs/, and does everything else by calling team.py, like the owner would."""
import http.server, json, mimetypes, os, re, secrets, signal, subprocess, sys, threading, time, urllib.parse, webbrowser
import events, project
from project import ROOT

KEY = r"[A-Za-z][A-Za-z0-9]*-\d+"
TOKEN = secrets.token_urlsafe(24)  # the page gets this; another website open in the same browser cannot
SPACE = os.environ.get("CODESPACE_NAME")  # set in GitHub Codespaces, where the page has its own private address
ROLES = ["product_manager", "architect", "backend", "frontend", "engineer", "qa", "reviewer", "coach"]
STEPS = ["triage", "investigate", "implement", "verify", "pr"]
COLUMN = {"Baseline": "triage", "Plan": "triage", "Investigate": "investigate", "Design": "investigate", "Complaint": "investigate", "Build": "implement", "Checks": "verify", "QA": "verify", "Review": "verify", "Proof": "verify", "Lessons": "verify"}
BUSY = threading.Lock()  # starting a run and checking GitHub never overlap

def read(f, default=None):
    try: return json.loads(f.read_text())
    except (OSError, ValueError): return default  # a file can be caught half written; the next refresh gets it

def running():
    r = read(ROOT / events.RUNNING)
    try: os.kill(r["pid"], 0); return r
    except (TypeError, KeyError, OSError): return None

def diary(key):
    out = []
    try: lines = (ROOT / "runs" / key / "events.jsonl").read_text().splitlines()
    except OSError: return out
    for l in lines:
        try: out.append(json.loads(l))
        except ValueError: pass
    return out

def said(role, out):
    """What an agent handed in, in one line."""
    if not out: return ""
    if role == "qa" and "criteria" in out: ok = sum(c["result"] == "pass" for c in out["criteria"]); return f"{ok} of {len(out['criteria'])} requirements passed, {len(out['bugs'])} bugs reported"
    if role == "qa": return f"Showed {len(out.get('bugs', []))} complaints are real"
    if role == "coach": return f"Suggested {len(out.get('lessons', []))} lessons"
    return out.get("summary") or ""

def agent_runs(s, log, live):
    """Every agent's turn on a ticket, with its actions. Turns from before the diary existed have only totals."""
    turns, at = {}, None
    for e in log:
        k, n = e["kind"], e.get("n")
        if k == "agent_start" and n in turns:  # a turn that was cut off, then done again: keep both
            old = turns.pop(n); cut = n - .9 + .01 * sum(n - 1 < x < n for x in turns); turns[cut] = {**old, "n": cut, "state": "failed"}
        if k == "agent_start": turns[n] = {"n": n, "role": e["role"], "start": e["t"], "acts": [], "state": "working"}
        elif n in turns:
            t = turns[n]
            if k == "act": t["acts"].append({"t": e["t"], "id": e["id"], "verb": e["verb"], "what": e["what"]})
            elif k == "say": t["acts"].append({"t": e["t"], "say": e["text"]})
            elif k == "problem":
                for a in t["acts"]:
                    if a.get("id") == e["id"]: a["problem"] = "blocked" if e["blocked"] else "error"; a["why"] = e["text"]
            elif k == "agent_end": t |= {"seconds": e["seconds"], "cost": e.get("cost", 0), "state": "done" if e["ok"] else "failed"}
    for n, x in enumerate(s.get("log", [])):
        base = turns.get(n) or {"n": n, "role": x["role"], "start": None, "acts": []}
        turns[n] = {**base, "seconds": x["seconds"], "cost": x["cost_usd"], "state": "failed" if base.get("state") == "failed" else "done", "summary": said(x["role"], x.get("output")), "blocked": len(x.get("denied", []))}
    out = [turns[n] for n in sorted(turns)]
    for t in out:
        if t["state"] == "working" and not live: t["state"] = "failed"
        if t["state"] == "failed" and t["start"] and "seconds" not in t:  # cut off, so it never reported a time: it ended at the next thing that was not its own
            after = [e["t"] for e in log if e["t"] >= t["start"] and e["kind"] in ("stopped", "run_start", "agent_start") and e["t"] != t["start"]]
            t["seconds"] = max(0, min(after or [log[-1]["t"]]) - t["start"])
    return out

def ticket_file(key): return read(ROOT / f"tickets/{key}.json") or {}

def job(key, s, run, full=False):
    live, log = bool(run and run["key"] == key), diary(key); turns = agent_runs(s, log, live); done = s.get("done", {}); plan = done.get("Plan", {}); qa = done.get("QA", {}).get("criteria", [])
    stage = next((e["name"] for e in reversed(log) if e["kind"] == "stage"), None) or (list(done) or ["Baseline"])[-1]
    v = s.get("verdict") or {}; need = None
    if live: column = COLUMN.get(stage, "implement")
    elif not s: column = "queued"
    elif s.get("finished") and v: column = "done"
    else:
        column, stopped = "pr" if s.get("finished") else COLUMN.get(stage, "implement"), s.get("stopped", "")
        kind = "review" if s.get("finished") else s.get("stop_kind") or ("question" if "needs a decision" in stopped else "stopped" if stopped else "failed")
        need = {"kind": kind, "text": {"review": "The work is finished and tested. Accept it or ask for changes."}.get(kind) or stopped or "This run ended before it finished. Continue it to pick up where it left off."}
    watch = read(ROOT / "runs" / key / "pr.json") if s.get("pr") else None
    if watch and watch["state"] == "OPEN" and not live and s.get("finished") and (watch["failing"] or watch["comments"]):
        column = "pr"; need = {"kind": "pr", "text": " ".join(([f"GitHub checks failed: {', '.join(c['name'] for c in watch['failing'])}."] if watch["failing"] else []) + ([f"You left {watch['comments']} new comment{'s' if watch['comments'] > 1 else ''} on the pull request."] if watch["comments"] else []))}
    # When work last happened. state.json also changes when you accept or sync, so it is only a fallback.
    files = [f for f in (ROOT / "runs" / key / "pr.md", ROOT / "runs" / key / "state.json", ROOT / f"tickets/{key}.json") if f.exists()]
    when = log[-1]["t"] if log else files[0].stat().st_mtime if files else 0
    now = next((t for t in reversed(turns) if t["state"] == "working"), None); t = ticket_file(key)
    try: where = s.get("project") or project.find(key, t)
    except project.ProjectError: where = ""
    o = {"key": key, "title": s.get("title") or t.get("title") or key, "project": where, "column": column, "stage": stage if s or live else None, "need": need, "kind": plan.get("kind"), "steps": steps(column, done, live, need), "watch": watch, "verdict": v or None, "live": live, "updated": when, "pr": s.get("pr"),
         "round": s.get("round", 1), "cost": sum(t.get("cost") or 0 for t in turns), "seconds": sum(t.get("seconds") or 0 for t in turns), "tested": bool(qa), "passed": sum(c["result"] == "pass" for c in qa), "criteria": len(plan.get("criteria", [])),
         "bugs": len([b for b in s.get("bugs", []) if b.get("from") not in ("owner", "ticket")]), "source": "file" if t else "jira", "changes": len(s.get("owner", [])),
         "now": {"role": now["role"], "since": now["start"], "act": next((a for a in reversed(now["acts"]) if "verb" in a), None)} if now else None}
    if not full: return o, turns
    shots, results = s.get("shots", {}), {c["id"]: c for c in qa}
    return {**o, "description": t.get("description", ""), "summary": plan.get("summary", ""), "turns": turns, "recorded": bool(log),
            "marks": [e for e in log if e["kind"] in ("stage", "checks", "sent_back", "run_start", "stopped", "finished")],
            "requirements": [{"id": c["id"], "text": c["statement"], "quote": c["ticket_quote"], "result": results.get(c["id"], {}).get("result"), "evidence": results.get(c["id"], {}).get("evidence", ""), "shot": shots.get(c["id"])} for c in plan.get("criteria", [])],
            "checks": [{"name": c["name"], "ok": c["ok"]} for c in done.get("Checks", [])], "owner": s.get("owner", []), "judge": done.get("Complaint", {}).get("judgement", []) + done.get("Investigate", {}).get("judgement", []), "cause": done.get("Investigate", {}).get("cause", ""), **publishing(key, s),
            "bugList": [{"title": b["title"], "expected": b["expected"], "actual": b["actual"], "fixed": bool(b.get("fixed")), "from": b.get("from") or "team"} for b in s.get("bugs", [])],
            "assumptions": list(dict.fromkeys(a for x in [plan, *(y for y in done.get("Build", {}).values() if isinstance(y, dict))] for a in x.get("assumptions", []))), "notes": list(dict.fromkeys(s.get("notes", [])))}

def steps(column, done, live, need):
    """Where a ticket is in the five steps: done, now, you (waiting on the owner), skipped or todo."""
    if column == "queued": return ["todo"] * 5
    if column == "done": at = 5
    else: at = STEPS.index(column)
    out = ["done" if i < at else "todo" if i > at else "now" if live else "you" for i in range(5)]
    if at > 1 and not {"Investigate", "Design", "Complaint"} & set(done): out[1] = "skipped"
    return out

def tree(key, s):
    name = s.get("project") or project.find(key, ticket_file(key)); ws = ROOT / "workspaces" / name
    return ws, lambda *a: subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", *a], cwd=ws, capture_output=True, text=True, errors="replace").stdout

def publishing(key, s):
    """Can this be put on GitHub, and is what is there out of date? Reads only this computer."""
    if not s.get("finished"): return {"repo": None, "unpublished": False}
    ws, git = tree(key, s); b = f"agent/{key.lower()}"
    m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", git("remote", "get-url", "origin").strip()) if ws.is_dir() else None
    here, there = (git("rev-parse", "-q", "--verify", r).strip() for r in (f"refs/heads/{b}", f"refs/remotes/origin/{b}")) if m else ("", "")
    return {"repo": m and m[1], "unpublished": bool(here) and here != there}

def visibility(repo):
    out = subprocess.run(["gh", "repo", "view", repo, "--json", "visibility", "--jq", ".visibility"], capture_output=True, text=True, timeout=20).stdout.strip().lower()
    if not out: raise ValueError("GitHub did not answer. Check that you are online and signed in with gh.")
    return out

def watch_github():
    """While the page is open, see every five minutes how open pull requests are doing. Only reads."""
    while True:
        if any(read(f, {}).get("pr") and read(f.parent / "pr.json", {}).get("state", "OPEN") == "OPEN" for f in (ROOT / "runs").glob("*/state.json")):
            with BUSY:
                if not running():
                    try: team("sync")
                    except (ValueError, subprocess.TimeoutExpired) as e: print(f"(Could not check GitHub: {e})")
        time.sleep(300)

def everything():
    run, jobs, team = running(), [], {r: {"role": r, "turns": 0, "seconds": 0, "cost": 0, "working": None, "last": None} for r in ROLES}
    keys = {f.stem for f in (ROOT / "tickets").glob("*.json") if re.fullmatch(KEY, f.stem)} | {f.parent.name for f in (ROOT / "runs").glob("*/state.json")} | ({run["key"]} if run else set())
    for key in sorted(keys):
        o, turns = job(key, read(ROOT / "runs" / key / "state.json", {}), run); jobs.append(o)
        for t in turns:
            a = team.get(t["role"])
            if not a: continue
            a["turns"] += 1; a["seconds"] += t.get("seconds") or 0; a["cost"] += t.get("cost") or 0; info = {"key": key, "title": o["title"]}
            if t["state"] == "working": a["working"] = {**info, "since": t["start"], "acts": [x for x in t["acts"]][-6:], "count": len(t["acts"])}
            elif not a["last"] or o["updated"] >= a["last"]["at"]: a["last"] = {**info, "at": o["updated"], "summary": t.get("summary", ""), "seconds": t.get("seconds"), "state": t["state"]}
    projects = []
    for n in project.names():
        s = read(ROOT / "projects" / n / "project.json", {}); projects.append({"name": n, "prefix": s["prefixes"][0], "about": s["about"], "checks": [c["name"] for c in s["checks"]], "lessons": read(ROOT / "projects" / n / "lessons.json", []), "kept": len(list((ROOT / "projects" / n / "checks").glob("*.json")))})
    return {"time": time.time(), "running": run, "jobs": sorted(jobs, key=lambda j: -j["updated"]), "team": list(team.values()), "projects": projects}

def changes(key):
    """The code this ticket changed, file by file."""
    s = read(ROOT / "runs" / key / "state.json", {}); ws, git = tree(key, s); name = ws.name
    base = read(ROOT / "projects" / name / "project.json", {}).get("base", "main"); branch = f"refs/heads/agent/{key.lower()}"
    span = f"refs/heads/{base}...{branch}"
    files = [dict(zip(("added", "removed", "path"), l.split("\t", 2))) for l in git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--numstat", span).splitlines()]
    patch = re.split(r"(?m)^(?=diff --git )", git("diff", "--no-ext-diff", "--no-textconv", "--no-renames", span)); by = {}
    for p in patch:
        m = re.match(r"diff --git a/(.*?) b/", p)
        if m: by[m[1]] = p[p.find("\n@@") + 1:][:40000] if "\n@@" in p else ""
    return {"files": [{**f, "patch": by.get(f["path"], "")} for f in files]}

def team(*a, wait=True, key=None):
    cmd = [sys.executable, "-u", str(ROOT / "team.py"), *a]
    if wait:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=180)
        if p.returncode: raise ValueError((p.stderr or p.stdout).strip()[-400:])
        return
    with BUSY: return begin(cmd, key)

def begin(cmd, key):
    if running(): raise ValueError("The team is already working on a ticket. It takes one at a time.")
    with open(ROOT / "runs" / f"{key}.log", "w") as log: p = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    for _ in range(40):  # until it has really started, or said why it cannot
        time.sleep(.15)
        if p.poll() is not None:
            if p.returncode: raise ValueError((ROOT / "runs" / f"{key}.log").read_text().strip()[-400:] or "The run did not start")
            return
        if running(): return

def act(what, d):
    text = lambda k, most=8000: str(d.get(k) or "").strip()[:most]
    if what == "ticket":
        p = next((p for p in everything()["projects"] if p["name"] == d.get("project")), None)
        if not p or not text("title", 200) or not text("description"): raise ValueError("Pick a project, and give the ticket a title and a description.")
        used = [int(f.stem.split("-")[1]) for f in (ROOT / "tickets").glob(f"{p['prefix']}-*.json")] + [int(f.name.split("-")[1]) for f in (ROOT / "runs").glob(f"{p['prefix']}-*") if f.is_dir()]
        key = f"{p['prefix']}-{max(used or [0]) + 1}"; (ROOT / f"tickets/{key}.json").write_text(json.dumps({"title": text("title", 200), "description": text("description")}, indent=1)); return {"key": key}
    if what == "lesson":
        if d.get("project") not in project.names() or d.get("do") not in ("approve", "drop"): raise ValueError("Unknown lesson")
        return team("lessons", d["project"], d["do"], str(int(d["id"])))
    key = d.get("key") or ""
    if not re.fullmatch(KEY, key): raise ValueError("Unknown ticket")
    s = read(ROOT / "runs" / key / "state.json", {})
    if what == "run": return team("run", key, *(["--resume"] if s and not s.get("finished") else []), wait=False, key=key)
    if what == "revise":
        if not text("text"): raise ValueError("Say what you want changed.")
        return team("revise", key, "--", text("text"), wait=False, key=key)
    if what == "fix": return team("revise", key, wait=False, key=key)  # acts on failed GitHub checks and the owner's own comments
    if what == "publish":
        repo = publishing(key, s)["repo"]
        # What the owner said yes to must be what happens, even if something changed since the page asked.
        if not repo or d.get("repo") != repo or d.get("visibility") != visibility(repo): raise ValueError("The repository changed since you were asked. Nothing was sent. Try again.")
        with BUSY: team("open-pr", key, "--yes"); team("sync")
        return
    if what == "answer":
        t = ticket_file(key)
        if not t: raise ValueError("This ticket lives in Jira. Answer in a comment there, then press Continue.")
        if not text("text"): raise ValueError("Write your answer first.")
        if running(): raise ValueError("The team is already working on a ticket. It takes one at a time.")
        t["comments"] = [*t.get("comments", []), text("text")]; (ROOT / f"tickets/{key}.json").write_text(json.dumps(t, indent=1)); return team("run", key, "--resume", wait=False, key=key)
    if what == "accept": return team("verdict", key, "accepted")
    if what == "stop":
        r = running()
        if not r or r["key"] != key: raise ValueError("That ticket is not running.")
        # Only ever signal a process that is really this ticket's run, never one that happens to reuse the number.
        cmd = subprocess.run(["ps", "-o", "command=", "-p", str(r["pid"])], capture_output=True, text=True).stdout
        if not re.match(rf"\S*python[\d.]* (-\S+ )*(\S.*/)?team\.py (run|revise) (--\S+ )*{key}\b", cmd, re.I): raise ValueError("That run has already ended.")
        try: os.killpg(r["pid"], signal.SIGINT) if os.getpgid(r["pid"]) == r["pid"] else os.kill(r["pid"], signal.SIGINT)
        except ProcessLookupError: pass
        return
    raise ValueError("Unknown action")

class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def send(self, body, kind="application/json", code=200):
        body = body if isinstance(body, bytes) else json.dumps(body).encode(); self.send_response(code)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                     "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; frame-ancestors 'none'"}.items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)
    def ours(self):
        """Refuse any other site, including one that points its own name at this computer."""
        good = {f"{h}:{self.server.server_port}" for h in ("localhost", "127.0.0.1")} | ({f"{SPACE}-{self.server.server_port}.{os.environ.get('GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN', 'app.github.dev')}"} if SPACE else set()); origin = self.headers.get("Origin")
        if self.headers.get("Host") in good and (not origin or re.sub(r"^https?://", "", origin) in good): return True
        self.close_connection = True; self.send({"error": "Not allowed"}, code=403); return False
    def do_GET(self):
        if not self.ours(): return
        path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
        try:
            if path == "/api/state": return self.send(everything())
            if m := re.fullmatch(rf"/api/jobs/({KEY})", path): return self.send(job(m[1], read(ROOT / "runs" / m[1] / "state.json", {}), running(), True))
            if m := re.fullmatch(rf"/api/jobs/({KEY})/changes", path): return self.send(changes(m[1]))
            if m := re.fullmatch(rf"/api/jobs/({KEY})/repo", path): r = publishing(m[1], read(ROOT / "runs" / m[1] / "state.json", {}))["repo"]; return self.send({"repo": r, "visibility": visibility(r)} if r else {"error": "Not on GitHub"}, code=200 if r else 404)
            if m := re.fullmatch(rf"/api/shots/({KEY})/([\w-]+\.(?:png|jpg))", path): f = ROOT / "runs" / m[1] / "shots" / m[2]; return self.send(f.read_bytes(), mimetypes.guess_type(f.name)[0])
            if path.startswith("/api/"): return self.send({"error": "Not found"}, code=404)
            dist = (ROOT / "panel/dist").resolve(); f = (dist / path.lstrip("/")).resolve()
            if f.is_file() and f.is_relative_to(dist) and f.name != "index.html": return self.send(f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
            self.send((dist / "index.html").read_text().replace("__TOKEN__", TOKEN).encode(), "text/html; charset=utf-8")
        except (ValueError, subprocess.TimeoutExpired) as e: self.send({"error": str(e)}, code=400)
        except (OSError, project.ProjectError) as e: self.send({"error": str(e) if isinstance(e, project.ProjectError) else "Not found"}, code=404)
    def do_POST(self):
        if not self.ours(): return
        size = int(self.headers.get("Content-Length") or 0)
        if size > 100_000: self.close_connection = True; return self.send({"error": "Too long"}, code=413)
        body = self.rfile.read(size)
        if not secrets.compare_digest(self.headers.get("X-Panel-Token") or "", TOKEN): return self.send({"error": "This page is out of date. Reload it."}, code=403)
        try: self.send({"ok": True, **(act(self.path.removeprefix("/api/"), json.loads(body)) or {})})
        except (ValueError, TypeError, AttributeError, subprocess.TimeoutExpired) as e: self.send({"error": str(e)}, code=400)

def serve(port, show=True):
    if not (ROOT / "panel/dist/index.html").exists():
        print("Building the control room for the first time...")
        for c in (["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], ["npm", "run", "build"]): subprocess.run(c, cwd=ROOT / "panel", check=True)
    try: s = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError: sys.exit(f"Port {port} is in use. The control room may already be open at http://localhost:{port}, or pick another with --port.")
    s.daemon_threads = True; print(f"Control room: http://localhost:{port}  (Control-C closes it; a running ticket keeps going)")
    threading.Thread(target=watch_github, daemon=True).start()
    if show and sys.stdin.isatty(): webbrowser.open(f"http://localhost:{port}")
    try: s.serve_forever()
    except KeyboardInterrupt: print()
