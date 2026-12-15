"""Email HTML escapes interpolated text; code-built markup and plain-text channels stay as is."""

from app.modules.notifications.models.notification_template import NotificationTemplate
from app.modules.notifications.services.base_notification_service import (
    BaseNotificationService,
)
from app.modules.notifications.services.safe_html import SafeHtml

RAW = '<b>x</b> & "q"'
ESCAPED = "&lt;b&gt;x&lt;/b&gt; &amp; &quot;q&quot;"


def _render(body: str, variables: dict, *, html: bool) -> str:
    svc = BaseNotificationService.__new__(BaseNotificationService)
    template = NotificationTemplate(name="t", channel="EMAIL", body=body)
    return svc._render_template(template, variables, html=html)


def test_template_substitution_escapes_values_for_email_only():
    variables = {"name": RAW, "table": SafeHtml("<table></table>")}
    assert _render("{{name}} {{table}}", variables, html=True) == f"{ESCAPED} <table></table>"
    assert _render("{{name}}", variables, html=False) == RAW
