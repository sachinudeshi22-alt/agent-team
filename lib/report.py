"""Proof for people: screenshots with each pull request, and a page showing the team's track record."""
import base64, html, json, re, shutil, time
from project import P, ROOT

MAX_IMAGE = 5_000_000
RESULT = {"pass": "Passed", "fail": "Reported failing, but no bug could be reproduced", "untestable": "Could not be tested here"}
VERDICTS = {"accepted": "Accepted", "rejected": "Rejected"}
e = lambda x: html.escape(str(x), quote=True)

def is_image(data): return data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")

def collect(criteria, run_dir):
    """Copy the screenshots QA named out of the workspace. Returns {criterion id: file name}.
    Agents choose these names, so anything that is not a real image inside qa/shots is ignored."""
    out, shots, saved = run_dir / "shots", (P.ws / "qa/shots").resolve(), {}
    shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
    for n, c in enumerate(criteria, 1):
        if not c.get("screenshot"): continue
        f = (shots / c["screenshot"].split("/")[-1]).resolve()
        if f.parent != shots or not f.is_file() or f.stat().st_size > MAX_IMAGE: continue
        data = f.read_bytes()
        if not is_image(data): continue
        name = f"{n}-{re.sub(r'[^A-Za-z0-9]', '', c['id'])[:20]}.{'png' if data[0] == 0x89 else 'jpg'}"
        (out / name).write_bytes(data); saved[c["id"]] = name
    return saved

def runs():
    out = []
    for f in sorted((ROOT / "runs").glob("*/state.json")):
        s, key = json.loads(f.read_text()), f.parent.name; t = ROOT / f"tickets/{key}.json"
        title = s.get("title") or (json.loads(t.read_text())["title"] if t.exists() else key)
        crit = s["done"].get("QA", {}).get("criteria", []); log = s["log"]
        v = s.get("verdict") or {}
        status = VERDICTS.get(v.get("result")) or ("Waiting for your review" if s.get("finished") else "Needs an answer" if s.get("stopped") else "In progress")
        out.append({"key": key, "title": title, "status": status, "why": v.get("why") or (s.get("stopped") if not s.get("finished") else "") or "", "finished": bool(s.get("finished")), "verdict": v.get("result"),
                    "rounds": s["round"], "owner": s.get("owner", []), "project": s.get("project", ""), "bugs": [b for b in s["bugs"] if b.get("from") != "owner"], "passed": sum(c["result"] == "pass" for c in crit), "criteria": len(s["done"].get("Plan", {}).get("criteria", [])),
                    "minutes": sum(x["seconds"] for x in log) / 60, "cost": sum(x["cost_usd"] for x in log), "shots": s.get("shots", {}), "results": crit,
                    "statements": {c["id"]: c["statement"] for c in s["done"].get("Plan", {}).get("criteria", [])}, "dir": f.parent, "when": f.stat().st_mtime})
    return sorted(out, key=lambda r: -r["when"])

CSS = """
:root{--bg:#f6f7f5;--card:#fff;--ink:#17201b;--dim:#5d6a63;--line:#dfe4e0;--good:#17704a;--bad:#a93226;--wait:#8a5a00}
@media(prefers-color-scheme:dark){:root{--bg:#111613;--card:#1a211d;--ink:#e9eeea;--dim:#9caaa2;--line:#2d3731;--good:#5cc896;--bad:#f08a7d;--wait:#e3b252}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,sans-serif}main{max-width:980px;margin:auto;padding:40px 16px 64px}
h1{font-size:28px;line-height:1.2;margin:0 0 6px}h2{font-size:19px;line-height:1.3;margin:0}p{margin:0}.dim{color:var(--dim)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:24px;margin:28px 0 36px;padding:20px 0;border-block:1px solid var(--line)}.stats b{display:block;font-size:26px;font-variant-numeric:tabular-nums;line-height:1.25}
article{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:20px;margin:0 0 16px}header{display:flex;justify-content:space-between;gap:8px 16px;flex-wrap:wrap}
.good{color:var(--good)}.bad{color:var(--bad)}.wait{color:var(--wait)}.state{font-weight:600}.facts{margin:6px 0 0}details{margin-top:14px}summary{cursor:pointer;font-weight:600}
li{margin:12px 0;overflow-wrap:anywhere}ul{padding-left:20px;margin:0}img{display:block;max-width:100%;max-height:520px;border:1px solid var(--line);border-radius:6px;margin-top:8px}
"""

