import io
import os
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

TEST_DATABASE_URL = "sqlite://"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

import app.db.session as db_session_module  # noqa: E402

db_session_module.engine = test_engine
db_session_module.SessionLocal = TestingSessionLocal

from app.main import app  # noqa: E402
from app.db.session import Base, get_db  # noqa: E402
from app.models.models import User, RoleEnum  # noqa: E402
from app.core.security import get_password_hash, create_access_token  # noqa: E402
from app.api.routes import photos as photos_router  # noqa: E402


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture(scope="function")
def client(db_session, monkeypatch):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db

    monkeypatch.setattr(
        photos_router,
        "upload_image",
        lambda file: ("https://res.cloudinary.com/demo/image/upload/sample.jpg", "photoshare/sample_id"),
    )
    monkeypatch.setattr(photos_router, "delete_image", lambda public_id: None)
    monkeypatch.setattr(
        photos_router,
        "build_transformed_url",
        lambda public_id, preset: f"https://res.cloudinary.com/demo/image/upload/{preset}/{public_id}.jpg",
    )
    monkeypatch.setattr(
        photos_router,
        "generate_qr_png",
        lambda url: io.BytesIO(b"\x89PNG\r\n\x1a\nfake-qr-bytes"),
    )

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()


@pytest.fixture
def create_user(db_session):
    def _create(
        username: str,
        email: str,
        password: str = "secret123",
        role: RoleEnum = RoleEnum.user,
        is_active: bool = True,
        full_name: str | None = None,
    ) -> User:
        user = User(
            username=username,
            email=email,
            full_name=full_name,
            hashed_password=get_password_hash(password),
            role=role,
            is_active=is_active,
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        return user

    return _create


@pytest.fixture
def auth_headers():
    def _headers(user: User) -> dict[str, str]:
        token, _ = create_access_token(subject=user.username, role=user.role.value)
        return {"Authorization": f"Bearer {token}"}

    return _headers