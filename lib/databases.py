"""Test databases for the apps. Each one is empty, private to this computer, on its own port, and
thrown away. Uses the copy installed on this computer when there is one, otherwise Docker."""
import glob, os, shutil, subprocess, time
from project import P, ROOT

PLACES = os.pathsep.join(["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", *sorted(glob.glob("/usr/lib/postgresql/*/bin"), reverse=True), os.path.expanduser("~/.docker/bin"), "/Applications/Docker.app/Contents/Resources/bin"])
def tool(name): return shutil.which(name, path=PLACES)

# port: on this computer. inside: in the container. ready and reset run where the database is.
ENGINES = {
 "postgres": dict(port=5544, inside=5432, var="DATABASE_URL", url="postgres://agent@127.0.0.1:5544/app", image="postgres:17-alpine", env=["POSTGRES_USER=agent", "POSTGRES_HOST_AUTH_METHOD=trust"], needs=["initdb", "pg_ctl", "psql"],
    ready=["psql", "-h", "127.0.0.1", "-U", "agent", "-d", "postgres", "-qAtc", "SELECT 1"],
    reset=[["psql", "-h", "127.0.0.1", "-U", "agent", "-d", "postgres", "-q", "-v", "ON_ERROR_STOP=1", "-c", s] for s in ("DROP DATABASE IF EXISTS app WITH (FORCE)", "CREATE DATABASE app")],
    seed=("seed.sql", ["psql", "-h", "127.0.0.1", "-U", "agent", "-d", "app", "-q", "-v", "ON_ERROR_STOP=1"])),
 "mysql": dict(port=5545, inside=3306, var="MYSQL_URL", url="mysql://root@127.0.0.1:5545/app", image="mysql:8.4", env=["MYSQL_ALLOW_EMPTY_PASSWORD=yes", "MYSQL_ROOT_HOST=%"], needs=None,
    ready=["mysql", "-h", "127.0.0.1", "-uroot", "-e", "SELECT 1"], reset=[["mysql", "-h", "127.0.0.1", "-uroot", "-e", "DROP DATABASE IF EXISTS app; CREATE DATABASE app"]],
    seed=("seed.mysql.sql", ["mysql", "-h", "127.0.0.1", "-uroot", "app"])),
 "mongodb": dict(port=5546, inside=27017, var="MONGODB_URL", url="mongodb://127.0.0.1:5546/app", image="mongo:8", env=[], needs=None,
    ready=["mongosh", "--quiet", "--eval", "db.runCommand({ ping: 1 })"], reset=[["mongosh", "--quiet", "app", "--eval", "db.dropDatabase()"]], seed=("seed.mongo.js", ["mongosh", "--quiet", "app", "--file", "/dev/stdin"])),
 "redis": dict(port=5547, inside=6379, var="REDIS_URL", url="redis://127.0.0.1:5547/0", image="redis:8-alpine", env=[], needs=["redis-server", "redis-cli"],
    ready=["redis-cli", "ping"], reset=[["redis-cli", "flushall"]], seed=("seed.redis", ["redis-cli"])),
}
PORTS = {e["port"] for e in ENGINES.values()}
class DatabaseError(Exception): pass

def urls():
    out = {ENGINES[n]["var"]: ENGINES[n]["url"] for n in P.databases}
    if "mysql" in P.databases: out.setdefault("DATABASE_URL", ENGINES["mysql"]["url"])  # most MySQL apps look for this name
    return out
def ports(): return [ENGINES[n]["port"] for n in P.databases]

def native(name): e = ENGINES[name]; return bool(e["needs"]) and all(tool(t) for t in e["needs"])
def box(name): return f"agent-team-{name}"
def quiet(cmd, **k): return subprocess.run(cmd, capture_output=True, text=True, **k)

def client(name, cmd):
    """The same client command, on this computer or inside the container."""
    e = ENGINES[name]
    if native(name): return [tool(cmd[0]), "-p", str(e["port"]), *cmd[1:]]
    return [tool("docker"), "exec", "-i", box(name), *cmd]

