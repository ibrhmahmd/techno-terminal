"""List UI API calls (src/api of the UI repo, at a git ref) with no backend route (#159).

Usage: python scripts/check_ui_contract.py --ui-repo PATH [--ref origin/staging] [--unused]
Compares against tests/snapshots/openapi.json. The UI repo is only read through git.
Calls whose path is not a string/template literal are listed separately (not checked).
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

SNAPSHOT = Path(__file__).resolve().parent.parent / "tests" / "snapshots" / "openapi.json"
API_PREFIX = "/api/v1"
# certificates go to a separate service (certsClient), not this backend
EXCLUDE = ("src/api/certificates/",)
CALL = re.compile(r"\bclient\.(get|post|put|patch|delete)\b\s*(?:<[^(]*?>)?\s*\(\s*(?P<arg>[^\n]*)")
LITERAL = re.compile(r"""^(?P<q>[`'"])(?P<p>.*?)(?P=q)""")
CONST = re.compile(r"""\bconst\s+(\w+)\s*=\s*(?:[^`'"\n]*\?\s*)?([`'"])(.*?)\2""")
HTTP = {"get", "post", "put", "patch", "delete"}


def normalise(path: str) -> str:
    """`/a/${x}/b?y=1` -> `/a/{param}/b` (also `{id}` -> `{param}`, no trailing slash)."""
    path = path.split("?")[0]
    path = re.sub(r"\$\{[^}]*\}", "{param}", path)
    path = re.sub(r"\{[^}/]*\}", "{param}", path)
    return path.rstrip("/") or "/"


def backend_routes() -> set[tuple[str, str]]:
    paths = json.loads(SNAPSHOT.read_text())["paths"]
    return {
        (m.upper(), normalise(p.removeprefix(API_PREFIX)))
        for p, ops in paths.items()
        for m in ops
        if m in HTTP
    }


def git(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, text=True).stdout


def ui_calls(repo: str, ref: str):
    """Yield (METHOD, normalised path or None, file, line)."""
    for f in git(repo, "ls-tree", "-r", "--name-only", ref, "--", "src/api").split():
        if not f.endswith((".ts", ".tsx")) or f.startswith(EXCLUDE):
            continue
        text = git(repo, "show", f"{ref}:{f}")
        # shortcut: only same-file `const X = "..."` is resolved, not imported constants
        consts = {n: v for n, _, v in CONST.findall(text)}
        for m in CALL.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            arg = m.group("arg")
            lit = LITERAL.match(arg)
            path = lit.group("p") if lit else consts.get(re.match(r"\w+", arg).group() if re.match(r"\w+", arg) else "")
            for _ in range(2):  # `${BASE}` and `const url = `${BASE}/x``
                path = path and re.sub(r"\$\{(\w+)\}", lambda k: consts.get(k.group(1), k.group(0)), path)
            yield m.group(1).upper(), normalise(path) if path else None, f, line


def captured_by_param(method: str, path: str, routes: set[tuple[str, str]]) -> bool:
    """True when a backend `{param}` segment would swallow a literal UI segment."""
    segs = path.split("/")
    return any(
        m == method and len(b.split("/")) == len(segs)
        and all(x == y or y == "{param}" for x, y in zip(segs, b.split("/")))
        for m, b in routes
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ui-repo", required=True)
    ap.add_argument("--ref", default="origin/staging")
    ap.add_argument("--unused", action="store_true", help="also list backend routes the UI never calls")
    a = ap.parse_args()

    routes = backend_routes()
    calls = list(ui_calls(a.ui_repo, a.ref))
    missing = sorted({(m, p, f, ln) for m, p, f, ln in calls if p and (m, p) not in routes})
    dynamic = [(m, f, ln) for m, p, f, ln in calls if p is None]

    print(f"UI ref {a.ref}: {len(calls)} calls, {len(missing)} without a backend route\n")
    print(f"{'METHOD':7} {'UI PATH':55} {'FILE:LINE':50} NOTE")
    for m, p, f, ln in missing:
        note = "shadowed by a {param} route" if captured_by_param(m, p, routes) else ""
        print(f"{m:7} {p:55} {f + ':' + str(ln):50} {note}")
    if dynamic:
        print(f"\n{len(dynamic)} calls with a non-literal path (not checked):")
        for m, f, ln in dynamic:
            print(f"  {m} {f}:{ln}")
    if a.unused:
        called = {(m, p) for m, p, _, _ in calls if p}
        print("\nBackend routes the UI never calls:")
        for m, p in sorted(routes - called, key=lambda r: (r[1], r[0])):
            print(f"  {m:7} {p}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
