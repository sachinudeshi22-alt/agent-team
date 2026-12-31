"""The control room: what it shows, what it refuses. Works in a temporary folder; starts no agents."""
import http.client, http.server, json, os, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "lib")]
import panel

PLAN = {"summary": "s", "criteria": [{"id": "AC1", "statement": "Shows it", "ticket_quote": "show it"}]}
QA = {"criteria": [{"id": "AC1", "result": "pass", "evidence": "seen"}], "bugs": []}
turn = lambda role, out: {"role": role, "seconds": 2, "cost_usd": .5, "output": out}

class Panel(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.r = Path(t.name)
        for d in ("tickets", "runs", "projects", "panel/dist"): (self.r / d).mkdir(parents=True)
        (self.r / "panel/dist/index.html").write_text("<meta content=__TOKEN__>"); (self.r / "secret.txt").write_text("SECRET")
        for p in (mock.patch.object(panel, "ROOT", self.r), mock.patch.object(panel.project, "names", return_value=[])): p.start(); self.addCleanup(p.stop)
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), panel.Handler); self.port = s.server_port
        threading.Thread(target=s.serve_forever, daemon=True).start(); self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
    def ask(self, method, path, body=None, **h):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5); h = {k.replace("_", "-"): v for k, v in h.items()}
        c.request(method, path, None if body is None else body if isinstance(body, str) else json.dumps(body), h); r = c.getresponse(); out = r.read().decode(); c.close(); return r.status, out
    def post(self, what, body): return self.ask("POST", f"/api/{what}", body, X_Panel_Token=panel.TOKEN)
    def ticket(self, key="UT-1", state=None, events=(), **t):
        (self.r / f"tickets/{key}.json").write_text(json.dumps({"title": "T", "description": "show it", **t})); d = self.r / "runs" / key; d.mkdir(exist_ok=True)
        if state is not None: (d / "state.json").write_text(json.dumps({"project": "p", "title": "T", **state}))
        if events: (d / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
    def job(self, key="UT-1"): return json.loads(self.ask("GET", f"/api/jobs/{key}")[1])

    def test_other_sites_are_refused(self):
        for h in ({"Host": "evil.example"}, {"Origin": "https://evil.example"}, {"Origin": "http://localhost:1"}): self.assertEqual(self.ask("GET", "/api/state", **h)[0], 403, h)
        self.assertEqual(self.ask("GET", "/api/state", Origin=f"http://localhost:{self.port}", Host=f"localhost:{self.port}")[0], 200)
        with mock.patch.object(panel, "SPACE", "my-space"):
            h = f"my-space-{self.port}.app.github.dev"; self.assertEqual(self.ask("GET", "/api/state", Origin=f"https://{h}", Host=h)[0], 200); self.assertEqual(self.ask("GET", "/api/state", Host=f"other-{self.port}.app.github.dev")[0], 403)
    def test_actions_need_the_page_token(self):
        with mock.patch.object(panel, "act") as act:
            self.assertEqual(self.ask("POST", "/api/run", {"key": "UT-1"})[0], 403); self.assertEqual(self.ask("POST", "/api/run", {"key": "UT-1"}, X_Panel_Token="no")[0], 403); act.assert_not_called()
    def test_files_outside_the_page_stay_private(self):
        for p in ("/../../secret.txt", "/%2e%2e/%2e%2e/secret.txt", "/api/shots/UT-1/../../secret.txt", "/api/shots/UT-1/..%2f..%2fsecret.txt", "/api/jobs/..%2f..%2fsecret/changes"): self.assertNotIn("SECRET", self.ask("GET", p)[1], p)
    def test_bad_requests_do_not_crash(self):
        for what, body in (("run", {"key": "../x"}), ("run", {}), ("run", "not json"), ("run", []), ("nope", {"key": "UT-1"}), ("lesson", {"project": "x"}), ("revise", {"key": "UT-1", "text": " "}), ("stop", {"key": "UT-1"})): self.assertEqual(self.post(what, body)[0], 400, (what, body))
        self.assertEqual(self.ask("POST", "/api/run", "x" * 100_001, X_Panel_Token=panel.TOKEN)[0], 413)
    def test_words_cannot_become_options(self):
        self.ticket(state={"finished": True})
        with mock.patch.object(panel, "team", return_value=None) as t: self.assertEqual(self.post("revise", {"key": "UT-1", "text": "--resume"})[0], 200)
        self.assertEqual(t.call_args[0], ("revise", "UT-1", "--", "--resume"))
    def test_answer_is_added_to_the_ticket_then_continues(self):
        self.ticket(state={"stopped": "Which?", "stop_kind": "question"}); self.assertEqual(self.job()["need"], {"kind": "question", "text": "Which?"})
        with mock.patch.object(panel, "team", return_value=None) as t: self.post("answer", {"key": "UT-1", "text": "Blue"})
        self.assertEqual(json.loads((self.r / "tickets/UT-1.json").read_text())["comments"], ["Blue"]); self.assertEqual(t.call_args[0], ("run", "UT-1", "--resume"))
    def test_live_steps_and_problems(self):
        self.ticket(state={}, events=[{"t": 1, "kind": "stage", "name": "Build"}, {"t": 2, "kind": "agent_start", "n": 0, "role": "engineer"}, {"t": 3, "kind": "act", "n": 0, "role": "engineer", "id": "a", "verb": "Ran", "what": "x"}, {"t": 4, "kind": "problem", "n": 0, "id": "a", "blocked": True, "text": "no"}])
        with mock.patch.object(panel, "running", return_value={"key": "UT-1", "pid": 1, "since": 1}): j = self.job(); team = json.loads(self.ask("GET", "/api/state")[1])["team"]
        self.assertEqual((j["column"], j["now"]["role"], j["turns"][0]["acts"][0]["problem"]), ("implement", "engineer", "blocked")); self.assertEqual(next(m for m in team if m["role"] == "engineer")["working"]["count"], 1)
        with mock.patch.object(panel, "running", return_value=None): j = self.job()  # the same diary once the process is gone
        self.assertEqual((j["now"], j["turns"][0]["state"], j["column"]), (None, "failed", "implement"))
    def test_runs_from_before_the_diary(self):
        self.ticket(state={"finished": True, "done": {"Plan": PLAN, "QA": QA}, "log": [turn("product_manager", PLAN), turn("qa", QA)]}); j = self.job()
        self.assertEqual((j["recorded"], j["passed"], j["criteria"], j["need"]["kind"], j["cost"]), (False, 1, 1, "review", 1.0)); self.assertEqual([t["role"] for t in j["turns"]], ["product_manager", "qa"])
    def test_a_cut_off_turn_is_kept_when_it_is_done_again(self):
        go = lambda t: {"t": t, "kind": "agent_start", "n": 0, "role": "qa"}
        self.ticket(state={"log": [turn("qa", QA)]}, events=[go(1), {"t": 2, "kind": "agent_end", "n": 0, "role": "qa", "seconds": 1, "ok": False}, go(3), {"t": 4, "kind": "agent_end", "n": 0, "role": "qa", "seconds": 2, "ok": False}, go(5), {"t": 9, "kind": "agent_end", "n": 0, "role": "qa", "seconds": 4, "cost": .5, "ok": True}])
        self.assertEqual([(t["start"], t["state"]) for t in self.job()["turns"]], [(1, "failed"), (3, "failed"), (5, "done")])
    def test_a_cut_off_turn_stops_counting(self):
        self.ticket(state={}, events=[{"t": 10, "kind": "agent_start", "n": 0, "role": "qa"}, {"t": 15, "kind": "stopped", "text": "x"}, {"t": 99, "kind": "run_start", "how": "run"}]); self.assertEqual(self.job()["turns"][0]["seconds"], 5)
    def test_accepted_work_is_done(self): self.ticket(state={"finished": True, "verdict": {"result": "accepted", "why": ""}}); j = self.job(); self.assertEqual((j["column"], j["need"]), ("done", None)); self.assertEqual(j["steps"], ["done", "skipped", "done", "done", "done"])
    def test_steps_follow_a_bug(self):
        self.ticket(state={"done": {"Plan": {**PLAN, "kind": "bug"}}}, events=[{"t": 1, "kind": "stage", "name": "Investigate"}])
        with mock.patch.object(panel, "running", return_value={"key": "UT-1", "pid": 1, "since": 1}): self.assertEqual((self.job()["kind"], self.job()["steps"]), ("bug", ["done", "now", "todo", "todo", "todo"]))
        self.assertEqual(self.job()["steps"][1], "you")
    def test_pull_request_trouble_reaches_the_inbox(self):
        self.ticket(state={"finished": True, "pr": "https://github.com/o/r/pull/1", "verdict": {"result": "accepted", "why": ""}}); w = {"state": "OPEN", "at": 1, "failing": [{"name": "build"}], "waiting": 0, "passing": 0, "comments": 1}
        (self.r / "runs/UT-1/pr.json").write_text(json.dumps(w)); j = self.job(); self.assertEqual((j["column"], j["need"]["kind"]), ("pr", "pr")); self.assertIn("build", j["need"]["text"]); self.assertIn("1 new comment ", j["need"]["text"])
        (self.r / "runs/UT-1/pr.json").write_text(json.dumps({**w, "failing": [], "comments": 0})); self.assertIsNone(self.job()["need"])
    def test_publishing_only_goes_where_the_owner_agreed(self):
        self.ticket(state={"finished": True}); yes = {"key": "UT-1", "repo": "o/r", "visibility": "private"}
        with mock.patch.object(panel, "publishing", return_value={"repo": "o/r", "unpublished": True}), mock.patch.object(panel, "visibility", return_value="private") as v, mock.patch.object(panel, "team", return_value=None) as t:
            for bad in ({"key": "UT-1"}, {**yes, "repo": "x/y"}, {**yes, "visibility": "public"}): self.assertEqual(self.post("publish", bad)[0], 400)
            v.return_value = "public"; self.assertEqual(self.post("publish", yes)[0], 400); t.assert_not_called()
            v.return_value = "private"; self.assertEqual(self.post("publish", yes)[0], 200); self.assertEqual(t.call_args_list[0][0], ("open-pr", "UT-1", "--yes"))
    def test_new_ticket_is_queued_not_started(self): self.ticket(); self.assertEqual(self.job()["column"], "queued")
    def test_new_ticket_gets_the_next_number(self):
        self.ticket("UT-7")
        with mock.patch.object(panel, "everything", return_value={"projects": [{"name": "p", "prefix": "UT"}]}): self.assertEqual(json.loads(self.post("ticket", {"project": "p", "title": "A", "description": "B"})[1])["key"], "UT-8"); self.assertEqual(self.post("ticket", {"project": "p", "title": "A", "description": ""})[0], 400)
    def test_stop_only_signals_this_tickets_run(self):
        (self.r / "team.py").write_text("import time; time.sleep(20)")
        for cmd, code in ((["sh", "-c", "sleep 20; : python3 team.py run UT-1"], 400), ([sys.executable, "team.py", "panel"], 400), ([sys.executable, "team.py", "run", "UT-12"], 400), ([sys.executable, "-u", str(self.r / "team.py"), "run", "UT-1", "--resume"], 200), ([sys.executable, "team.py", "revise", "UT-1", "--", "x"], 200)):
            p = subprocess.Popen(cmd, cwd=self.r, start_new_session=True); time.sleep(.3)
            try:
                with mock.patch.object(panel, "running", return_value={"key": "UT-1", "pid": p.pid, "since": 1}), mock.patch.object(panel.os, "killpg") as g: self.assertEqual(self.post("stop", {"key": "UT-1"})[0], code, cmd)
                self.assertEqual(g.called, code == 200)
            finally: os.killpg(p.pid, 9); p.wait()

if __name__ == "__main__": unittest.main()