def ours(name):
    """Never empty a database that somebody else is running on this port."""
    if not native(name): return not quiet([tool("docker"), "inspect", box(name)]).returncode
    if name == "redis": return str(ROOT / "runs") in quiet(client(name, ["redis-cli", "config", "get", "dir"])).stdout
    return not quiet([tool("pg_ctl"), "-D", ROOT / ".pg", "status"]).returncode

def start():
    for name in P.databases:
        if not native(name) and not tool("docker"): raise DatabaseError(f"This app needs {name}. Install {'it or ' if ENGINES[name]['needs'] else ''}Docker, start it, and try again.")
        if not quiet(client(name, ENGINES[name]["ready"])).returncode:
            if not ours(name): raise DatabaseError(f"Something else is using port {ENGINES[name]['port']}, perhaps another copy of this project. Stop it and try again.")
        else: (start_native if native(name) else start_docker)(name)
        for _ in range(120):
            p = quiet(client(name, ENGINES[name]["ready"]))
            if not p.returncode: break
            time.sleep(0.5)
        else: raise DatabaseError(f"{name} did not start: {(p.stderr or p.stdout)[-500:]}")
    empty(only_if_missing=True)

def start_native(name):
    (ROOT / "runs").mkdir(exist_ok=True); e, log = ENGINES[name], ROOT / f"runs/{name}.log"
    if name == "redis": subprocess.Popen([tool("redis-server"), "--port", str(e["port"]), "--bind", "127.0.0.1", "--save", "", "--appendonly", "no", "--daemonize", "yes", "--logfile", str(log), "--dir", str(ROOT / "runs")], stdout=subprocess.DEVNULL).wait(); return
    data = ROOT / ".pg"
    if not (data / "PG_VERSION").exists(): subprocess.run([tool("initdb"), "-D", data, "-U", "agent", "-A", "trust", "-E", "UTF8", "--locale=C"], check=True, capture_output=True)
    subprocess.run([tool("pg_ctl"), "-D", data, "-w", "-l", log, "-o", f"-p {e['port']} -c listen_addresses=127.0.0.1 -c unix_socket_directories=''", "start"], check=True, stdout=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C"})

def start_docker(name):
    e = ENGINES[name]; quiet([tool("docker"), "rm", "-f", box(name)])
    print(f"Starting {name} in Docker (the first time downloads it)...", flush=True)
    # Only reachable from this computer, and gone when it stops.
    p = quiet([tool("docker"), "run", "-d", "--rm", "--name", box(name), "-p", f"127.0.0.1:{e['port']}:{e['inside']}", *(x for v in e["env"] for x in ("-e", v)), e["image"]])
    if p.returncode: raise DatabaseError(f"Docker could not start {name}. Is Docker running?\n{p.stderr[-500:]}")

def empty(only_if_missing=False):
    """Back to an empty database. The app's own tests run before the first reset, so `start` makes sure one is there."""
    for name in P.databases:
        steps = ENGINES[name]["reset"]
        if only_if_missing:
            if name == "postgres" and quiet(client(name, [*ENGINES[name]["ready"][:-1], "SELECT 1 FROM pg_database WHERE datname = 'app'"])).stdout.strip(): continue
            if name == "mysql": steps = [["mysql", "-h", "127.0.0.1", "-uroot", "-e", "CREATE DATABASE IF NOT EXISTS app"]]
            if name in ("mongodb", "redis"): continue
        for cmd in steps:
            p = quiet(client(name, cmd))
            if p.returncode: raise DatabaseError(f"{name} could not be emptied: {p.stderr[-500:]}")

def seed():
    """Load the project's invented data. Returns an error message, or None."""
    for name in P.databases:
        file, cmd = ENGINES[name]["seed"]
        if not (P.dir / file).exists(): continue
        with open(P.dir / file) as f: p = quiet(client(name, cmd), stdin=f)
        if p.returncode: return f"{file} failed to load:\n{(p.stderr or p.stdout)[-2000:]}"

def stop():
    for name in P.databases:
        if not native(name): quiet([tool("docker"), "stop", box(name)]) if tool("docker") else None
        elif name == "redis": quiet(client(name, ["redis-cli", "shutdown", "nosave"]))
        else: quiet([tool("pg_ctl"), "-D", ROOT / ".pg", "-m", "fast", "stop"])
