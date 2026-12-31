"""A requirement is proven when one script fails on the old version and passes on the new one, and our code ran it both times.
QA writes the script. QA's own word that something passed is only ever shown as that."""
import re, shutil, subprocess
from project import P, ROOT
import rules, sandbox, services

SCRIPT = "qa/accept.mjs"  # run as: node qa/accept.mjs ID. Exits 0 when that requirement holds, 7 when it does not
SAYS = {"proven": "Proven: failed before this change, passes now.", "kept": "Passes now, and did before this change too.", "now": "Passes now. The old version could not be run to compare.", "word": "QA's word only, no script proves it."}

def holds(text, ids):
    """Which requirements hold on the version in P.ws, on fresh data. None if that version would not start."""
    (P.ws / "qa").mkdir(exist_ok=True); (P.ws / SCRIPT).write_text(text)
    with services.App() as app:
        if app.error: return None
        ok = lambda i: rules.reproduce({"repro": SCRIPT}, i)[0] == "gone"
        return set() if ok("no-such-id") else {i for i in ids if ok(i)}  # a script that passes for a made-up id is not checking anything

def on_old_version(git, text, ids):
    """The same script on a throwaway copy of the app as it was. The real workspace is never touched."""
    ws, old = P.ws, ROOT / "workspaces" / f".before-{P.name}"
    shutil.rmtree(old, ignore_errors=True)
    try:
        subprocess.run(["cp", *(["-a", "--reflink=auto"] if sandbox.LINUX else ["-cR"]), ws, old], check=True, capture_output=True); P.ws = old
        git("checkout", "-q", "-f", P.base); git("clean", "-fdq"); return holds(text, ids)
    except (subprocess.CalledProcessError, RuntimeError): return None
    finally: P.ws = ws; shutil.rmtree(old, ignore_errors=True)

def prove(git, criteria):
    """{id: a key of SAYS} for every requirement QA passed."""
    ids = [c["id"] for c in criteria if c["result"] == "pass"]; f = P.ws / SCRIPT
    can = [i for i in ids if re.fullmatch(r"[\w.-]+", i)] if f.is_file() and not f.is_symlink() else []
    if not can: return dict.fromkeys(ids, "word")
    text = f.read_text(); now = holds(text, can) or set(); before = on_old_version(git, text, sorted(now)) if now else set()
    return {i: "word" if i not in now else "now" if before is None else "kept" if i in before else "proven" for i in ids}
