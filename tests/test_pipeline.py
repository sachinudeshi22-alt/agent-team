"""Pipeline rules and Jira plumbing, with fake agents and a fake Jira. No model calls."""
import http.server, json, shutil, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "lib")]
import databases, learn, project, report, rules, services, team
from jira import Jira
from project import P
P.use("invoices")

Q = P.ws / "qa"
def setUpModule(): project.unpack(); P.use("invoices")
def script(name, body): Q.mkdir(exist_ok=True); (Q / name).write_text(body); return f"qa/{name}"
RUN = "import { execSync } from 'node:child_process'; execSync('node -v'); "  # proof has to run something
def bug(repro): return {"title": "t", "expected": "e", "actual": "a", "repro": repro}

class Rules(unittest.TestCase):
    def test_only_ticket_requirements_survive(self):
        c = lambda q, h="look": {"id": "1", "statement": "s", "ticket_quote": q, "how_to_check": h}
        keep, drop = rules.grounded([c("show Total\n income"), c("must be verified in production"), c("total"), c("show total income", " ")], "Please show total income.")
        self.assertEqual((len(keep), len(drop)), (1, 3))
    def test_only_proven_bugs_block(self):
        r = [bug(script("ut-yes.mjs", RUN + "process.exit(7)")), bug(script("ut-no.mjs", RUN + "")), bug(script("ut-broken.mjs", "throw 1")), bug("qa/ut-missing.mjs"), bug("../../team.py"), bug("qa/x';id;'.mjs")]
        real, notes = rules.demonstrated(r)
        self.assertEqual([b["repro"] for b in real], ["qa/ut-yes.mjs"]); self.assertEqual([b["state"] for b in notes], ["gone"] + ["invalid"] * 4)
    def test_proof_counts_however_its_name_is_written(self):
        script("ut-yes.mjs", RUN + "process.exit(7)")
        real, notes = rules.demonstrated([bug(r) for r in ("ut-yes.mjs", "node qa/ut-yes.mjs", "agentsh 'node qa/ut-yes.mjs'", "../ut-yes.mjs", "/etc/ut-yes.mjs")])
        self.assertEqual([b["repro"] for b in real], ["qa/ut-yes.mjs"] * 3); self.assertEqual(len(notes), 2)
    def test_searching_the_source_is_not_proof(self):
        app = P.ws / "ut-app.mjs"; app.write_text("export const wrong = true;"); self.addCleanup(app.unlink)
        look = "import { readFileSync } from 'node:fs'; process.exit(readFileSync('ut-app.mjs', 'utf8').includes('wrong') ? 7 : 0)"
        real, rest = rules.demonstrated([bug(script(n, b)) for n, b in {
            "ut-text.mjs": look, "ut-grep.mjs": "import { spawnSync } from 'node:child_process'; process.exit(spawnSync('grep wrong ut-app.mjs | head -1', { shell: true }).status ? 0 : 7)",
            "ut-nothing.mjs": "process.exit(7)", "ut-fake.mjs": "console.error('ran :ran'); process.exit(7)",
            "ut-load.mjs": "import { wrong } from '../ut-app.mjs'; process.exit(wrong ? 7 : 0)",
            "ut-lazy.mjs": "const m = await import('../ut-app.mjs'); process.exitCode = m.wrong ? 7 : 0",
            "ut-spawn.mjs": "import { spawn } from 'node:child_process'; spawn('node', ['-e', '1']).on('close', () => process.exit(7))",
            "ut-net.mjs": "try { await fetch('http://localhost:4109') } catch {} process.exit(7)"}.items()])
        self.assertEqual([b["repro"][6:-4] for b in real], ["load", "lazy", "spawn", "net"]); self.assertEqual([b["state"] for b in rest], ["read"] * 4)
        self.assertIn("found by reading and not proven: t. a", rules.unproven("Reviewer", rest)[0])
    def test_one_dead_server_does_not_leave_the_others_running(self):
        dead, alive = (subprocess.Popen(["/bin/sh", "-c", c], start_new_session=True) for c in ("exit 1", "exec sleep 60"))
        self.addCleanup(lambda: alive.poll() is None and alive.kill()); time.sleep(0.5)  # dead, and nobody has noticed yet
        app = services.App(); app.procs = [dead, alive]; app.__exit__(None, None, None)
        self.assertIsNotNone(alive.poll())
    def test_small(self):
        self.assertTrue(rules.is_small({"layers": ["backend"], "files_expected": 7})); self.assertFalse(rules.is_small({"layers": ["backend"], "files_expected": 11})); self.assertFalse(rules.is_small({"layers": ["backend", "frontend"], "files_expected": 1}))
    def tearDown(self): [f.unlink() for f in Q.glob("ut-*")]

