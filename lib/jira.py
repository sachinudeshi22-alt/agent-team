"""Jira through the mcp-atlassian MCP server. Only the pipeline calls this, never an agent,
so text inside a ticket cannot make an agent post, edit or delete anything in Jira."""
import json, subprocess
from project import ROOT

class JiraError(Exception): pass

def settings():
    f = ROOT / ".env"
    kv = dict(l.split("=", 1) for l in f.read_text().splitlines() if "=" in l and not l.startswith("#")) if f.exists() else {}
    kv = {k.strip(): v.strip().strip("\"'") for k, v in kv.items() if k.strip().startswith("JIRA_")}
    if not all(kv.get(k) for k in ("JIRA_URL", "JIRA_USERNAME", "JIRA_API_TOKEN")): raise JiraError("Jira is not set up. Copy .env.example to .env and fill it in.")
    return kv

class Jira:
    def __init__(self, env=None): self.env = env or settings()
    def __enter__(self):
        self.p = subprocess.Popen([ROOT / ".venv/bin/mcp-atlassian"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                  env={"PATH": "/usr/bin:/bin", "HOME": str(ROOT / "runs"), "ENABLED_TOOLS": "jira_get_issue,jira_add_comment,jira_create_issue", **self.env})
        self.n = 0
        self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "agent-team", "version": "1"}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"}); return self
    def __exit__(self, *exc): self.p.terminate(); self.p.wait(10); self.p.stdin.close(); self.p.stdout.close()
    def _send(self, m): self.p.stdin.write(json.dumps(m) + "\n"); self.p.stdin.flush()
    def _rpc(self, method, params):
        self.n += 1; self._send({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})
        for line in self.p.stdout:
            m = json.loads(line)
            if m.get("id") == self.n:
                if "error" in m: raise JiraError(m["error"]["message"])
                return m["result"]
        raise JiraError("The Jira connector stopped unexpectedly")
    def call(self, name, **a):
        r = self._rpc("tools/call", {"name": name, "arguments": a}); text = r["content"][0]["text"] if r.get("content") else ""
        if r.get("isError"): raise JiraError(text)
        return json.loads(text)
    def ticket(self, key):
        i = self.call("jira_get_issue", issue_key=key, comment_limit=30)
        body = lambda c: c.get("body") or ""
        return {"key": key, "source": "jira", "title": i.get("summary", ""), "description": i.get("description") or "", "comments": [body(c) for c in i.get("comments", []) if not body(c).startswith("agent-team:")]}
    def comment(self, key, text): self.call("jira_add_comment", issue_key=key, body="agent-team: " + text)
    def create(self, project, title, description): return self.call("jira_create_issue", project_key=project, summary=title, issue_type="Task", description=description)
