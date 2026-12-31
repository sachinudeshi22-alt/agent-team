"""Build docs/, a read-only site anyone can open: a front page, the demo, and the control room showing one finished run.
Run from the project folder: python3 lib/site.py INV-1"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import panel
from project import ROOT

def clean(x):
    """No folder names from this computer in anything that goes online."""
    text = json.dumps(x).replace(f"{ROOT}/", "")
    text = re.sub(r"/private/tmp/[^\"\\ ]*", "a temporary file", text)
    text = text.replace("Claude requested permissions to", "The agent asked to").replace("Claude Code may only", "agents may only")
    return re.sub(r"/Users/[^/\"\\ ]+", "~", text)

def build(key):
    out = ROOT / "docs"; run = panel.read(ROOT / f"runs/{key}/state.json")
    if not (run or {}).get("finished"): sys.exit(f"{key} has no finished run to show")
    subprocess.run(["npm", "run", "build"], cwd=ROOT / "panel", env={**os.environ, "SITE": "1"}, check=True, stdout=subprocess.DEVNULL)
    api = out / "room/api"; (api / "jobs" / key).mkdir(parents=True); (api / "shots").mkdir()
    state = panel.everything(); state["jobs"] = [j for j in state["jobs"] if j["key"] == key or j["column"] == "queued"]
    (api / "state.json").write_text(clean(state))
    for j in state["jobs"]: (api / f"jobs/{j['key']}.json").write_text(clean(panel.job(j["key"], run if j["key"] == key else {}, None, True)))
    (api / f"jobs/{key}/changes.json").write_text(clean(panel.changes(key)))
    shutil.copytree(ROOT / f"runs/{key}/shots", api / "shots" / key)
    shutil.copytree(ROOT / "demo", out / "demo", dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.mp4", "*.png"))
    font = lambda n: next((out / "room/assets").glob(f"{n}-latin-wght-normal-*.woff2")).relative_to(out).as_posix()
    (out / "index.html").write_text((ROOT / "site.html").read_text().replace("HEAD", font("schibsted-grotesk")).replace("BODY", font("instrument-sans"))); (out / ".nojekyll").touch()
    print(f"Built {out}. Check it before you push: everything in it becomes public.")

if __name__ == "__main__": build(sys.argv[1] if len(sys.argv) > 1 else "INV-1")