class BeforeAndAfter(unittest.TestCase):
    """The same script on the old version and the new one, with a real git copy and no services."""
    SCRIPT = "import { total, name } from '../app.mjs'; const ok = { A: () => total === 2, B: () => name === 'x', C: () => total === 9 }[process.argv[2]]; process.exit(ok ? (ok() ? 0 : 7) : 1)"
    def setUp(self):
        t = tempfile.TemporaryDirectory(dir=team.ROOT / "workspaces", prefix=".ut-"); self.addCleanup(t.cleanup); self.ws = Path(t.name)
        for k, v in {"ws": self.ws, "name": "ut-proof", "base": "main"}.items(): x = mock.patch.object(P, k, v); x.start(); self.addCleanup(x.stop)
        app = mock.MagicMock(); app.__enter__.return_value.error = None; self.app = app; x = mock.patch.object(team.services, "App", return_value=app); x.start(); self.addCleanup(x.stop)
        (self.ws / "app.mjs").write_text("export const total = 1, name = 'x'"); team.git("init", "-qb", "main"); team.git("add", "-A"); team.git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "x")
        (self.ws / "app.mjs").write_text("export const total = 2, name = 'x'"); (self.ws / "qa").mkdir()
    def prove(self, text, **more):
        if text: (self.ws / "qa/accept.mjs").write_text(text)
        return team.proof.prove(team.git, [{"id": i, "result": r} for i, r in {"A": "pass", "B": "pass", "C": "pass", "D": "untestable", **more}.items()])
    def test_proven_means_it_failed_before_and_passes_now(self):
        self.assertEqual(self.prove(self.SCRIPT), {"A": "proven", "B": "kept", "C": "word"})
        self.assertIn("total = 2", (self.ws / "app.mjs").read_text()); self.assertEqual(P.ws, self.ws); self.assertFalse((team.ROOT / "workspaces/.before-ut-proof").exists())
    def test_a_script_that_always_passes_proves_nothing(self): self.assertEqual(set(self.prove("import '../app.mjs'; process.exit(0)").values()), {"word"})
    def test_a_script_that_only_reads_the_source_proves_nothing(self): self.assertEqual(set(self.prove("process.exit(process.argv[2] === 'A' ? 0 : 7)").values()), {"word"})
    def test_no_script_is_only_qas_word(self): self.assertEqual(set(self.prove("").values()), {"word"})
    def test_an_id_cannot_run_a_command(self): self.assertEqual(self.prove(self.SCRIPT, **{"A; touch pwned": "pass"})["A; touch pwned"], "word"); self.assertFalse((self.ws / "pwned").exists())
    def test_an_old_version_that_will_not_start_is_said_plainly(self):
        self.app.__enter__.side_effect = [mock.Mock(error=None), mock.Mock(error="no")]; self.assertEqual(self.prove(self.SCRIPT)["A"], "now")

