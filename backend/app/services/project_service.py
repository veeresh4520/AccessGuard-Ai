import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models.project import Project
from app.models.user import User
from app.repositories.project_repository import ProjectRepository
from app.schemas.project import ProjectCreateRequest


class ProjectService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.projects = ProjectRepository(db)

    def create_project(self, user: User, payload: ProjectCreateRequest) -> Project:
        existing = self.projects.get_by_owner_and_name(user.id, payload.name)
        if existing is not None:
            raise ConflictError("You already have a project with this name.")

        try:
            return self.projects.create(
                user_id=user.id,
                name=payload.name,
                description=payload.description,
            )
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("You already have a project with this name.") from exc

    def list_projects(self, user: User) -> list[Project]:
        return self.projects.list_by_owner(user.id)

    def get_project(self, user: User, project_id: uuid.UUID) -> Project:
        project = self.projects.get_by_id(project_id)
        if project is None:
            raise NotFoundError("Project not found.")
        if project.user_id != user.id:
            raise ForbiddenError("You do not have permission to access this project.")
        return project
