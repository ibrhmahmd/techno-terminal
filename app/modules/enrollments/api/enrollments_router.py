"""
app/api/routers/enrollments.py
───────────────────────────────
Enrollments domain router.

Prefix: /api/v1 (mounted in main.py)
Tag:    Enrollments

Role policy:
  READ  -> require_any
  WRITE -> require_admin
"""
from typing import Optional
from fastapi import APIRouter, Body, Depends, Query

from app.api.schemas.common import ApiResponse
from app.modules.enrollments.api.schemas.enrollment import EnrollmentPublic, StudentEnrollmentSummaryPublic
from app.api.deps import require_admin, require_any
from app.modules.academics import ProgressLevelDTO
from app.modules.enrollments.api.schemas.progress import (
    CancelLevelInput,
    CancelLevelResult,
    ProgressGroupLevelRequest,
    ProgressGroupLevelResult,
)
from app.modules.enrollments.schemas.enrollment_schemas import EnrollStudentInput, TransferStudentInput, UpdateEnrollmentInput
from app.modules.auth import User
from app.modules.enrollments.api.deps import (
    get_enrollment_service,
    get_enrollment_directory_service,
    get_enrollment_lifecycle_service,
)
from app.modules.enrollments.services.enrollment_service import EnrollmentService
from app.modules.enrollments.services.enrollment_directory_service import EnrollmentDirectoryService
from app.modules.enrollments.services.enrollment_lifecycle_service import EnrollmentLifecycleService

router = APIRouter(tags=["Enrollments"])
progress_router = APIRouter(tags=["Academics — Groups"])

# enroll a student in a group
@router.post(
    "/enrollments",
    response_model=ApiResponse[EnrollmentPublic],
    status_code=201,
    summary="Enroll a student in a group",
)
def enroll_student(
    body: EnrollStudentInput,
    current_user: User = Depends(require_admin),
    svc: EnrollmentService = Depends(get_enrollment_service),
):
    enrollment_data = body.model_copy(update={"created_by": current_user.id})
    result = svc.enroll_student(enrollment_data)
    
    msg = "Student enrolled successfully."
    if result.capacity_exceeded:
        msg += " WARNING: Group capacity exceeded."
        
    return ApiResponse(
        data=EnrollmentPublic.model_validate(result.enrollment),
        message=msg
    )


@router.patch(
    "/enrollments/{enrollment_id}",
    response_model=ApiResponse[EnrollmentPublic],
    summary="Update enrollment details",
)
def update_enrollment(
    enrollment_id: int,
    body: UpdateEnrollmentInput,
    current_user: User = Depends(require_admin),
    svc: EnrollmentService = Depends(get_enrollment_service),
):
    result = svc.update_enrollment(
        enrollment_id, body,
        performed_by=current_user.id,
    )
    msg = "Enrollment updated successfully."
    if result.warnings:
        msg += " " + " ".join(result.warnings)
    return ApiResponse(
        data=EnrollmentPublic.model_validate(result.enrollment),
        message=msg
    )


# drop an enrollment
@router.delete(
    "/enrollments/{enrollment_id}",
    response_model=ApiResponse[EnrollmentPublic],
    summary="Drop an enrollment",
)
def drop_enrollment(
    enrollment_id: int,
    reason: Optional[str] = None,
    _user: User = Depends(require_admin),
    svc: EnrollmentService = Depends(get_enrollment_service),
):
    enr = svc.drop_enrollment(
        enrollment_id,
        performed_by=_user.id,
        reason=reason,
    )
    return ApiResponse(
        data=EnrollmentPublic.model_validate(enr),
        message="Enrollment dropped successfully."
    )


# transfer a student to a new group
@router.post(
    "/enrollments/transfer",
    response_model=ApiResponse[EnrollmentPublic],
    summary="Transfer a student to a new group",
)
def transfer_student(
    body: TransferStudentInput,
    current_user: User = Depends(require_admin),
    svc: EnrollmentService = Depends(get_enrollment_service),
):
    transfer_data = body.model_copy(update={"created_by": current_user.id})
    new_enr = svc.transfer_student(transfer_data)
    
    return ApiResponse(
        data=EnrollmentPublic.model_validate(new_enr),
        message="Student transferred successfully."
    )