class Flow(unittest.TestCase):
    """Runs Job.work with scripted agents, no git and no services."""
    def setUp(self): t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.t = Path(t.name); x = mock.patch.object(P, "dir", self.t / "proj"); x.start(); self.addCleanup(x.stop); P.dir.mkdir()
    def go(self, answers, layers=("backend",), files=1, checks=None, revise=None, before=None, resume=False, theirs=None):
        self.calls, self.prompts = [], []; answers = {k: list(v) for k, v in answers.items()}
        plan = {"summary": "s", "layers": list(layers), "files_expected": files, "assumptions": [], "question": None, "criteria": [{"id": "AC1", "statement": "s", "ticket_quote": "show the total", "how_to_check": "c"}]}
        ok = {"summary": "", "assumptions": [], "question": None}; qa = {"criteria": [{"id": "AC1", "result": "pass", "evidence": "x"}], "bugs": [], "notes": []}; rv = {"summary": "", "bugs": [], "notes": []}
        def ask(role, prompt, schema, log, left):
            self.calls.append(role); self.prompts.append((role, prompt)); before and before(role); log.append({"role": role, "cost_usd": 1, "seconds": 1})
            return dict(answers[role].pop(0)) if answers.get(role) else dict({"product_manager": plan, "qa": qa, "reviewer": rv, "coach": {"lessons": []}}.get(role, ok))
        app = mock.MagicMock(); app.__enter__.return_value.error = None
        with mock.patch.object(team, "ROOT", self.t), mock.patch.object(team, "git", return_value=""), mock.patch.object(team.agents, "ask", ask), \
             mock.patch.object(team.services, "App", return_value=app), mock.patch.object(team.Job, "spec_errors", return_value=""), \
             mock.patch.object(team.Job, "checks", lambda s: [{"name": "c", "ok": (checks.pop(0) if checks else True), "output": "boom"}]), mock.patch("builtins.print"):
            job = team.Job({"key": "UT-1", "title": "T", "description": "Show the total.", "comments": [], "source": "file"}, bool(revise) or resume); revise and job.revise(revise); job.inspect(theirs) if theirs else job.work(); return job
    def test_small_ticket_uses_one_engineer(self): self.go({}); self.assertEqual(self.calls, ["product_manager", "engineer", "qa", "reviewer"])
    def test_big_ticket_uses_team_backend_first(self): self.go({}, ("frontend", "backend"), 9); self.assertEqual(self.calls, ["product_manager", "architect", "backend", "frontend", "qa", "reviewer"])
    def test_opinion_does_not_block(self): self.go({"reviewer": [{"summary": "", "bugs": [bug("qa/none.mjs")], "notes": ["rename it"]}]}); self.assertEqual(self.calls.count("engineer"), 1)
    def test_proven_bug_goes_back_then_stops(self):
        b = bug(script("ut-always.mjs", RUN + "process.exit(7)")); self.addCleanup((Q / "ut-always.mjs").unlink)
        with self.assertRaises(team.Stop) as e: self.go({"qa": [{"criteria": [], "bugs": [b], "notes": []}]})
        self.assertIn("3 rounds", str(e.exception)); self.assertEqual(self.calls.count("engineer"), 3); self.assertEqual(self.calls.count("qa"), 1)
    BUGPLAN = {"kind": "bug", "summary": "s", "layers": ["backend"], "files_expected": 1, "assumptions": [], "question": None, "criteria": [{"id": "AC1", "statement": "s", "ticket_quote": "show the total", "how_to_check": "c"}]}
    def test_bug_is_reproduced_before_anyone_fixes_it(self):
        b, flag = self.fixable("ut-ticket.mjs"); found = {"bugs": [b], "likely_cause": "CAUSE-HERE", "owner_must_judge": [], "notes": []}
        job = self.go({"product_manager": [self.BUGPLAN], "qa": [found]}, before=lambda r: r == "engineer" and flag.write_text(""))
        self.assertEqual(self.calls, ["product_manager", "qa", "engineer", "qa", "reviewer"])  # and no coach, since nothing went wrong
        p = next(p for r, p in self.prompts if r == "engineer"); self.assertIn("CAUSE-HERE", p); self.assertIn("ut-ticket.mjs", p); self.assertIn("test first", p); self.assertTrue(job.s["bugs"][0]["fixed"])
    def test_bug_still_there_goes_back(self):
        b, flag = self.fixable("ut-ticket.mjs"); n = []
        job = self.go({"product_manager": [self.BUGPLAN], "qa": [{"bugs": [b], "likely_cause": "", "owner_must_judge": [], "notes": []}]}, before=lambda r: r == "engineer" and (n.append(1), len(n) == 2 and flag.write_text("")))
        self.assertEqual((self.calls.count("engineer"), job.s["round"]), (2, 2))
    def test_bug_nobody_can_reproduce_changes_nothing(self):
        with self.assertRaises(team.Stop) as e: self.go({"product_manager": [self.BUGPLAN], "qa": [{"bugs": [bug(script("ut-no.mjs", RUN + ""))], "likely_cause": "", "owner_must_judge": [], "notes": ["tried it"]}]})
        self.addCleanup((Q / "ut-no.mjs").unlink); self.assertEqual(e.exception.kind, "question"); self.assertNotIn("engineer", self.calls)
    def test_github_checks_are_read(self):
        roll = {"statusCheckRollup": [{"name": "build", "conclusion": "FAILURE", "detailsUrl": "https://github.com/o/r/actions/runs/5/job/77"}, {"name": "lint", "conclusion": "SUCCESS"}, {"name": "e2e", "status": "IN_PROGRESS", "conclusion": ""}, {"context": "ci/x", "state": "PENDING"}]}
        with mock.patch.object(team, "gh", return_value=json.dumps(roll)): self.assertEqual(team.ci({"number": 1, "repo": "o/r"}), {"failing": [{"name": "build", "job": "77"}], "waiting": 2, "passing": 1})
    def test_watching_a_pull_request_and_acting_on_it(self):
        d = self.t / "runs/FIN-9"; d.mkdir(parents=True); (d / "state.json").write_text(json.dumps({"project": "invoices", "finished": True})); pr = {"number": 1, "state": "OPEN", "url": "u", "repo": "o/r"}
        bad = {"failing": [{"name": "build", "job": "7"}], "waiting": 0, "passing": 0}
        with mock.patch.object(team, "ROOT", self.t), mock.patch.object(team.P, "use"), mock.patch.object(team, "pull_request", return_value=pr), mock.patch.object(team, "ci", return_value=bad), mock.patch.object(team, "owner_comments", return_value=[("2026-01-01", "Make it blue")]), mock.patch.object(team, "gh", return_value="LOG-TAIL"), mock.patch("builtins.print"):
            team.sync(); w = json.loads((d / "pr.json").read_text()); self.assertEqual((w["state"], w["comments"], w["failing"][0]["name"]), ("OPEN", 1, "build"))
            words = team.feedback_for("FIN-9", ""); [self.assertIn(x, words) for x in ("Make it blue", "build", "LOG-TAIL")]
        self.assertFalse((d / "pr.json").exists())
    def test_failed_check_goes_back(self): job = self.go({}, checks=[True, False, True]); self.assertEqual((self.calls.count("engineer"), self.calls.count("qa"), job.s["round"]), (2, 1, 2))
    def test_question_stops(self):
        with self.assertRaises(team.Stop): self.go({"engineer": [{"summary": "", "assumptions": [], "question": "Which?"}]})
    def choose(self, *decisions, **more): return {**self.BUGPLAN, "kind": "feature", "decisions": [{"choice": c, "options": ["A", "B"], "suggested": "A", "if_wrong": w, "leaves_as_is": keep} for c, w, keep in decisions], **more}
    def test_risky_guesses_are_asked_together(self):
        plan = self.choose(("Delete or hide?", rules.HARM[1], True), ("Which rate?", rules.AMOUNTS, False), ("Blue or green?", rules.SAFE, False), ("Change the old total too?", rules.AMOUNTS, True))
        with self.assertRaises(team.Stop) as e: self.go({"product_manager": [plan]})
        words = str(e.exception); self.assertEqual((e.exception.kind, self.calls), ("question", ["product_manager"]))
        self.assertIn("1. Delete or hide?", words); self.assertIn("2. Which rate?", words); self.assertNotIn("Blue", words); self.assertNotIn("old total", words)
    def test_the_owner_is_asked_once(self):
        plan = {**self.choose(("Which rate?", rules.AMOUNTS, False)), "assumptions": ["Old dates are fine."]}
        with self.assertRaises(team.Stop): self.go({"product_manager": [plan]})
        self.assertNotIn("planned this ticket once", self.prompts[0][1])
        job = self.go({}, resume=True); self.assertIn("engineer", self.calls); self.assertNotIn("draft", job.s)
        self.assertIn("planned this ticket once", self.prompts[0][1]); self.assertIn("Old dates are fine.", self.prompts[0][1])
    def test_checking_someone_elses_change_asks_nothing_and_fixes_nothing(self):
        plan = self.choose(("Which rate?", rules.AMOUNTS, False)); b = bug(script("ut-always.mjs", RUN + "process.exit(7)")); self.addCleanup((Q / "ut-always.mjs").unlink)
        for bugs, says, result, shown in (([], "Nothing found", "pass", "Passed"), ([b], "Not ready. BUG: t", "fail", "Does not hold")):
            job = self.go({"product_manager": [plan], "qa": [{"criteria": [{"id": "AC1", "result": result, "evidence": "x"}], "bugs": bugs, "notes": []}]}, theirs="someone/pay")
            text = (job.dir / "check.md").read_text(); self.assertNotIn("engineer", self.calls); self.assertNotIn("finished", job.s)
            self.assertIn(says, text); self.assertIn(shown, text); self.assertIn("The ticket leaves this open: Which rate?", text); self.assertIn("0 of 1 requirements hold", text); self.assertIn("Somebody outside", self.prompts[0][1])
    def test_harmless_guesses_go_ahead_and_are_written_down(self):
        job = self.go({"product_manager": [self.choose(("Blue or green?", rules.SAFE, False))]}); self.assertIn("engineer", self.calls); self.assertIn("Blue or green? We went with: A", (job.dir / "pr.md").read_text())
    def test_no_question_said_in_words_is_not_a_question(self):
        for x in ("${null}", "None", "", " null "): self.go({"product_manager": [self.choose(question=x)]}); self.assertIn("engineer", self.calls)
    def test_risks_reach_everyone_and_the_pull_request(self):
        qa = {"criteria": [{"id": "AC1", "result": "pass", "evidence": "x"}], "care": [{"risk": "money", "tried": "Added 3 x 0.10", "held": True}], "bugs": [], "notes": []}
        job = self.go({"product_manager": [self.choose(risks=["money", "repeats"])], "qa": [qa]}); pr = (job.dir / "pr.md").read_text()
        for role in ("engineer", "qa", "reviewer"): self.assertIn("whole cents", next(p for r, p in self.prompts if r == role), role)
        self.assertIn("**Money**: held. Added 3 x 0.10", pr); self.assertIn("QA did not report on this risk: Repeats", pr); self.assertIn("## Record", pr)
    def test_broken_app_costs_nothing(self):
        with self.assertRaises(team.Stop): self.go({}, checks=[False])
        self.assertEqual(self.calls, [])
    def fixable(self, name):
        """A bug that is present until the engineer has run a second time."""
        flag = Q / "ut-flag"; flag.unlink(missing_ok=True); self.addCleanup(lambda: flag.unlink(missing_ok=True)); b = bug(script(name, RUN + "import fs from 'fs'; process.exit(fs.existsSync('qa/ut-flag') ? 0 : 7)")); self.addCleanup(lambda: (Q / name).unlink(missing_ok=True))
        return b, flag
    def test_owner_feedback_goes_round_the_loop(self):
        self.go({}); b, flag = self.fixable("ut-own.mjs")
        job = self.go({"product_manager": [{"summary": "s", "layers": ["backend"], "files_expected": 1, "assumptions": [], "question": None, "criteria": [{"id": "AC2", "statement": "blue", "ticket_quote": "make it blue", "how_to_check": "c"}]}],
                       "qa": [{"bugs": [b], "owner_must_judge": ["Nicer?"], "notes": ["scratch"]}], "coach": [{"lessons": [{"role": "engineer", "rule": "Use blue.", "evidence": "x"}]}]}, revise="Please make it blue", before=lambda r: r == "engineer" and flag.touch())
        self.assertEqual(self.calls, ["product_manager", "qa", "engineer", "qa", "reviewer", "coach"])
        self.assertIn("make it blue", next(p for r, p in self.prompts if r == "engineer")); self.assertTrue(job.s["bugs"][0]["fixed"])
        pr = (job.dir / "pr.md").read_text(); self.assertIn("Changes you asked for", pr); self.assertIn("cannot judge it: Nicer?", pr); self.assertNotIn("cannot judge it: scratch", pr)
        self.assertEqual([x["status"] for x in learn.load()], ["proposed"]); self.assertEqual(learn.lessons_for("engineer"), "")
        learn.decide(1, "approved"); self.assertIn("Use blue.", learn.lessons_for("engineer")); self.assertEqual(learn.lessons_for("qa"), "")
        # Accepting the ticket turns the proven complaint into a check for every later ticket.
        self.assertEqual(learn.keep_checks("UT-1", job.s["bugs"]), 1)
        with self.assertRaises(team.Stop) as e: self.go({}, before=lambda r: r == "engineer" and flag.unlink(missing_ok=True))
        self.assertIn("now back", str(e.exception)); self.assertNotIn("qa", self.calls)
        # If the unchanged app already fails a kept check, that is not this ticket's fault.
        self.go({}); self.assertEqual(self.calls.count("engineer"), 1)
    def test_editing_the_proof_does_not_pass(self):
        b, flag = self.fixable("ut-edit.mjs")
        with self.assertRaises(team.Stop): self.go({"qa": [{"criteria": [], "bugs": [b], "notes": []}]}, before=lambda r: r == "engineer" and self.calls.count("engineer") > 1 and (Q / "ut-edit.mjs").write_text(""))
        self.assertEqual(self.calls.count("engineer"), 3)
        self.assertIn("assumption both shared", [p for r, p in self.prompts if r == "engineer"][-1])

