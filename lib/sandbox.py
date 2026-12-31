"""Run agent-written code locked down: writes only in the workspace, network only to this machine,
no reading the rest of the home folder or of this project, and no access to the owner's own databases."""
import functools, os, shlex, shutil, signal, subprocess, sys
from pathlib import Path
import databases
from project import P, ROOT, TEST_PORTS

LINUX = sys.platform.startswith("linux")
TMP = Path(f"{'/tmp' if LINUX else '/private/tmp'}/agent-team-{os.getuid()}")  # short, because Chrome puts a socket here
PATH = "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin"

def env():
    e = {"PATH": (f"{P.ws}/.venv/bin:" if P.python else "") + PATH, "HOME": str(P.ws / ".tmp"), "TMPDIR": str(TMP), "MAC_CHROMIUM_TMPDIR": str(TMP), "LANG": "C.UTF-8" if LINUX else "en_US.UTF-8", "CI": "1", "NO_COLOR": "1", "PYTHONDONTWRITEBYTECODE": "1", **P.urls, **P.env}
    return e | databases.urls()

def command(argv, internet=False):
    (P.ws / ".tmp").mkdir(exist_ok=True); TMP.mkdir(mode=0o700, exist_ok=True)
    if LINUX: return linux(argv, internet)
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

GROUPS = {False: "agentbox", True: "agentnet"}  # made by .devcontainer/setup.sh. The firewall goes by which one a command runs as

@functools.lru_cache(maxsize=1)
def firewall(ports):
    """Agent commands reach only the test services, installs only https and name lookups. Raises if that cannot be set, so nothing ever runs open."""
    for tool, me in (("iptables", "127.0.0.1/32"), ("ip6tables", "::1/128")):
        rules = ["*filter", ":AGENTS - [0:0]", *(f"-A AGENTS -m owner --gid-owner {GROUPS[False]} -d {me} -p tcp --dport {p} -j RETURN" for p in ports),
                 f"-A AGENTS -m owner --gid-owner {GROUPS[True]} -p tcp --dport 443 -j RETURN", *(f"-A AGENTS -m owner --gid-owner {GROUPS[True]} -p {x} --dport 53 -j RETURN" for x in ("udp", "tcp")),
                 *(f"-A AGENTS -m owner --gid-owner {g} -m conntrack --ctstate ESTABLISHED --ctdir REPLY -j RETURN" for g in GROUPS.values()),  # a test server answering
                 *(f"-A AGENTS -m owner --gid-owner {g} -j REJECT" for g in GROUPS.values()), "COMMIT", ""]
        subprocess.run(["sudo", "-n", f"{tool}-restore", "-w", "5", "--noflush"], input="\n".join(rules), text=True, check=True, capture_output=True)
        hook = ["OUTPUT", "-j", "AGENTS"]
        if subprocess.run(["sudo", "-n", tool, "-w", "5", "-C", *hook], capture_output=True).returncode: subprocess.run(["sudo", "-n", tool, "-w", "5", "-I", *hook], check=True, capture_output=True)

def linux(argv, internet):
    """The same limits as on a Mac: bubblewrap for files, the firewall for the network."""
    if not shutil.which("bwrap"): raise RuntimeError("Agents need a sandbox to run in. On Linux, run .devcontainer/setup.sh first.")
    firewall(tuple(sorted({*databases.ports(), *(x["port"] for x in P.services), *TEST_PORTS})))
    b = ["bwrap", "--die-with-parent", "--unshare-pid", "--unshare-ipc", "--ro-bind", "/", "/", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", "/run"]
    if internet and Path("/run/systemd/resolve").is_dir(): b += ["--ro-bind", "/run/systemd/resolve", "/run/systemd/resolve"]
    for hidden in (Path.home(), Path("/workspaces"), ROOT):  # Codespaces keeps its own keys in /workspaces
        if hidden.is_dir(): b += ["--tmpfs", str(hidden)]
    b += ["--ro-bind", str(ROOT / "node_modules"), str(ROOT / "node_modules"), "--ro-bind", str(ROOT / "package.json"), str(ROOT / "package.json"), "--bind", str(P.ws), str(P.ws), "--bind", str(TMP), str(TMP)]
    if (P.ws / ".git").exists(): b += ["--ro-bind", str(P.ws / ".git"), str(P.ws / ".git")]
    return ["sg", GROUPS[internet], "-c", "exec " + shlex.join([*b, "--", *argv])]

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
