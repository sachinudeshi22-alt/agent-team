"""A live diary of each run, one JSON line per thing that happens, in runs/KEY/events.jsonl.
The control room reads it. Nothing else depends on it, so a failed write never stops a run."""
import json, os, re, time
from project import ROOT

RUNNING = "runs/.running.json"
_file = None

def start(key, fresh):
    """Begin (or continue) the diary for a ticket and say which one is being worked on."""
    global _file
    _file = ROOT / "runs" / key / "events.jsonl"
    if fresh: _file.unlink(missing_ok=True)
    (ROOT / RUNNING).write_text(json.dumps({"key": key, "pid": os.getpid(), "since": time.time()}))

def stop():
    global _file
    _file = None; (ROOT / RUNNING).unlink(missing_ok=True)

def emit(kind, **data):
    if not _file: return
    try:
        with open(_file, "a") as f: f.write(json.dumps({"t": round(time.time(), 1), "kind": kind, **data}) + "\n")
    except OSError: pass

def describe(tool, a):
    """One tool call as (verb, what), in words a person who does not code can follow."""
    s = lambda k: re.sub(r"\s+", " ", str(a.get(k) or "")).strip()
    path = lambda: re.sub(r"^.*/workspaces/[^/]+/", "", s("file_path"))
    if tool == "Read": return "Read", path()
    if tool == "Write": return "Wrote", path()
    if tool == "Edit": return "Edited", path()
    if tool in ("Glob", "Grep"): return "Searched for", s("pattern")
    if tool == "Bash":
        c = s("command"); m = re.match(r"(agentsh|addpkg|addui)\s+(.*)", c)
        if m and m[1] == "agentsh": return "Ran", m[2].strip("'\"")
        return ("Installed", m[2]) if m else ("Ran", c)
    if tool.startswith("mcp__playwright__browser_"):
        t = tool.removeprefix("mcp__playwright__browser_")
        return {"navigate": ("Opened", s("url")), "click": ("Clicked", s("element") or "the page"), "type": ("Typed into", s("element") or "a field"), "take_screenshot": ("Took a screenshot", s("filename").split("/")[-1]),
                "resize": ("Resized the browser to", f"{s('width')} by {s('height')}"), "press_key": ("Pressed", s("key")), "snapshot": ("Looked at the page", ""), "console_messages": ("Checked for page errors", ""),
                "network_requests": ("Checked network calls", "")}.get(t, ("Used the browser", t.replace("_", " ")))
    if tool.startswith("mcp__context7"): return "Looked up docs", s("libraryName") or s("query")
    if tool.startswith("mcp__shadcn"): return "Browsed UI components", s("query")
    if tool == "StructuredOutput": return "Handed in the result", ""
    return "Used", tool.replace("mcp__", "").replace("__", " ")

def watch(n, role, line):
    """Turn one line of an agent's live output into diary entries."""
    content = (line.get("message") or {}).get("content") if line.get("type") in ("assistant", "user") else None
    for c in content if isinstance(content, list) else []:
        if c.get("type") == "text" and line["type"] == "assistant" and c["text"].strip(): emit("say", n=n, role=role, text=c["text"].strip()[:1500])
        elif c.get("type") == "tool_use": verb, what = describe(c["name"], c.get("input") or {}); emit("act", n=n, role=role, id=c["id"], verb=verb, what=what[:400])
        elif c.get("type") == "tool_result" and c.get("is_error"):
            text = c.get("content"); text = text if isinstance(text, str) else " ".join(x.get("text", "") for x in text or [] if isinstance(x, dict))
            emit("problem", n=n, id=c.get("tool_use_id"), blocked=bool(re.search(r"permission|requires approval|not allowed", text, re.I)), text=text[:300])