# get student enrollment history
@router.get(
    "/enrollments/student/{student_id}",
    response_model=ApiResponse[list[EnrollmentPublic]],
    summary="Get student enrollment history",
)
def get_student_enrollments(
    student_id: int,
    _user: User = Depends(require_any),
    svc: EnrollmentDirectoryService = Depends(get_enrollment_directory_service),
):
    enrollments = svc.get_student_enrollments(student_id)
    return ApiResponse(data=[EnrollmentPublic.model_validate(e) for e in enrollments])


# apply sibling discount to enrollment
@router.post(
    "/enrollments/{enrollment_id}/discount",
    response_model=ApiResponse[EnrollmentPublic],
    summary="Set sibling discount on enrollment",
)
def apply_sibling_discount(
    enrollment_id: int,
    discount_amount: float = Query(50.0, ge=0),
    _user: User = Depends(require_admin),
    svc: EnrollmentService = Depends(get_enrollment_service),
):
    """
    Set the sibling/family discount of an active enrollment.
    The amount REPLACES discount_applied (a second call overwrites the first).
    """
    updated = svc.apply_sibling_discount(enrollment_id, discount_amount)
    return ApiResponse(
        data=EnrollmentPublic.model_validate(updated),
        message=f"Discount of {discount_amount} applied successfully."
    )


# get group enrollments summary
@router.get(
    "/enrollments/group/{group_id}/students-summary",
    response_model=ApiResponse[list[StudentEnrollmentSummaryPublic]],
    summary="Get student enrollments summary for a group",
)
def get_group_enrollments_summary(
    group_id: int,
    level: int = Query(None, ge=1, description="Filter to a specific level number"),
    _user: User = Depends(require_any),
    svc: EnrollmentDirectoryService = Depends(get_enrollment_directory_service),
):
    """
    Returns summary of all student enrollments for a group.
    Includes attendance counts and payment status.
    """
    summaries = svc.get_enrollments_summary_by_group(group_id, level_number=level)
    return ApiResponse(data=[StudentEnrollmentSummaryPublic.model_validate(s) for s in summaries])


# ── POST /academics/groups/{group_id}/progress-level ─────────────────────────

@progress_router.post(
    "/academics/groups/{group_id}/progress-level",
    response_model=ApiResponse[ProgressGroupLevelResult],
    status_code=200,
    summary="Progress group to next level",
)
def progress_group_level(
    group_id: int,
    body: ProgressGroupLevelRequest,
    _user: User = Depends(require_admin),
    svc: EnrollmentLifecycleService = Depends(get_enrollment_lifecycle_service),
):
    """
    Progress a group to the next level.
    Completes current level, creates new level, migrates enrollments,
    generates sessions, and logs activity for each affected student.
    """
    data = ProgressLevelDTO(
        group_id=group_id,
        price_override=body.price_override,
        auto_migrate_enrollments=body.auto_migrate_enrollments,
        target_level=body.target_level,
        complete_current_level=body.complete_current_level,
        instructor_id=body.instructor_id,
        session_start_date=body.session_start_date,
        course_id=body.course_id,
        group_name=body.group_name,
    )

    result = svc.progress_group_level(data)

    return ApiResponse(
        data=ProgressGroupLevelResult(
            old_level_number=result.old_level_number,
            new_level_number=result.new_level_number,
            enrollments_migrated=result.enrollments_migrated,
            sessions_created=result.sessions_created,
            message=result.message,
        ),
        message=result.message,
    )


# ── POST /academics/groups/{group_id}/levels/{level_number}/cancel ────────────

@progress_router.post(
    "/academics/groups/{group_id}/levels/{level_number}/cancel",
    response_model=ApiResponse[CancelLevelResult],
    summary="Cancel a group level",
)
def cancel_group_level_endpoint(
    group_id: int,
    level_number: int,
    body: CancelLevelInput = Body(...),
    current_user: User = Depends(require_admin),
    svc: EnrollmentLifecycleService = Depends(get_enrollment_lifecycle_service),
):
    """
    Cancel a level that hasn't been completed (archive, #57). Its scheduled sessions
    are cancelled, its students' enrolments dropped with nothing owed and their
    previous level reopened; students left with no group go to the waiting list.
    Refused (409) while the level has payments. Requires admin privileges.
    """
    result = svc.cancel_group_level(group_id, level_number, body.reason, current_user.id)
    return ApiResponse(
        data=CancelLevelResult(
            level_id=result.level_id,
            level_number=result.level_number,
            status=result.status,
            cancelled_at=result.cancelled_at,
            reason=body.reason,
        ),
        message=f"Level {level_number} cancelled successfully.",
    )