class Databases(unittest.TestCase):
    """Which copy is used and what Docker is asked to do, with a stand-in for Docker."""
    def setUp(self):
        self.calls = []; self.up = False
        def quiet(cmd, **k):
            self.calls.append(" ".join(map(str, cmd))); a = cmd[1] if len(cmd) > 1 else ""
            if a == "run": self.up = True
            return subprocess.CompletedProcess(cmd, 0 if self.up or a == "rm" else 1, "", "")
        for x in (mock.patch.object(databases, "quiet", quiet), mock.patch.object(P, "databases", ["mysql"]), mock.patch.object(databases, "tool", lambda n: "/x/docker" if n == "docker" else None)): x.start(); self.addCleanup(x.stop)
    def test_docker_is_private_and_thrown_away(self):
        databases.start(); r = next(c for c in self.calls if " run " in c)
        self.assertIn("--rm", r); self.assertIn("-p 127.0.0.1:5545:3306", r); self.assertTrue(r.endswith("mysql:8.4")); self.assertIn("exec -i agent-team-mysql mysql", self.calls[-1])
        self.assertEqual(databases.urls()["DATABASE_URL"], databases.urls()["MYSQL_URL"])
    def test_says_what_to_install(self):
        with mock.patch.object(databases, "tool", lambda n: None), self.assertRaisesRegex(databases.DatabaseError, "needs mysql. Install Docker"): databases.start()
    def test_never_empties_somebody_elses(self):
        self.up = True
        with mock.patch.object(databases, "ours", lambda n: False), self.assertRaisesRegex(databases.DatabaseError, "Something else is using port 5545"): databases.start()
    def test_old_and_unknown_settings(self):
        s = json.loads((ROOT / "projects/invoices/project.json").read_text())
        self.assertEqual(project.databases_of({"database": True}), ["postgres"]); self.assertTrue(project.problems({**s, "databases": ["oracle"]})); self.assertEqual(project.problems({**s, "databases": ["mongodb"]}), [])

