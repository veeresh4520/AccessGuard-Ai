import uuid

from fastapi import APIRouter, Depends, status

from app.auth.dependencies import get_current_user
from app.models.user import User
from app.schemas.task import (
    DemoTaskRequest,
    DemoTaskSubmitResponse,
    TaskStatusResponse,
)
from app.services.task_service import TaskService

router = APIRouter(prefix="/tasks", tags=["Background Tasks"])


@router.post(
    "/demo",
    response_model=DemoTaskSubmitResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def submit_demo_task(
    payload: DemoTaskRequest,
    current_user: User = Depends(get_current_user),
) -> DemoTaskSubmitResponse:
    task_id = TaskService().submit_demo_task(current_user, payload)
    return DemoTaskSubmitResponse(task_id=task_id, status="queued")


@router.get("/{task_id}", response_model=TaskStatusResponse)
def get_task_status(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> TaskStatusResponse:
    return TaskService().get_task_status(current_user, str(task_id))
