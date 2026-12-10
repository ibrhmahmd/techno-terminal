"""
app/modules/academics/api/sessions_router.py
────────────────────────────────────────────
Sessions router.

Endpoints for session management.
"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.schemas.common import ApiResponse
from app.modules.academics.api.schemas.session import SessionPublic, AddExtraSessionRequest
from app.api.deps import require_admin, require_any
from app.modules.academics.api.deps import get_session_service
from app.modules.academics.schemas.session_schemas import AddExtraSessionInput, UpdateSessionDTO
from app.modules.auth import User
from app.modules.academics.services.session_service import SessionService

router = APIRouter(tags=["Academics — Sessions"])

# add an extra session to a group
@router.post(
    "/academics/groups/{group_id}/sessions",
    response_model=ApiResponse[SessionPublic],
    status_code=201,
    summary="Add an extra session to a group",
)
def add_extra_session(
    group_id: int,
    body: AddExtraSessionRequest,
    _user: User = Depends(require_admin),
    svc: SessionService = Depends(get_session_service),
):
    session_data = AddExtraSessionInput(group_id=group_id, **body.model_dump())
    session = svc.add_extra_session(session_data)
    return ApiResponse(
        data=SessionPublic.model_validate(session),
        message="Extra session added.",
    )


# get session details
@router.get(
    "/academics/sessions/{session_id}",
    response_model=ApiResponse[SessionPublic],
    summary="Get session details",
)
def get_session_endpoint(
    session_id: int,
    _user: User = Depends(require_any),
    svc: SessionService = Depends(get_session_service),
):
    """Returns session details."""
    session = svc.get_session_by_id(session_id)
    return ApiResponse(data=SessionPublic.model_validate(session))


# update a session
@router.patch(
    "/academics/sessions/{session_id}",
    response_model=ApiResponse[SessionPublic],
    summary="Update a session (date, time, status, notes)",
)
def update_session(
    session_id: int,
    body: UpdateSessionDTO,
    _user: User = Depends(require_admin),
    svc: SessionService = Depends(get_session_service),
):
    session = svc.update_session(session_id, body)
    return ApiResponse(data=SessionPublic.model_validate(session))


# delete a session
@router.delete(
    "/academics/sessions/{session_id}",
    response_model=ApiResponse[None],
    summary="Delete a session",
)
def delete_session(
    session_id: int,
    _user: User = Depends(require_admin),
    svc: SessionService = Depends(get_session_service),
):
    svc.delete_session(session_id)
    return ApiResponse(data=None, message="Session deleted successfully.")


# cancel a session
@router.post(
    "/academics/sessions/{session_id}/cancel",
    response_model=ApiResponse[SessionPublic],
    summary="Cancel a session",
)
def cancel_session(
    session_id: int,
    _user: User = Depends(require_admin),
    svc: SessionService = Depends(get_session_service),
):
    session = svc.cancel_session(session_id)
    return ApiResponse(
        data=SessionPublic.model_validate(session),
        message="Session cancelled and rescheduled successfully."
    )


# reactivate a cancelled session
@router.post(
    "/academics/sessions/{session_id}/reactivate",
    response_model=ApiResponse[SessionPublic],
    summary="Reactivate a cancelled session",
)
def reactivate_session(
    session_id: int,
    _user: User = Depends(require_admin),
    svc: SessionService = Depends(get_session_service),
):
    """
    Reactivate a previously cancelled session.
    Restores the session to scheduled status and removes the replacement session it was cancelled with
    (409 if that replacement already has attendance). Attendance rows are never changed.
    """
    result = svc.reactivate_session(session_id)
    return ApiResponse(
        data=SessionPublic.model_validate(result.session),
        message="Session reactivated successfully." if result.replacement_removed else (
            "Session reactivated. It was cancelled before replacement tracking, so its "
            "replacement session was kept: delete it manually if it is surplus."
        ),
    )


class SubstituteInstructorRequest(BaseModel):
    instructor_id: int

@router.post(
    "/academics/sessions/{session_id}/substitute",
    response_model=ApiResponse[SessionPublic],
    summary="Mark substitute instructor",
)
def substitute_instructor(
    session_id: int,
    body: SubstituteInstructorRequest,
    _user: User = Depends(require_admin),
    svc: SessionService = Depends(get_session_service),
):
    session = svc.mark_substitute_instructor(session_id, body.instructor_id)
    return ApiResponse(
        data=SessionPublic.model_validate(session),
        message="Substitute instructor marked successfully."
    )
