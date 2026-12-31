"""Which app the team is working on. Everything about an app lives in projects/NAME/project.json,
outside the workspace, so an agent cannot change its own commands, folders or ports."""
import json, os, re, shutil, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATABASES, DATABASE_PORTS, TEST_PORTS = ("postgres", "mysql", "mongodb", "redis"), range(5544, 5548), range(4101, 4110)
NAME, FOLDERS = r"[a-z0-9][a-z0-9-]{0,40}", ("backend", "frontend")

class ProjectError(Exception): pass

def databases_of(s): return s.get("databases") or (["postgres"] if s.get("database") else [])  # `database: true` is the older spelling

def problems(s):
    """Everything wrong with a settings dict. Also used on settings an agent proposed."""
    out = []
    def path(p, what):
        parts = Path(p).parts
        if not p or p.startswith(("/", "~")) or ".." in parts or re.search(r"[*?\[\](),\n]", p): out.append(f"{what}: '{p}' must be a plain path inside the app")
        return parts
    if not s["prefixes"] or not all(re.fullmatch(r"[A-Z][A-Z0-9]*", p) for p in s["prefixes"]): out.append("prefixes must look like ABC")
    if not s["areas"] or set(s["areas"]) - set(FOLDERS) or not all(s["areas"].values()): out.append("areas must list folders for backend, frontend or both")
    for role, ps in s["areas"].items():
        for p in ps:
            parts = path(p, role)
            if not parts or parts[0] in (".git", "qa", ".tmp", ".venv", ".claude"): out.append(f"{role}: '{p}' cannot be a work folder")
    if s.get("contract") and len(path(s["contract"], "contract")) < 2: out.append("contract must be a file in its own folder, such as api/openapi.yaml")
    for d in [*s["npm"], *(x["cwd"] for k in ("reset", "services", "checks") for x in s[k]), *(s[k] for k in ("python", "shadcn") if s.get(k))]: path(d, "folder")
    ports = [x["port"] for x in s["services"]]
    if len(set(ports)) != len(ports) or any(not 1024 < p < 65536 or p in (*DATABASE_PORTS, 5432, 3306, 6379, 27017, *TEST_PORTS) for p in ports): out.append(f"each service needs its own port, not a database port, {DATABASE_PORTS[0]} to {DATABASE_PORTS[-1]} or {TEST_PORTS[0]} to {TEST_PORTS[-1]}")
    names = [x["var"] for x in s["services"]]
    if len(set(names)) != len(names) or not all(re.fullmatch(r"[A-Z]+_URL", v) for v in names) or {"DATABASE_URL", "MYSQL_URL", "MONGODB_URL", "REDIS_URL"} & set(names): out.append("each service needs its own var, such as API_URL or WEB_URL")
    if set(s["env"]) & {"PATH", "HOME", "TMPDIR", "DATABASE_URL", "MYSQL_URL", "MONGODB_URL", "REDIS_URL", *names}: out.append("env cannot replace PATH, HOME, TMPDIR, DATABASE_URL or a service address")
    if not all(x["ready"].startswith("/") for x in s["services"]): out.append("ready must be a path such as /")
    if set(databases_of(s)) - set(DATABASES): out.append("databases must be from: " + ", ".join(DATABASES))
    if not s["checks"]: out.append("at least one check is needed")
    return out

