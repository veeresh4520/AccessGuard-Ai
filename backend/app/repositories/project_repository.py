import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.project import Project


class ProjectRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, project_id: uuid.UUID) -> Project | None:
        return self.db.get(Project, project_id)

    def get_by_owner_and_name(self, user_id: uuid.UUID, name: str) -> Project | None:
        stmt = select(Project).where(Project.user_id == user_id, Project.name == name)
        return self.db.execute(stmt).scalar_one_or_none()

    def list_by_owner(self, user_id: uuid.UUID) -> list[Project]:
        stmt = (
            select(Project)
            .where(Project.user_id == user_id)
            .order_by(Project.created_at.desc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def create(self, user_id: uuid.UUID, name: str, description: str | None) -> Project:
        project = Project(
            user_id=user_id,
            name=name,
            description=description,
        )
        self.db.add(project)
        self.db.commit()
        self.db.refresh(project)
        return project
