from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.security import create_access_token, hash_password, verify_password
from app.core.exceptions import AuthenticationError, ConflictError
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest

# Dummy hash used when an email is not found to reduce timing-based email enumeration.
_DUMMY_PASSWORD_HASH = hash_password("accessguard-dummy-timing-equalizer-1")


class AuthService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)

    def register(self, payload: RegisterRequest) -> User:
        if self.users.get_by_email(payload.email):
            raise ConflictError("An account with this email already exists.")
        if self.users.get_by_username(payload.username):
            raise ConflictError("This username is already taken.")

        password_hash = hash_password(payload.password)
        try:
            return self.users.create(
                email=payload.email,
                username=payload.username,
                password_hash=password_hash,
            )
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("An account with this email or username already exists.") from exc

    def authenticate(self, payload: LoginRequest) -> tuple[User, str, int]:
        user = self.users.get_by_email(payload.email)
        if user is None:
            verify_password(payload.password, _DUMMY_PASSWORD_HASH)
            raise AuthenticationError("Invalid email or password.")
        if not verify_password(payload.password, user.password_hash):
            raise AuthenticationError("Invalid email or password.")
        if not user.is_active:
            raise AuthenticationError("This account is inactive.")

        token, expires_in = create_access_token(user.id)
        return user, token, expires_in
