"""TaskNotificationService processors reach the dispatcher (#153).

They read the acting user's name; ``User`` has no ``email`` field, so they used
to raise ``AttributeError`` in the background and never send. The processors
open their own session, so the rows are committed through ``db_session``.
"""
import asyncio
import uuid
from types import SimpleNamespace

import pytest

from app.modules.auth.models.auth_models import User
from app.modules.notifications.services.task_notifications import TaskNotificationService
from app.modules.tasks.models.task import Task, TaskComment
from app.modules.tasks.tests.characterization.test_tasks_api import _make_employee


@pytest.fixture
def rows(db_session):
    emp = _make_employee(db_session)
    user = User(username=f"actor_{uuid.uuid4().hex[:8]}@test.com", role="admin", is_active=True)
    db_session.add(user)
    db_session.commit()
    task = Task(title=f"T {uuid.uuid4().hex[:8]}", assigned_to=emp.id, assigned_by=user.id)
    db_session.add(task)
    db_session.commit()
    comment = TaskComment(task_id=task.id, author_id=user.id, content="hello")
    db_session.add(comment)
    db_session.commit()
    return emp, user, task, comment


@pytest.fixture
def svc(monkeypatch):
    service = TaskNotificationService(repo=None)
    sent = []

    async def fake_dispatch(**kwargs):
        sent.append(kwargs)
        return True

    monkeypatch.setattr(service, "_get_template_by_name", lambda name: SimpleNamespace(name=name, is_active=True))
    monkeypatch.setattr(service, "_resolve_notification_recipients", lambda *a, **kw: [])
    monkeypatch.setattr(service, "_dispatch", fake_dispatch)
    service.sent = sent
    return service


def test_task_assigned_email_is_dispatched(svc, rows):
    emp, user, task, _ = rows

    asyncio.run(svc._process_task_assigned(str(task.id), emp.id, user.id))

    assert len(svc.sent) == 1
    assert svc.sent[0]["contact"] == emp.email
    assert svc.sent[0]["variables"]["assigned_by_name"] == user.username


def test_status_changed_email_is_dispatched(svc, rows):
    emp, user, task, _ = rows

    asyncio.run(svc._process_status_changed(str(task.id), emp.id, "todo", "done", user.id))

    assert len(svc.sent) == 1
    assert svc.sent[0]["variables"]["changed_by_name"] == user.username


def test_comment_added_email_is_dispatched(svc, rows):
    emp, user, task, comment = rows

    asyncio.run(svc._process_comment_added(str(task.id), str(comment.id), user.id))

    assert len(svc.sent) == 1
    assert svc.sent[0]["variables"]["author_name"] == user.username


def test_comment_by_invite_linked_assignee_is_not_emailed(svc, rows, db_session):
    # #186: only users.employee_id links the login to the employee.
    emp, user, task, comment = rows
    user.employee_id = emp.id
    db_session.add(user)
    db_session.commit()

    asyncio.run(svc._process_comment_added(str(task.id), str(comment.id), user.id))

    assert svc.sent == []


def test_receipt_shows_full_name_of_invite_linked_receiver(rows, db_session, monkeypatch):
    from app.modules.finance.models.receipt import Receipt
    from app.modules.notifications.services.payment_notifications import PaymentNotificationService
    from app.shared.datetime_utils import utc_now

    emp, user, _, _ = rows
    user.employee_id = emp.id
    receipt = Receipt(payer_name="P", payment_method="cash", received_by=user.id,
                      paid_at=utc_now(), created_at=utc_now())
    db_session.add_all([user, receipt])
    db_session.commit()

    service = PaymentNotificationService(repo=None)
    monkeypatch.setattr(service, "_get_template_by_name", lambda name: SimpleNamespace(name=name, is_active=True))
    monkeypatch.setattr(service, "_resolve_notification_recipients", lambda *a, **kw: [])

    ctx = service._load_receipt_context(receipt.id, 0, "R-1")

    assert ctx.processed_by_name == emp.full_name


def test_invite_linked_employee_has_account_and_is_listed(db_session):
    from app.modules.hr.repositories.staff_account_repository import StaffAccountRepository

    emp = _make_employee(db_session)
    user = User(username=f"inv_{uuid.uuid4().hex[:8]}@test.com", role="instructor",
                is_active=True, supabase_uid=str(uuid.uuid4()), employee_id=emp.id)
    db_session.add(user)
    db_session.commit()

    repo = StaffAccountRepository(db_session)
    assert [u.id for u in repo.linked_users(emp)] == [user.id]
    assert repo.has_account(emp) is True
