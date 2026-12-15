"""Every path a pg_cron job calls (db/cron/*.sql) is a real POST route (#37).

The report jobs once called /api/v1/internal/reports/* while the routes live under
/api/v1/notifications/internal/reports/*, so every scheduled report would have got a 404.
"""
import json
import pathlib
import re

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_CALL = re.compile(r"tt_call_internal\('([^']+)'\)")


def test_cron_jobs_call_existing_post_routes():
    paths = json.loads((_ROOT / "tests" / "snapshots" / "openapi.json").read_text())["paths"]
    called = {p for f in (_ROOT / "db" / "cron").glob("*.sql") for p in _CALL.findall(f.read_text())}

    assert called, "no tt_call_internal(...) calls found in db/cron"
    assert {p for p in called if "post" not in paths.get(p, {})} == set()
