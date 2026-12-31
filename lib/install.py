"""Install packages for the current project. Only this step can reach the internet, it is still
sandboxed, and package install scripts are off."""
import re, sys
from project import P
from sandbox import run

NPM = "--ignore-scripts --no-audit --no-fund --loglevel=error"

def everything():
    """Install what the project already lists. Returns an error message, or None."""
    for d in P.npm:
        code, out = run(f"npm {'ci' if (P.ws / d / 'package-lock.json').exists() else 'install'} {NPM}", d, 900, True)
        if code: return f"npm install in {d} failed:\n{out[-3000:]}"
    if P.python:
        code, out = run(f"python3 -m venv .venv && .venv/bin/pip install -q --disable-pip-version-check --only-binary=:all: -r '{P.python}'", timeout=900, internet=True)
        if code: return f"Python packages failed to install:\n{out[-3000:]}"

def add(where, pk):
    if where == "python" and P.python and pk and all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*(\[[a-z,]+\])?(==[0-9A-Za-z.]+)?", p) for p in pk):
        return run(f".venv/bin/pip install -q --disable-pip-version-check --only-binary=:all: {' '.join(repr(p) for p in pk)}", timeout=600, internet=True)
    if where in P.npm and pk and all(re.fullmatch(r"(-D|(@[a-z0-9._-]+/)?[a-z0-9][a-z0-9._-]*(@[0-9a-z.^~-]+)?)", p) for p in pk):
        return run(f"npm install {NPM} {' '.join(repr(p) for p in pk)}", where, 600, True)
    return 2, f"usage: addpkg {'|'.join([*P.npm, *(['python'] if P.python else [])]) or '(this project has no packages)'} PACKAGE...\n"

if __name__ == "__main__":
    code, out = add(sys.argv[1] if len(sys.argv) > 1 else "", sys.argv[2:]); print(out, end=""); sys.exit(code)
