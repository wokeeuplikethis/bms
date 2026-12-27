from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.deps import effective_user


class FakeDB:
    def __init__(self, users):
        self.users = users

    def get(self, model, key):
        return self.users.get(key)


def test_effective_user_returns_original_when_not_impersonating():
    admin = SimpleNamespace(id=uuid4(), email="admin@example.com", role="admin", is_active=True)
    session = SimpleNamespace(impersonated_user_id=None, impersonated_business_id=None)
    assert effective_user((admin, session), FakeDB({})) is admin


def test_impersonation_exposes_target_as_regular_user_without_mutating_roles():
    admin_id = uuid4()
    target_id = uuid4()
    admin = SimpleNamespace(id=admin_id, email="admin@example.com", role="admin", is_active=True)
    target = SimpleNamespace(id=target_id, email="client@example.com", role="user", is_active=True)
    session = SimpleNamespace(impersonated_user_id=target_id, impersonated_business_id=uuid4())
    current = effective_user((admin, session), FakeDB({target_id: target}))
    assert current.id == target_id
    assert current.email == "client@example.com"
    assert current.role == "user"
    assert current.is_impersonating is True
    assert current.admin_email == "admin@example.com"
    assert admin.role == "admin"
    assert target.role == "user"


def test_impersonation_rejects_inactive_target():
    admin = SimpleNamespace(id=uuid4(), email="admin@example.com", role="admin", is_active=True)
    target_id = uuid4()
    target = SimpleNamespace(id=target_id, email="disabled@example.com", role="user", is_active=False)
    session = SimpleNamespace(impersonated_user_id=target_id, impersonated_business_id=uuid4())
    with pytest.raises(HTTPException) as exc:
        effective_user((admin, session), FakeDB({target_id: target}))
    assert exc.value.status_code == 401


def test_non_admin_cannot_use_impersonation_context():
    user = SimpleNamespace(id=uuid4(), email="user@example.com", role="user", is_active=True)
    target_id = uuid4()
    target = SimpleNamespace(id=target_id, email="target@example.com", role="user", is_active=True)
    session = SimpleNamespace(impersonated_user_id=target_id, impersonated_business_id=uuid4())
    with pytest.raises(HTTPException) as exc:
        effective_user((user, session), FakeDB({target_id: target}))
    assert exc.value.status_code == 401


def test_admin_can_preview_own_profile_as_regular_user():
    admin_id = uuid4()
    admin = SimpleNamespace(id=admin_id, email="admin@example.com", role="admin", is_active=True)
    session = SimpleNamespace(impersonated_user_id=admin_id, impersonated_business_id=uuid4())
    current = effective_user((admin, session), FakeDB({admin_id: admin}))
    assert current.id == admin_id
    assert current.role == "user"
    assert current.is_impersonating is True
    assert admin.role == "admin"
