"""Start one agent: the same model each time, with its own instructions, tools and permissions."""
import json, os, subprocess, tempfile, threading, time
from pathlib import Path
import events, learn
from project import P, ROOT
from sandbox import PATH

MODEL, EFFORT, AGENT_CAP = "claude-opus-5-6", "medium", 6.0
BIN = ROOT / "node_modules/.bin"
def mcp(): return {
    "context7": {"command": str(BIN / "context7-mcp"), "args": []},
    "shadcn": {"command": str(BIN / "shadcn"), "args": ["mcp"]},
    "playwright": {"command": str(BIN / "playwright-mcp"), "args": ["--headless", "--isolated", "--browser", "chrome", "--allowed-origins", ";".join(P.urls.values()) or "http://localhost:4101", "--output-dir", str(P.ws / "qa/shots")]},
}
BROWSER = ["mcp__playwright__browser_" + t for t in ("navigate", "navigate_back", "click", "type", "fill_form", "select_option", "press_key", "hover", "snapshot", "find", "take_screenshot", "resize", "wait_for", "console_messages", "network_requests", "tabs", "handle_dialog", "file_upload")]
# Scoped on purpose: a bare "Read" rule would let an agent open any file on the machine, .env included.
READ, SH = ["Read(./**)"], ["Bash(agentsh *)"]
CODE = READ + SH + ["Bash(addpkg *)", "mcp__context7"]
def edits(*paths): return [f"Edit({p}/**)" if (P.ws / p).is_dir() or not Path(p).suffix else f"Edit({p})" for p in paths]
def roles():  # role: (allowed tools, MCP servers)
    back, front = (edits(*P.areas.get(a, [])) for a in ("backend", "frontend"))
    kit = ["shadcn"] if P.shadcn else []; ui = [*front, *BROWSER, "Bash(designcheck *)", *(["Bash(addui *)", "mcp__shadcn"] if kit else [])]
    design = ["openspec"] + ([str(Path(P.contract).parent)] if P.contract else [])
    return {
        "product_manager": (READ, []), "scout": (READ, []), "coach": (READ, []),
        "architect": (READ + SH + edits(*design) + ["mcp__context7"], ["context7"]),
        "backend": (CODE + back, ["context7"]),
        "frontend": (CODE + ui, ["context7", "playwright", *kit]),
        "engineer": (CODE + back + (ui if front else []), ["context7", *(["playwright", *kit] if front else [])]),
        "qa": (READ + SH + ["Edit(qa/**)", *BROWSER], ["playwright"]),
        "reviewer": (READ + SH + ["Edit(qa/**)"], []),
    }
class AgentError(Exception): pass

def ask(role, prompt, schema, log, budget_left):
    tools, servers = roles()[role]; servers_on = mcp()
    system = (ROOT / "roles/shared.md").read_text().replace("{{APP}}", P.facts() if role != "scout" else "Nobody has set this app up yet. That is your job.") + "\n" + (ROOT / f"roles/{role}.md").read_text() + learn.lessons_for(role)
    if role == "frontend" or role == "engineer" and "frontend" in P.areas: system += "\n# Design guidance\n" + (ROOT / "vendor/frontend-design/SKILL.md").read_text()
    # Only what the CLI needs to run and sign in. Nothing from .env.
    env = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "TERM") if k in os.environ}
    env |= {"PATH": f"{ROOT / 'bin'}:{os.path.expanduser('~/.local/bin')}:{PATH}", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "MCP_TIMEOUT": "60000", "AGENT_TEAM_PROJECT": P.name, "ANTHROPIC_DEFAULT_HAIKU_MODEL": MODEL}
    cmd = ["claude", "-p", "--model", MODEL, "--effort", EFFORT, "--output-format", "stream-json", "--verbose", "--no-session-persistence", "--permission-mode", "default", "--setting-sources", "local", "--disable-slash-commands",
           "--strict-mcp-config", "--mcp-config", json.dumps({"mcpServers": {s: servers_on[s] for s in servers}}), "--append-system-prompt", system, "--tools", "Read,Glob,Grep,Bash,Edit,Write",
           "--max-budget-usd", f"{min(AGENT_CAP, budget_left):.2f}", "--json-schema", json.dumps(schema), "--allowedTools", *tools, "--disallowedTools", f"Read(/{ROOT}/.env)", f"Read(/{ROOT}/.env.*)"]
    print(f"  {role} working...", flush=True); t, n, r, late = time.time(), len(log), None, threading.Event()
    events.emit("agent_start", n=n, role=role)
    with tempfile.TemporaryFile("w+") as err:
        p = subprocess.Popen(cmd, cwd=P.ws, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True, errors="replace")
        timer = threading.Timer(2400, lambda: (late.set(), p.kill())); timer.start()
        try:
            try: p.stdin.write(prompt); p.stdin.close()
            except BrokenPipeError: pass
            for raw in p.stdout:
                try: line = json.loads(raw)
                except ValueError: continue
                if line.get("type") == "result": r = line
                else: events.watch(n, role, line)
            p.wait()
        finally:
            timer.cancel()
            if p.poll() is None: p.terminate(); p.wait(15)
        if late.is_set() or r is None:
            err.seek(0); why = f"{role} took longer than 40 minutes" if late.is_set() else f"{role} did not start: {err.read()[-500:]}"
            events.emit("agent_end", n=n, role=role, seconds=round(time.time() - t), ok=False); raise AgentError(why)
    log.append({"role": role, "seconds": round(time.time() - t), "cost_usd": r.get("total_cost_usd", 0), "turns": r.get("num_turns"), "models": list(r.get("modelUsage", {})),
                "denied": [{"tool": d.get("tool_name"), "input": str(d.get("tool_input"))[:200]} for d in r.get("permission_denials", [])], "output": r.get("structured_output")})
    print(f"  {role} done: {log[-1]['seconds']}s, ${log[-1]['cost_usd']:.2f}, {len(log[-1]['denied'])} blocked actions", flush=True)
    events.emit("agent_end", n=n, role=role, seconds=log[-1]["seconds"], cost=log[-1]["cost_usd"], ok=not r.get("is_error") and bool(r.get("structured_output")))
    if r.get("is_error") or not r.get("structured_output"): raise AgentError(f"{role} failed: {str(r.get('result') or r.get('subtype'))[:500]}")
    return r["structured_output"]