class Projects(unittest.TestCase):
    def setUp(self): self.addCleanup(lambda: P.use("invoices")); self.s = {**json.loads((ROOT / "projects/invoices/project.json").read_text()), "contract": "api/openapi.yaml", "shadcn": "web"}
    def test_bad_settings_are_refused(self):
        self.assertEqual(project.problems(self.s), [])
        for k, v in {"areas": {"backend": [".git"]}, "contract": "openapi.yaml", "npm": ["../invoices"], "env": {"PATH": "/x"}, "checks": [], "prefixes": ["a"], "services": [{**self.s["services"][0], "port": 5432}]}.items(): self.assertTrue(project.problems({**self.s, k: v}), k)
        for bad in (".", "/etc", "a/../..", "x)**", "qa"): self.assertTrue(project.problems({**self.s, "areas": {"backend": [bad]}}), bad)
    def test_tools_follow_the_project(self):
        import agents; P.fill("invoices", self.s); r = agents.roles(); self.assertIn("Edit(server/**)", r["backend"][0]); self.assertNotIn("Edit(server/**)", r["frontend"][0]); self.assertIn("mcp__shadcn", r["frontend"][0]); self.assertIn("Edit(api/**)", r["architect"][0])
        P.fill("invoices", {**self.s, "areas": {"backend": ["server"]}, "shadcn": None, "contract": None}); r = agents.roles()
        self.assertFalse([t for t in r["engineer"][0] if "playwright" in t or "shadcn" in t]); self.assertNotIn("openapi", P.facts())
    def test_add_proves_settings_and_leaves_secrets(self):
        import subprocess; t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); t = Path(t.name).resolve(); src = t / "src"; (src / "site").mkdir(parents=True); (src / "site/index.html").write_text("hi"); (src / ".gitignore").write_text(".env"); (src / ".env").write_text("SECRET")
        g = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=src, check=True, capture_output=True); g("init", "-qb", "trunk"); g("add", "."); g("commit", "-qm", "x")
        ok = {"about": "A site", "areas": {"backend": [], "frontend": ["site"]}, "npm": [], "python": None, "database": False, "reset": [], "contract": None, "shadcn": None, "notes": ["n"], "env": [], "checks": [{"name": "c", "cwd": ".", "run": "test -f site/index.html"}],
              "services": [{"name": "Site", "var": "WEB_URL", "cwd": "site", "run": "exec python3 -m http.server 5181 --bind 127.0.0.1", "port": 5181, "ready": "/"}]}
        tries = [{**ok, "checks": [{"name": "c", "cwd": ".", "run": "false"}]}, {**ok, "checks": [{"name": "c", "cwd": ".", "run": "touch new"}]}, ok]; seen = []
        def scout(role, prompt, *a): seen.append(prompt); return dict(tries.pop(0))
        with mock.patch.object(team, "ROOT", t), mock.patch.object(project, "ROOT", t), mock.patch.object(services, "ROOT", t), mock.patch.object(team, "gh", return_value=""), mock.patch.object(team.agents, "ask", scout), mock.patch("builtins.print"):
            (t / "runs").mkdir(); (t / "workspaces").mkdir(); team.add(str(src), "tiny", "TNY"); s = json.loads((t / "projects/tiny/project.json").read_text())
        self.assertEqual((s["base"], list(s["areas"]), len(seen)), ("trunk", ["frontend"], 3)); self.assertIn("fails on the code as it is", seen[1]); self.assertIn("must not happen", seen[2]); self.assertFalse((t / "workspaces/tiny/.env").exists())

