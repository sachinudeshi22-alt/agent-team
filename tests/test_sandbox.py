import subprocess, sys, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / "lib"))
import databases, install, project, services
from project import P, ROOT
from sandbox import run
P.use("payments")
ZSHRC = Path.home() / (".zshrc" if sys.platform == "darwin" else ".bashrc")

def setUpModule():
    project.unpack(); P.use("payments")
    if not (P.ws / "node_modules").exists(): assert install.everything() is None

class Sandbox(unittest.TestCase):
    def no(self, cmd): self.assertNotEqual(run(cmd, timeout=20)[0], 0, cmd)
    def test_blocks(self):
        self.no(f"cat {ROOT}/.env.example"); self.no(f"cat {ZSHRC}"); self.no(f"touch {ROOT}/x"); self.no("touch .git/hooks/x")
        self.assertTrue(ZSHRC.exists()); self.no("sudo -n true")
        self.no("curl -sm 5 https://example.com"); self.no("curl -sm 5 http://1.1.1.1")
        self.no("psql postgres://127.0.0.1:5432/postgres -c 'select 1'"); self.no("psql -h /tmp postgres -c 'select 1'")
    def test_only_its_own_ports(self):
        """A server the sandbox was not told about, such as the control room, cannot be reached."""
        import http.server, threading
        for port, ok in ((4109, True), (4778, False)):
            h = http.server.ThreadingHTTPServer(("127.0.0.1", port), http.server.SimpleHTTPRequestHandler); h.RequestHandlerClass.log_message = lambda *a: None
            threading.Thread(target=h.serve_forever, daemon=True).start()
            self.assertEqual(run(f"curl -sfm 5 -o /dev/null http://127.0.0.1:{port}/")[0] == 0, ok, port); h.shutdown(); h.server_close()
    def test_installs_reach_the_internet_but_nothing_private(self):
        no = lambda c: self.assertNotEqual(run(c, timeout=20, internet=True)[0], 0, c)
        self.assertEqual(run("curl -sfm 10 -o /dev/null https://registry.npmjs.org/react", internet=True)[0], 0)
        no("psql postgres://127.0.0.1:5432/postgres -c 'select 1'"); no(f"cat {ZSHRC}"); no(f"touch {ROOT}/x"); no("curl -sm 5 http://example.com")
    def test_app_with_a_database(self):
        databases.start(); self.addCleanup(databases.stop)
        with services.App() as app:
            self.assertIsNone(app.error)
            code, out = run("psql $DATABASE_URL -tAc 'select sum(balance) from customers'"); self.assertEqual((code, out.strip()), (0, "151000"), out)
    def test_app_and_browser(self):
        self.addCleanup(lambda: P.use("payments")); P.use("invoices")
        with services.App() as app:
            self.assertIsNone(app.error)
            (P.ws / "qa").mkdir(exist_ok=True)
            (P.ws / "qa/selftest.mjs").write_text("""import { chromium } from 'playwright-core';
const b = await chromium.launch({ channel: 'chrome' }); const p = await b.newPage(); await p.goto(process.env.WEB_URL);
await p.getByText('Northside Dental').waitFor({ timeout: 8000 }); console.log(await p.title()); await b.close();""")
            code, out = run("node qa/selftest.mjs", timeout=60); (P.ws / "qa/selftest.mjs").unlink(); self.assertEqual(code, 0, out)
    def test_two_databases_at_once(self):
        """Postgres and Redis together, reached from inside the sandbox, and empty again after a reset."""
        with mock.patch.object(P, "databases", ["postgres", "redis"]):
            if not databases.native("redis") and not databases.tool("docker"): self.skipTest("needs Redis or Docker")
            databases.start(); self.addCleanup(databases.stop); go = lambda c: run(f"exec 3<>/dev/tcp/127.0.0.1/5547 && printf '{c}\\r\\n' >&3 && head -n1 <&3")[1].strip()
            self.assertEqual(go("SET a 1"), "+OK"); self.assertEqual(go("EXISTS a"), ":1"); self.assertIsNone(services.reset()); self.assertEqual(go("EXISTS a"), ":0")
            databases.stop()
if __name__ == "__main__": unittest.main()
