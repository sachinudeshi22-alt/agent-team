"""designcheck PATH: open a page of the running app at desktop and phone size and list design faults.
The rules are Impeccable's (Apache-2.0, github.com/pbakaus/impeccable), checked by code, not by a model."""
import json, platform, shlex, sys
from project import P, ROOT
from sandbox import run

PORT = 4109
ENGINE = ROOT / f"node_modules/@impeccable/cli-darwin-{'arm64' if platform.machine() == 'arm64' else 'x64'}/bin/impeccable"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SIZES = {"desktop": "1280,800", "phone": "500,844"}  # Chrome will not open a window narrower than 500

def scan(path="/"):
    """Returns [(size, rule, where, what)], or raises RuntimeError."""
    url, out = P.urls["WEB_URL"].rstrip("/") + "/" + path.lstrip("/"), []
    for size, window in SIZES.items():
        # Chrome and the engine both run inside the sandbox, so the page cannot reach anything the app cannot.
        # Chrome's own sandbox cannot start inside ours, hence --no-sandbox; Playwright does the same.
        cmd = f"""d=$(mktemp -d "$TMPDIR/dc.XXXXXX"); {shlex.quote(CHROME)} --headless=new --no-sandbox --remote-debugging-port={PORT} --user-data-dir="$d" --no-first-run --window-size={window} {shlex.quote(url)} >/dev/null 2>&1 & c=$!
trap 'kill $c 2>/dev/null; wait $c 2>/dev/null; rm -rf "$d"' EXIT
for i in $(seq 40); do curl -s localhost:{PORT}/json 2>/dev/null | grep -q '"url": "http://localhost' && break; sleep .25; done; sleep 1
{shlex.quote(str(ENGINE))} detect --cdp {PORT} --json --no-config 2>&1"""
        code, text = run(cmd, timeout=60)
        try: found = json.loads(text[text.index("["):text.rindex("]") + 1])
        except ValueError: raise RuntimeError(text[-600:] or f"no answer (exit {code})")
        out += [(size, f["name"], f.get("selector") or "", f.get("snippet") or f["description"]) for f in found]
    return out

if __name__ == "__main__":
    if "WEB_URL" not in P.urls: sys.exit("This app has no web page.")
    path = sys.argv[1] if len(sys.argv) > 1 else "/"
    try: found = scan(path)
    except RuntimeError as e: sys.exit(f"The design check could not run: {e}")
    print("\n".join(f"{s}: {n}. {what} [{where}]" for s, n, where, what in found) or "No design faults found.")
