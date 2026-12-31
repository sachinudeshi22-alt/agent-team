"""What the team keeps from one ticket to the next. Two kinds, both only with the owner's say:
checks (scripts that proved a bug, rerun on every later ticket) and lessons (short rules an agent is told)."""
import json
from project import P
import rules

MAX_LESSONS = 8  # every extra line costs money on every run, and long rule files do not help agents

def load(): f = P.dir / "lessons.json"; return json.loads(f.read_text()) if f.exists() else []
def save(ls): (P.dir / "lessons.json").write_text(json.dumps(ls, indent=1))

def lessons_for(role):
    ls = [x["rule"] for x in load() if x["status"] == "approved" and x["role"] in (role, "everyone")] if P.name and P.dir.exists() else []
    return "\n# Lessons from earlier tickets, approved by the owner\n" + "\n".join(f"- {r}" for r in ls) if ls else ""

def propose(key, found):
    ls, new = load(), []
    for x in found[:2]:
        if any(rules.squash(x["rule"]) == rules.squash(y["rule"]) for y in ls): continue
        new.append({"id": max([y["id"] for y in ls + new] or [0]) + 1, "status": "proposed", "ticket": key, **x})
    save(ls + new); return new

def decide(n, status):
    ls = load(); hit = next((x for x in ls if x["id"] == n), None)
    if not hit: return f"There is no lesson {n}"
    if status == "approved" and sum(x["status"] == "approved" for x in ls) >= MAX_LESSONS: return f"{MAX_LESSONS} lessons are already in use. Drop one first."
    hit["status"] = status; save(ls); return f"Lesson {n} {status}."

def keep_checks(key, bugs):
    """The owner accepted the ticket: its proven bugs become checks for every later ticket."""
    d = P.dir / "checks"; n = 0
    for i, b in enumerate(bugs, 1):
        if not b.get("fixed") or "script" not in b: continue
        d.mkdir(exist_ok=True); n += 1
        (d / f"{key.lower()}-{i}.json").write_text(json.dumps({k: b[k] for k in ("title", "expected", "actual", "script")}, indent=1))
    return n

def kept():
    return [{**json.loads(f.read_text()), "repro": f"qa/kept-{f.stem}.mjs", "id": f.stem} for f in sorted((P.dir / "checks").glob("*.json"))]
