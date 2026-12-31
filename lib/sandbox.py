"""Run agent-written code locked down: writes only in the workspace, network only to this machine,
no reading the rest of the home folder or of this project, and no access to the owner's own databases."""
import os, signal, subprocess, sys
from pathlib import Path
import databases
from project import P, ROOT, TEST_PORTS

TMP = Path(f"/private/tmp/agent-team-{os.getuid()}")  # short, because Chrome puts a socket here
PATH = "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin"

def env():
    e = {"PATH": (f"{P.ws}/.venv/bin:" if P.python else "") + PATH, "HOME": str(P.ws / ".tmp"), "TMPDIR": str(TMP), "MAC_CHROMIUM_TMPDIR": str(TMP), "LANG": "en_US.UTF-8", "CI": "1", "NO_COLOR": "1", "PYTHONDONTWRITEBYTECODE": "1", **P.urls, **P.env}
    return e | databases.urls()

def command(argv, internet=False):
    (P.ws / ".tmp").mkdir(exist_ok=True); TMP.mkdir(mode=0o700, exist_ok=True)
    q = lambda p: f'"{p}"'
    # An allow-list on purpose: a deny rule for 5432 does not override a broader localhost allow.
    ports = (["*:443"] if internet else [f"localhost:{n}" for n in (*databases.ports(), *(x["port"] for x in P.services), *TEST_PORTS)])
    net = "".join(f'(allow network-outbound (remote ip "{p}"))' for p in ports) + ('(allow network-outbound (literal "/private/var/run/mDNSResponder"))' if internet else "")
    profile = f"""(version 1)(allow default)
(deny network-outbound){net}
(allow network-outbound (remote unix-socket (subpath {q(TMP)})))
(deny file-write*)(allow file-write* (subpath {q(P.ws)}) (subpath {q(TMP)}) (literal "/dev/null") (literal "/dev/tty") (subpath "/dev/fd") (literal "/dev/dtracehelper"))
(deny file-write* (subpath {q(P.ws / '.git')}))
(deny file-read-data (subpath {q(Path.home())}) (subpath {q(ROOT)}))
(allow file-read-data (subpath {q(P.ws)}) (subpath {q(ROOT / 'node_modules')}) (literal {q(ROOT / 'package.json')}))"""
    return ["/usr/bin/sandbox-exec", "-p", profile, *argv]

def run(cmd, cwd=".", timeout=180, internet=False):
    """Run a shell command string. Returns (exit code, combined output)."""
    p = subprocess.Popen(command(["/bin/bash", "-c", cmd], internet), cwd=P.ws / cwd, env=env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
    try: out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL); out, _ = p.communicate(); return 124, out + f"\n[timed out after {timeout}s]"
    return p.returncode, out

if __name__ == "__main__":
    code, out = run(" ".join(sys.argv[1:]))
    print(out if len(out) < 20000 else out[:6000] + "\n...[cut]...\n" + out[-14000:], end="")
    sys.exit(code)
