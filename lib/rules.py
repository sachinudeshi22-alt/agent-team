"""The rules, enforced in code so no agent can talk its way around them."""
import base64, re, secrets
from pathlib import Path
from project import P
from sandbox import run

BUG_EXIT = 7  # a repro script exits 7 when the bug is present and 0 when it is gone

WITNESS = "data:text/javascript;base64," + base64.b64encode((Path(__file__).parent / "witness.mjs").read_bytes()).decode()

def squash(s): return re.sub(r"\s+", " ", s).strip().lower()

def grounded(criteria, ticket_text):
    """Rule 1: keep only requirements that quote the ticket and say how to check them."""
    keep, dropped, text = [], [], squash(ticket_text)
    for c in criteria:
        q = squash(c["ticket_quote"])
        (keep if len(q) >= 8 and q in text and c["how_to_check"].strip() else dropped).append(c)
    return keep, dropped

def reproduce(bug, arg=""):
    """Run a bug's script. Returns 'present', 'gone', 'invalid', or 'read' when it never ran the app.
    Finding words in the source shows what the code says, not what it does, so that is not proof."""
    named = re.findall(r"[\w.-]+\.mjs\b", bug["repro"])  # agents also write the bare name or the whole command
    if len(set(named)) == 1 and ".." not in bug["repro"] and not bug["repro"].startswith("/"): bug["repro"] = f"qa/{named[0]}"
    path = (P.ws / bug["repro"]).resolve()
    if path.parent != (P.ws / "qa").resolve() or path.suffix != ".mjs" or not path.is_file(): return "invalid", "repro must be an .mjs file directly in qa/"
    mark = secrets.token_hex(8)
    code, out = run(f"WITNESS={mark} node --import '{WITNESS}' 'qa/{path.name}' {arg}", timeout=90)
    ran = f"{mark}:ran" in out; out = re.sub(rf"\n?{mark}:\w+\n?", "", out)[-1500:]
    state = {BUG_EXIT: "present", 0: "gone"}.get(code, "invalid")
    return ("read", out + "\nThis script only looks at files. It never runs the app.") if state != "invalid" and not ran else (state, out)

def recheck(bug):
    """Rerun a proven bug from the script saved when it was proven, so nobody can pass by editing the script."""
    if "script" in bug: (P.ws / "qa").mkdir(exist_ok=True); (P.ws / bug["repro"]).write_text(bug["script"])
    return reproduce(bug)

def demonstrated(bugs):
    """Rule 2: only a bug whose script really shows it can send work back. The rest become notes."""
    real, notes = [], []
    for b in bugs:
        b = dict(b); state, out = reproduce(b)
        (real if state == "present" else notes).append({**b, "state": state, "output": out, **({"script": (P.ws / b["repro"]).read_text()} if state == "present" else {})})
    return real, notes

def unproven(name, bugs):
    """What the owner is told about findings that could not send work back."""
    return [f"{name}, found by reading and not proven: {b['title']}. {b['actual']}" if b["state"] == "read" else f"{name}, not reproduced: {b['title']}" for b in bugs]

SAFE = "easy to change later"
AMOUNTS = "wrong money amounts or money moved"
HARM = [AMOUNTS, "records lost or changed for good", "someone sees or does what they should not"]

def must_ask(decisions):
    """Rule 5: a guess that could cost money, records or privacy is the owner's to make, however sensible it looks."""
    # Leaving an existing figure alone when the ticket never mentions it is not a gamble, so that needs no question. Losing records or access always does.
    return [d for d in decisions if d["if_wrong"] != SAFE and not (d["if_wrong"] == AMOUNTS and d["leaves_as_is"])]

CARE = {
 "money": "Money: keep whole cents (or the smallest unit) end to end, never decimals. Round once, at the end. A total must equal the sum of the rows it stands for, to the cent. Never add different currencies.",
 "time": "Dates: check the first and last day of a month, the end of a year, and a time near midnight. A date must land in the same month for everyone.",
 "repeats": "Repeats: doing it twice (a double click, a retry after a lost connection, the same file again) must have the effect of doing it once.",
 "access": "Access: ask for another account's or person's record by its id, and make sure nothing leaks and nothing changes.",
 "deletes": "Records: nothing is removed or overwritten without a clear confirmation, nothing else goes with it unannounced, and if it fails halfway everything is as it was.",
}
def care(risks): return "\n\nTAKE CARE\n" + "\n".join(f"- {CARE[r]}" for r in risks) if risks else ""

def is_small(pm):
    """Rule 4: a written design is there so two developers build the same thing. Work on one side of the app goes to a single engineer, unless it is very large."""
    return len(pm["layers"]) == 1 and pm["files_expected"] <= 10
