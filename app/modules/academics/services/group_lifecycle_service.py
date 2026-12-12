"""
app/modules/academics/services/group_lifecycle_service.py
─────────────────────────────────────────────────────────
Orchestration service for complex group workflows.
Coordinates group, level, and session work for a group's lifecycle.
"""


from app.db.uow import UnitOfWork
from app.modules.academics.models import Course, Group, CourseSession
from app.modules.academics.models.group_level_models import (
    GroupLevel, GroupCourseHistory,
)
from app.modules.hr.models import Employee
import app.modules.academics.repositories.group_level_repository as repo
from app.shared.exceptions import BusinessRuleError, NotFoundError
from app.shared.audit_utils import apply_create_audit, apply_update_audit
from app.modules.academics.services.session_planning import create_sessions_in_session
from app.modules.academics.schemas.group_lifecycle_schemas import (
    CreateGroupWithLevelDTO,
    ProgressLevelDTO,
    GroupCreationResult,
    NextLevelCreationResult,
    SessionSummaryDTO,
)
from app.modules.academics.schemas.group_schemas import ScheduleGroupInput as CreateGroupDTO
from app.shared.time_helpers import next_weekday, fmt_12h
from app.shared.datetime_utils import cairo_today, utc_now


class GroupLifecycleService:
    """
    Orchestrates complex group workflows across multiple services.
    This is the high-level API that routers should call.
    """

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    def create_group_with_first_level(
        self,
        data: CreateGroupWithLevelDTO
    ) -> GroupCreationResult:
        """
        Atomic operation to create a group with its first level and sessions.
        
        Process:
        1. Create group record
        2. Create Level 1 GroupLevel record
        3. Generate sessions for Level 1
        4. All in single transaction
        
        Args:
            data: Group creation parameters with level and session config
            
        Returns:
            GroupCreationResult with group, level, and session details
        """
        session = self._uow.session
        # Get course info
        course = session.get(Course, data.group_input.course_id)
        if not course:
            raise NotFoundError(f"Course {data.group_input.course_id} not found")
            
        sessions_per_level = course.sessions_per_level
            
        # Phase 1: Create group
        group = Group(
            name=data.group_input.name or self._generate_group_name(data.group_input, course.name),
            course_id=data.group_input.course_id,
            instructor_id=data.group_input.instructor_id,
            level_number=1,
            max_capacity=data.group_input.max_capacity,
            default_day=data.group_input.schedule.day,
            default_time_start=data.group_input.schedule.time_start,
            default_time_end=data.group_input.schedule.time_end,
            notes=data.group_input.notes,
            status="active",
        )
        apply_create_audit(group)
        session.add(group)
        session.flush()  # Get group.id without commit

        # Phase 2: Create Level 1
        level = GroupLevel(
            group_id=group.id,
            level_number=1,
            course_id=group.course_id,
            instructor_id=group.instructor_id,
            sessions_planned=sessions_per_level,
            price_override=None,  # Use course default
            status="active",
        )
        apply_create_audit(level)
        session.add(level)
        session.flush()  # Get level.id for session linking

        # Phase 3: Determine start date
        start_date = data.start_date or data.group_input.start_date
        if not start_date:
            start_date = (
                next_weekday(cairo_today(), group.default_day)
                if group.default_day else cairo_today()
            )

        # Phase 4: Generate sessions
            
        sessions = create_sessions_in_session(
            session=session,
            group=group,
            sessions_count=sessions_per_level,
            start_date=start_date,
            group_level_id=level.id,
        )

        self._uow.commit()

        return GroupCreationResult(
            group_id=group.id,
            group_name=group.name,
            level_id=level.id,
            level_number=1,
            sessions_count=len(sessions),
            sessions=[self._serialize_session(s) for s in sessions],
        )

    def create_next_level(
        self,
        data: ProgressLevelDTO,
    ) -> NextLevelCreationResult:
        """
        Create a group's next level and its sessions.

        This is the academics half of group level progression: it completes the
        current level, creates the next level, generates its sessions, and
        updates the group. It does NOT commit and does NOT migrate enrollments —
        the caller owns the transaction and the enrollment migration step.

        Args:
            data: Progression parameters including group_id and price override.

        Returns:
            NextLevelCreationResult with old/new level details and session count.
        """
        session = self._uow.session
        if not session.get(Group, data.group_id):
            raise NotFoundError(f"Group {data.group_id} not found.")

        # Phase 1: Get current active level. None when the group's only running level
        # was cancelled (#57): the group stays on its number and progresses from there.
        current_level = repo.get_current_group_level(session, data.group_id)
        if current_level:
            current_level_number = current_level.level_number
        else:
            group_row = session.get(Group, data.group_id)
            if not repo.get_max_level_number(session, data.group_id):
                raise BusinessRuleError(f"No active level found for group {data.group_id}")
            current_level_number = group_row.level_number
        # Default: the first number never used; a cancelled level's number is not reused (#57)
        new_level_number = data.target_level or (
            max(current_level_number, repo.get_max_level_number(session, data.group_id) or 0) + 1
        )

        # Validate: target level must be greater than current level
        if new_level_number <= current_level_number:
            raise BusinessRuleError(
                f"Target level {new_level_number} must be greater than current level {current_level_number}"
            )

        # Phase 2: Check if target level already exists
        existing_next = repo.get_group_level_by_number(
            session, data.group_id, new_level_number
        )
        if existing_next:
            raise BusinessRuleError(
                f"Level {new_level_number} already exists for group {data.group_id}"
            )

        # Phase 3: Complete current level (if enabled)
        if data.complete_current_level and current_level:
            repo.complete_group_level(session, data.group_id, current_level_number)

        # Phase 4: Get group and handle course override
        group = session.get(Group, data.group_id)
        if not group:
            raise NotFoundError(f"Group {data.group_id} not found")

        old_course_id = group.course_id
        new_course_id = data.course_id or group.course_id

        # Validate course override if provided
        if data.course_id:
            new_course = session.get(Course, data.course_id)
            if not new_course:
                raise NotFoundError(f"Course {data.course_id} not found")
            # Update group's course_id
            group.course_id = data.course_id
            # Log course change in history
            history_record = GroupCourseHistory(
                group_id=data.group_id,
                course_id=old_course_id,
                notes=f"Course changed from {old_course_id} to {data.course_id} during level progression",
                assigned_at=utc_now(),
            )
            session.add(history_record)

        # Handle instructor override
        if data.instructor_id:
            # Validate instructor exists (employees table)
            instructor = session.get(Employee, data.instructor_id)
            if not instructor or instructor.deleted_at is not None:
                raise NotFoundError(f"Instructor {data.instructor_id} not found")
            # Update group's instructor_id
            group.instructor_id = data.instructor_id

        # Get course for pricing (may be new course if overridden)
        course = session.get(Course, new_course_id)
        if not course:
            raise NotFoundError(f"Course {new_course_id} not found")

        # Phase 5: Create new level
        new_level = GroupLevel(
            group_id=data.group_id,
            level_number=new_level_number,
            course_id=group.course_id,
            instructor_id=group.instructor_id,
            sessions_planned=course.sessions_per_level,
            price_override=data.price_override,
            status="active",
        )
        apply_create_audit(new_level)
        session.add(new_level)
        session.flush()

        # Phase 6: Generate sessions for new level

        sessions = create_sessions_in_session(
            session=session,
            group=group,
            sessions_count=course.sessions_per_level,
            start_date=data.session_start_date or (
                next_weekday(cairo_today(), group.default_day) if group.default_day else cairo_today()
            ),
            level_number=new_level_number,
            group_level_id=new_level.id,
        )

        # Phase 7: Update group's level_number and optional name
        group.level_number = new_level_number
        if data.group_name:
            group.name = data.group_name.strip()
        apply_update_audit(group)
        session.add(group)

        return NextLevelCreationResult(
            group_id=group.id,
            group_name=group.name,
            old_level_number=current_level_number,
            new_level_number=new_level_number,
            new_level_id=new_level.id,
            sessions_created=len(sessions),
        )

    def _generate_group_name(self, data: CreateGroupDTO, course_name: str) -> str:
        """Generate auto-name for a group."""
        return f"{course_name} - {data.schedule.day} {fmt_12h(data.schedule.time_start)}"


    def _serialize_session(self, session: CourseSession) -> SessionSummaryDTO:
        """Serialize a session for the result DTO."""
        return SessionSummaryDTO(
            id=session.id,
            session_number=session.session_number,
            session_date=session.session_date.isoformat() if session.session_date else None,
            start_time=session.start_time.isoformat() if session.start_time else None,
            end_time=session.end_time.isoformat() if session.end_time else None,
            status=session.status,
        )