def plural(n, word): return f"{n} {word}{'' if n == 1 else 's'}"

def page(rs):
    judged = [r for r in rs if r["verdict"]]; ok = sum(r["verdict"] == "accepted" for r in judged); done = [r for r in rs if r["finished"]]
    first = sum(r["verdict"] == "accepted" and not r["owner"] for r in judged); avg = lambda k: sum(r[k] for r in done) / len(done) if done else None
    stats = [(f"{ok} of {len(judged)}" if judged else "None yet", "tickets you reviewed and accepted"), (f"{first} of {len(judged)}" if judged else "None yet", "accepted without asking for changes"), (f"{len(done)} of {len(rs)}", "tickets finished by the team"), (sum(len(r["bugs"]) for r in rs), "bugs proven before you saw the code"),
             (f"{avg('minutes'):.0f} min" if done else "None yet", "average agent time per finished ticket"), (f"${avg('cost'):.2f}" if done else "None yet", "average cost per finished ticket, at API prices")]
    cards = []
    for r in rs:
        tone = {"Accepted": "good", "Rejected": "bad"}.get(r["status"], "wait"); items = []
        for c in r["results"]:
            img = r["dir"] / "shots" / r["shots"].get(c["id"], "-"); pic = ""
            if img.is_file(): pic = f'<img loading="lazy" alt="Screenshot for {e(c["id"])}" src="data:image/{"png" if img.suffix == ".png" else "jpeg"};base64,{base64.b64encode(img.read_bytes()).decode()}">'
            items.append(f'<li><strong>{e(r["statements"].get(c["id"], c["id"]))}</strong><br><span class="{"good" if c["result"] == "pass" else "wait"}">{e(RESULT[c["result"]])}.</span> {e(c["evidence"])}{pic}</li>')
        bugs = "".join(f'<li><strong>{e(b["title"])}</strong><br>Expected: {e(b["expected"])}<br>Found: {e(b["actual"])}</li>' for b in r["bugs"])
        cards.append(f'<article><header><h2>{e(r["key"])}: {e(r["title"])}</h2><span class="state {tone}">{e(r["status"])}</span></header>'
                     f'<p class="facts dim">{e(r["project"] + ": ") if r["project"] else ""}{r["passed"]} of {plural(r["criteria"], "requirement")} passed, {plural(len(r["bugs"]), "bug")} caught, {plural(r["rounds"], "round")}, {r["minutes"]:.0f} min, ${r["cost"]:.2f}</p>'
                     + (f'<p class="facts">{e(r["why"][:600])}</p>' if r["why"] else "") + (f'<details><summary>How each requirement was tested</summary><ul>{"".join(items)}</ul></details>' if items else "")
                     + (f'<details><summary>Bugs caught</summary><ul>{bugs}</ul></details>' if bugs else "") + (f'<details><summary>What you asked to change</summary><ul>{"".join(f"<li>{e(x)}</li>" for x in r["owner"])}</ul></details>' if r["owner"] else "") + "</article>")
    return (f'<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Agent team track record</title><style>{CSS}</style><main><h1>Agent team track record</h1>'
            f'<p class="dim">Updated {time.strftime("%B %-d, %Y at %-I:%M %p")}. A ticket only counts as right once a person accepts it.</p><div class="stats">' + "".join(f"<div><b>{e(a)}</b><span class=dim>{e(b)}</span></div>" for a, b in stats)
            + "</div>" + ("".join(cards) or "<p>No tickets yet. Run one with <code>python3 team.py run KEY</code>.</p>") + "</main></html>")

def write():
    out = ROOT / "runs/track-record.html"; out.write_text(page(runs())); return out
