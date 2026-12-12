"""
app/modules/analytics/repositories/academic_repository.py
─────────────────────────────────────────────────────────
Data access layer for academic analytics.
"""

from datetime import date
from app.shared.datetime_utils import cairo_today
from typing import Optional
from sqlmodel import Session
from sqlalchemy import text
from app.modules.analytics.schemas import (
    UnpaidAttendeeDTO,
    AttendanceHeatmapRowDTO,
    StudentProgressDTO,
    CourseCompletionDTO,
)


class AcademicRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_active_enrollment_count(self) -> int:
        """Total number of active enrollments across all groups and courses."""
        stmt = text("SELECT COUNT(id) FROM enrollments WHERE status = 'active'")
        result = self._session.execute(stmt).scalar()
        return int(result or 0)


    def get_today_unpaid_attendees(self, target_date: Optional[date] = None) -> list[UnpaidAttendeeDTO]:
        """Students who attended today but have debt (P6: account balance < 0) on any enrollment."""
        if target_date is None:
            target_date = cairo_today()
        stmt = text("""
            SELECT DISTINCT
                st.id AS student_id,
                st.full_name AS student_name,
                COALESCE(gr.name, '') AS group_name,
                g.full_name AS parent_name,
                g.phone_primary,
                SUM(CASE WHEN vb.balance < 0 THEN -vb.balance ELSE 0 END)
                    OVER (PARTITION BY st.id) AS total_balance
            FROM attendance a
            JOIN sessions s ON a.session_id = s.id
            JOIN groups gr ON s.group_id = gr.id
            JOIN students st ON a.student_id = st.id
            JOIN v_enrollment_balance vb ON vb.student_id = st.id
            LEFT JOIN student_parents sg ON sg.student_id = st.id AND sg.is_primary = TRUE
            LEFT JOIN parents g ON g.id = sg.parent_id
            WHERE s.session_date = :target_date
              AND a.status IN ('present', 'late')
              AND st.deleted_at IS NULL
              AND vb.balance < 0
            ORDER BY total_balance DESC
        """)
        rows = self._session.execute(stmt, {"target_date": str(target_date)}).all()
        return [UnpaidAttendeeDTO(**r._mapping) for r in rows]


    def get_attendance_heatmap(self, group_id: int, level_number: int) -> list[AttendanceHeatmapRowDTO]:
        """Returns per-student per-session attendance status for a group+level."""
        stmt = text("""
            SELECT
                st.id AS student_id,
                st.full_name AS student_name,
                s.id AS session_id,
                s.session_number,
                s.session_date,
                COALESCE(a.status, 'unmarked') AS status
            FROM enrollments en
            JOIN students st ON en.student_id = st.id
            CROSS JOIN sessions s
            LEFT JOIN attendance a ON a.student_id = st.id AND a.session_id = s.id
            WHERE en.group_id = :group_id
              AND en.level_number = :level
              AND s.group_id = :group_id
              AND s.level_number = :level
              AND st.deleted_at IS NULL
            ORDER BY st.full_name, s.session_number
        """)
        rows = self._session.execute(stmt, {"group_id": group_id, "level": level_number}).all()
        return [AttendanceHeatmapRowDTO(**r._mapping) for r in rows]


    def get_student_progress(
        self, student_id: Optional[int] = None, 
        group_id: Optional[int] = None
    ) -> list[StudentProgressDTO]:
        """Student progress analytics for all or specific student/group."""
        params = {}
    
        if student_id and group_id:
            where_sql = "en.status = 'active' AND st.id = :student_id AND en.group_id = :group_id"
            params["student_id"] = student_id
            params["group_id"] = group_id
        elif student_id:
            where_sql = "en.status = 'active' AND st.id = :student_id"
            params["student_id"] = student_id
        elif group_id:
            where_sql = "en.status = 'active' AND en.group_id = :group_id"
            params["group_id"] = group_id
        else:
            where_sql = "en.status = 'active'"
        where_sql += " AND st.deleted_at IS NULL"
    
        base_sql = f"""
            SELECT
                st.id AS student_id,
                st.full_name AS student_name,
                c.name AS course_name,
                g.name AS group_name,
                en.level_number AS current_level,
                COALESCE(vgs.total_sessions, 0) AS total_sessions,
                COALESCE(att.sessions_attended, 0) AS sessions_attended,
                COALESCE(att.sessions_missed, 0) AS sessions_missed,
                CASE
                    WHEN COALESCE(vgs.total_sessions, 0) = 0 THEN 0
                    ELSE ROUND(
                        100.0 * COALESCE(att.sessions_attended, 0) / vgs.total_sessions, 1
                    )
                END AS attendance_pct,
                CASE
                    WHEN COALESCE(att.sessions_attended, 0) >= COALESCE(vgs.total_sessions, 0) * 0.8 
                        THEN 'on_track'
                    WHEN COALESCE(att.sessions_attended, 0) >= COALESCE(vgs.total_sessions, 0) * 0.6 
                        THEN 'at_risk'
                    ELSE 'behind'
                END AS progress_status,
                NULL AS estimated_completion_date,
                (en.created_at AT TIME ZONE 'Africa/Cairo')::date AS enrollment_date,
                NULL AS last_attendance_date
            FROM enrollments en
            JOIN students st ON en.student_id = st.id
            JOIN groups g ON en.group_id = g.id
            JOIN courses c ON g.course_id = c.id
            LEFT JOIN v_enrollment_attendance att ON att.enrollment_id = en.id
            LEFT JOIN v_group_session_count vgs ON vgs.group_id = en.group_id
                AND vgs.level_number = en.level_number
            WHERE {where_sql}
            ORDER BY st.full_name, c.name
        """
        stmt = text(base_sql)
    
        rows = self._session.execute(stmt, params).all()
        return [StudentProgressDTO(**r._mapping) for r in rows]


    def get_course_completion(self) -> list[CourseCompletionDTO]:
        """Course completion rates analysis per course."""
        stmt = text("""
            SELECT 
                c.id as course_id,
                c.name as course_name,
                COUNT(e.id) FILTER (WHERE e.status = 'active' OR e.status = 'completed') as started_count,
                COUNT(e.id) FILTER (WHERE e.status = 'completed') as completed_count,
                COUNT(e.id) FILTER (WHERE e.status = 'dropped' AND NOT COALESCE((e.metadata->>'cancelled_level')::boolean, false)) as dropped_count,
                COUNT(e.id) FILTER (WHERE e.status = 'active') as in_progress_count,
                CASE 
                    WHEN COUNT(e.id) FILTER (WHERE e.status = 'active' OR e.status = 'completed') = 0 
                    THEN 0
                    ELSE ROUND(
                        100.0 * COUNT(e.id) FILTER (WHERE e.status = 'completed') 
                        / COUNT(e.id) FILTER (WHERE e.status = 'active' OR e.status = 'completed'), 1
                    )
                END as completion_pct,
                NULL as avg_days_to_complete
            FROM courses c
            LEFT JOIN groups g ON g.course_id = c.id
            LEFT JOIN enrollments e ON e.group_id = g.id
            GROUP BY c.id, c.name
            HAVING COUNT(e.id) > 0
            ORDER BY completion_pct DESC
        """)
        rows = self._session.execute(stmt).all()
        return [CourseCompletionDTO(**r._mapping) for r in rows]
