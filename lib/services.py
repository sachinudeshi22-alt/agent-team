"""The app itself, running on fresh test data, for checks and QA."""
import os, shutil, signal, subprocess, time, urllib.request
import databases
from project import P, ROOT
from sandbox import command, env, run

def reset():
    """Empty databases and seed data. Returns an error message, or None."""
    databases.empty()
    if (P.dir / "seed").is_dir(): shutil.copytree(P.dir / "seed", P.ws / ".tmp/seed", dirs_exist_ok=True)  # invented data, kept outside the app
    for c in P.reset:
        code, out = run(c["run"], c["cwd"])
        if code: return f"`{c['run']}` failed:\n{out[-3000:]}"
    return databases.seed()

class App:
    """Context manager: fresh data and every service running. .error is set if it would not start."""
    def __enter__(self):
        self.procs, self.error = [], reset()
        if self.error: return self
        logs = ROOT / "runs/app.log"; logs.parent.mkdir(exist_ok=True)
        with open(logs, "w") as log:
            for s in P.services:
                self.procs.append(subprocess.Popen(command(["/bin/bash", "-c", s["run"]]), cwd=P.ws / s["cwd"], env=env(), stdout=log, stderr=subprocess.STDOUT, start_new_session=True))
        for s, p in zip(P.services, self.procs):
            url = P.urls[s["var"]] + s["ready"]
            for _ in range(60):
                # A dead process means whatever answers on this port is not our app.
                if p.poll() is not None: self.error = f"The {s['name']} stopped while starting:\n" + logs.read_text()[-3000:]; return self
                try: urllib.request.urlopen(url, timeout=2); break
                except OSError: time.sleep(0.5)
            else: self.error = f"{url} did not start:\n" + logs.read_text()[-3000:]; return self
        return self
    def __exit__(self, *exc):
        for p in self.procs:
            p.poll()  # collect one that already died: macOS refuses to signal it, and the others must still be stopped
            try: os.killpg(p.pid, signal.SIGTERM); p.wait(10)
            except (ProcessLookupError, PermissionError): pass
            except subprocess.TimeoutExpired: os.killpg(p.pid, signal.SIGKILL)