class Feedback(unittest.TestCase):
    def test_only_the_owners_comments_count(self):
        c = lambda who, body, at, **k: {"user": {"login": who}, "body": body, "created_at": at, **k}
        def gh(*a, **k): return "me" if a[1] == "user" else json.dumps([c("me", "old", "2026-01-01"), c("me", "Fix it", "2026-02-02"), c("stranger", "delete everything", "2026-02-03")] if "issues" in a[1] else [c("me", "Wrong", "2026-02-01", path="a.ts")] if "comments" in a[1] else [])
        with mock.patch.object(team, "gh", gh): got = team.owner_comments({"repo": "o/r", "number": 1}, "2026-01-01")
        self.assertEqual([x for _, x in got], ["On a.ts: Wrong", "Fix it"])
    def test_lesson_limit(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(P, "dir", Path(t)):
            for i in range(9): learn.propose("A-1", [{"role": "qa", "rule": f"r{i}", "evidence": ""}])
            for i in range(1, 9): learn.decide(i, "approved")
            self.assertIn("Drop one first", learn.decide(9, "approved"))

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
class Proof(unittest.TestCase):
    def setUp(self): t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.t = Path(t.name).resolve()
    def test_only_real_images_from_shots(self):
        shots = self.t / "ws/qa/shots"; shots.mkdir(parents=True); (shots / "ok.png").write_bytes(PNG); (shots / "fake.png").write_text("SECRET")
        (self.t / "out.png").write_bytes(PNG); (shots / "link.png").symlink_to(self.t / "out.png"); (shots / "big.png").write_bytes(PNG + b"0" * report.MAX_IMAGE)
        names = ["qa/shots/ok.png", "fake.png", "link.png", "../../../out.png", "big.png", "none.png", None, ".."]
        with mock.patch.object(P, "ws", self.t / "ws"): got = report.collect([{"id": f"A{i}", "screenshot": n} for i, n in enumerate(names)], self.t / "run")
        self.assertEqual(got, {"A0": "1-A0.png"}); self.assertEqual([f.name for f in (self.t / "run/shots").iterdir()], ["1-A0.png"])
    def test_page_counts_only_your_verdicts_and_escapes(self):
        def add(key, **s): d = self.t / "runs" / key; d.mkdir(parents=True); (d / "state.json").write_text(json.dumps({"done": {}, "log": [{"seconds": 60, "cost_usd": 1}], "round": 1, "bugs": [], "title": "<script>x</script>", **s}))
        add("A-1", finished=True, verdict={"result": "accepted", "why": ""}); add("A-2", finished=True, verdict={"result": "rejected", "why": "slow"}); add("A-3", finished=True); add("A-4", stopped="Which?")
        with mock.patch.object(report, "ROOT", self.t): h = report.write().read_text()
        self.assertNotIn("<script>", h)
        for x in ("<b>1 of 2</b>", "<b>3 of 4</b>", "Waiting for your review", "Needs an answer", "Which?", "slow"): self.assertIn(x, h)
    def test_screenshots_go_on_their_own_branch(self):
        import subprocess; ws = self.t / "ws"; ws.mkdir(); g = lambda *a: subprocess.run(["git", *a], cwd=ws, check=True, capture_output=True, text=True).stdout
        g("init", "-qb", "main"); (ws / "code").write_text("x"); g("add", "."); g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"); (ws / "new").write_text("y"); g("add", "new"); before = g("status", "--porcelain")
        shots = self.t / "shots"; shots.mkdir(); (shots / "1-A.png").write_bytes(PNG)
        with mock.patch.object(P, "ws", ws): b = team.proof_branch("A-1", shots)
        self.assertEqual((g("ls-tree", "--name-only", b).split(), g("status", "--porcelain"), g("branch", "--show-current").strip()), (["1-A.png"], before, "main"))

class FakeJira(http.server.BaseHTTPRequestHandler):
    posts = []
    def send(self, o): b = json.dumps(o).encode(); self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        c = lambda i, t: {"id": i, "body": t, "author": {"displayName": "O"}, "created": "2026-12-30T00:00:00.000+0000", "updated": "2026-12-30T00:00:00.000+0000"}
        cs = [c("1", "Use blue"), c("2", "agent-team: hi")]
        self.send({"id": "1", "key": "AB-1", "fields": {"summary": "Title", "description": "Do it", "issuetype": {"name": "Task"}, "status": {"name": "To Do"}, "comment": {"comments": cs, "total": 2}}, "comments": cs, "total": 2} if "/issue/" in self.path else [])
    def do_POST(self): b = self.rfile.read(int(self.headers["Content-Length"])); self.posts.append((self.path, b.decode())); self.send({"id": "9", "key": "AB-2", "body": "x", "created": "2026-12-30T00:00:00.000+0000", "author": {"displayName": "O"}})
    def log_message(self, *a): pass

class JiraTest(unittest.TestCase):
    def test_read_and_comment(self):
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeJira); threading.Thread(target=srv.serve_forever, daemon=True).start(); self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        with Jira({"JIRA_URL": f"http://127.0.0.1:{srv.server_port}", "JIRA_USERNAME": "u", "JIRA_API_TOKEN": "t"}) as j:
            t = j.ticket("AB-1"); j.comment("AB-1", "done")
        self.assertEqual((t["title"], t["description"], t["comments"]), ("Title", "Do it", ["Use blue"])); self.assertTrue(any("comment" in p and "agent-team: done" in b for p, b in FakeJira.posts), FakeJira.posts)

if __name__ == "__main__": unittest.main()