class Project:
    """The current app. `P.use(name)` fills it in; every other module reads P."""
    name = None
    def use(self, name):
        if not re.fullmatch(NAME, name): raise ProjectError(f"'{name}' is not a project name")
        self.dir, self.ws = ROOT / "projects" / name, ROOT / "workspaces" / name
        f = self.dir / "project.json"
        if not f.exists(): raise ProjectError(f"There is no project called {name}. Projects: {', '.join(names()) or 'none'}")
        return self.fill(name, json.loads(f.read_text()))
    def fill(self, name, s):
        bad = problems(s)
        if bad: raise ProjectError(f"projects/{name}/project.json: " + "; ".join(bad))
        self.name, self.dir, self.ws, self.s = name, ROOT / "projects" / name, ROOT / "workspaces" / name, s
        for k in ("prefixes", "about", "areas", "npm", "reset", "services", "env", "checks"): setattr(self, k, s[k])
        self.databases = databases_of(s); self.base = s.get("base", "main"); self.contract, self.python, self.shadcn = s.get("contract"), s.get("python"), s.get("shadcn")
        self.urls = {x["var"]: f"http://localhost:{x['port']}" for x in self.services}
        return self
    def facts(self):
        """What every agent is told about the app."""
        o = [self.about, *(f"- The {r} folders are {', '.join(f'`{p}`' for p in ps)}." for r, ps in self.areas.items())]
        o += [f"- The {x['name']} runs at {self.urls[x['var']]} (`{x['var']}` in scripts) when services are up." for x in self.services] or ["- This app has no server. Check it by running its commands."]
        import databases  # here, because it reads P
        if self.databases: o.append("- Test databases, for commands run through `agentsh`: " + ", ".join(f"{n} in `${databases.ENGINES[n]['var']}`" for n in self.databases) + ". They hold invented data and are reset between stages. Reach them with the app's own driver" + (""", or `agentsh 'psql "$DATABASE_URL" -c "select 1"'`.""" if "postgres" in self.databases and databases.tool("psql") else "."))
        if self.contract: o.append(f"- The API is described in `{self.contract}` (OpenAPI 3.1).")
        o.append("- Code will run these checks on your work: " + "; ".join(f"`cd {c['cwd']} && {c['run']}`" for c in self.checks) + ".")
        if self.npm or self.python: o.append("- Install a package with " + " or ".join([f"`addpkg {d} NAME`" for d in self.npm] + (["`addpkg python NAME==VERSION` (then add it to the requirements file)"] if self.python else [])) + ".")
        if self.shadcn: o.append(f"- `addui init` sets up shadcn/ui and `addui button card` adds components. Tailwind must be set up first: `addpkg {self.shadcn} tailwindcss @tailwindcss/vite`, the Vite plugin, `@import \"tailwindcss\"` in the CSS, and an `@/*` path alias. Use it only if the change benefits.")
        return "\n".join(o)

def names(): return sorted(f.parent.name for f in (ROOT / "projects").glob("*/project.json"))

def unpack():
    """Give each sample app in examples/ its own workspace the first time, so there is something to try."""
    for src in sorted((ROOT / "examples").glob("*/")):
        ws = ROOT / "workspaces" / src.name
        if ws.exists() or not (ROOT / "projects" / src.name / "project.json").exists(): continue
        shutil.copytree(src, ws, ignore=shutil.ignore_patterns("node_modules", "data"))
        git = lambda *a: subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *a], cwd=ws, check=True, capture_output=True)
        git("init", "-qb", "main"); git("config", "user.name", "Agent team"); git("config", "user.email", "agent-team@example.com")
        (ws / ".git/info/exclude").write_text(".tmp/\nqa/\n.venv/\nnode_modules/\n__pycache__/\n")
        git("add", "-A"); git("commit", "-qm", f"Sample app: {src.name}")

def find(key, ticket=None):
    """The project a ticket belongs to: named in the ticket file, or by the letters in its key."""
    if ticket and ticket.get("project"): return ticket["project"]
    hits = [n for n in names() if key.split("-")[0].upper() in json.loads((ROOT / "projects" / n / "project.json").read_text())["prefixes"]]
    if len(hits) == 1: return hits[0]
    raise ProjectError(f"No single project uses ticket keys like {key}. Add the prefix to a project's project.json, or a \"project\" to the ticket file.")

P = Project()
if os.environ.get("AGENT_TEAM_PROJECT"): P.use(os.environ["AGENT_TEAM_PROJECT"])  # set for the commands agents run
