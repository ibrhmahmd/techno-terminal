"""NotificationType lists exactly the types the services resolve recipients for (#141)."""
import pathlib
import re
import typing

from app.modules.notifications.constants import NotificationType

_SERVICES = pathlib.Path(__file__).resolve().parents[1] / "services"
_CALL = re.compile(r'_resolve_notification_recipients\(\s*(?:notification_type=)?"([a-z_]+)"')
# The three business reports resolve their recipients through ReportDeliveryService.prepare(report_type, ...),
# called with a literal type by analytics' BusinessReportService (#116).
_REPORT_SERVICES = _SERVICES.parents[1] / "analytics" / "services"
_PREPARE = re.compile(r'_delivery\.prepare\(\s*"([a-z_]+)"')


def test_notification_type_matches_the_services():
    used = {name for path in _SERVICES.rglob("*.py") for name in _CALL.findall(path.read_text())}
    used |= {name for path in _REPORT_SERVICES.rglob("*.py") for name in _PREPARE.findall(path.read_text())}

    assert used == set(typing.get_args(NotificationType))
