"""
app/modules/academics/repositories/session_repository.py
─────────────────────────────────────────
Repository functions for the Session slice.
"""
from typing import Sequence
from sqlmodel import Session, select, func
from app.modules.academics.models import CourseSession
from app.modules.academics.models.group_level_models import GroupLevel
from app.modules.academics.models.group_models import Group


def get_session_by_id(session: Session, session_id: int) -> CourseSession | None:
    return session.get(CourseSession, session_id)


def list_sessions_by_group(
    session: Session, group_id: int, include_cancelled: bool = False
) -> Sequence[CourseSession]:
    stmt = select(CourseSession).where(CourseSession.group_id == group_id)
    if not include_cancelled:
        stmt = stmt.where(CourseSession.status != "cancelled")
    stmt = stmt.order_by(CourseSession.session_date, CourseSession.start_time)
    return session.exec(stmt).all()


def list_sessions_by_level(
    session: Session, group_id: int, level_number: int
) -> Sequence[CourseSession]:
    stmt = (
        select(CourseSession)
        .where(
            CourseSession.group_id == group_id,
            CourseSession.level_number == level_number,
        )
        .order_by(CourseSession.session_number)
    )
    return session.exec(stmt).all()


def lock_group_row(session: Session, group_id: int) -> None:
    """Row lock on the group until the transaction ends: serialises session numbering (#259)."""
    session.exec(select(Group.id).where(Group.id == group_id).with_for_update()).first()


def count_sessions(session: Session, group_id: int, level_number: int) -> int:
    stmt = select(func.count(CourseSession.id)).where(
        CourseSession.group_id == group_id,
        CourseSession.level_number == level_number,
        CourseSession.status != "cancelled"
    )
    result = session.exec(stmt).first()
    return result or 0


def has_active_session_on(session: Session, group_id: int, on_date) -> bool:
    stmt = select(CourseSession.id).where(
        CourseSession.group_id == group_id,
        CourseSession.session_date == on_date,
        CourseSession.status != "cancelled",
    )
    return session.exec(stmt).first() is not None


def create_session(session: Session, course_session: CourseSession) -> CourseSession:
    session.add(course_session)
    session.flush()
    return course_session


def get_next_session_number(session: Session, group_id: int, level_number: int) -> int:
    stmt = select(func.max(CourseSession.session_number)).where(
        CourseSession.group_id == group_id,
        CourseSession.level_number == level_number
    )
    max_num = session.exec(stmt).first()
    return (max_num or 0) + 1


def delete_session(session: Session, session_id: int) -> bool:
    cs = session.get(CourseSession, session_id)
    if cs:
        session.delete(cs)
        return True
    return False


def get_group_level_id(
    session: Session, group_id: int, level_number: int
) -> int | None:
    """Look up a GroupLevel.id by (group_id, level_number)."""
    stmt = (
        select(GroupLevel.id)
        .where(GroupLevel.group_id == group_id)
        .where(GroupLevel.level_number == level_number)
    )
    result = session.exec(stmt).first()
    return result


def list_sessions_by_group_level(
    session: Session, group_level_id: int
) -> Sequence[CourseSession]:
    """Return sessions filtered by exact group_level_id FK."""
    stmt = (
        select(CourseSession)
        .where(CourseSession.group_level_id == group_level_id)
        .order_by(CourseSession.session_date, CourseSession.start_time)
    )
    return session.exec(stmt).all()


def get_sessions_for_levels(
    session: Session, group_id: int, level_numbers: list[int]
) -> Sequence[CourseSession]:
    """Returns all sessions for multiple level numbers in a group."""
    stmt = (
        select(CourseSession)
        .where(
            CourseSession.group_id == group_id,
            CourseSession.level_number.in_(level_numbers),
        )
        .order_by(CourseSession.session_number)
    )
    return session.exec(stmt).all()
