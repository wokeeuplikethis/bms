from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.routes.okved import replace_business_okved
from app.models.business import Business, BusinessOkved, OkvedCode
from app.models.applicability import ApplicabilityRule
from app.models.legislation import LegalDocument
from app.schemas.business import BusinessOkvedUpdate


class FakeQuery:
    def __init__(self, *, first=None, rows=None):
        self.first_value = first
        self.rows = rows if rows is not None else []
        self.deleted = False

    def filter(self, *args, **kwargs):
        return self

    def with_for_update(self):
        return self

    def first(self):
        return self.first_value

    def all(self):
        return self.rows

    def delete(self, **kwargs):
        self.deleted = True
        return 0


class FakeDB:
    def __init__(self, business, catalog, *, hide_inserted=False):
        self.business_query = FakeQuery(first=business)
        self.catalog_query = FakeQuery(rows=catalog)
        self.links_query = FakeQuery()
        self.hide_inserted = hide_inserted
        self.added = []
        self.committed = False
        self.rolled_back = False
        self.flushed = False

    def query(self, model):
        if model is Business:
            return self.business_query
        if model is OkvedCode:
            return self.catalog_query
        if model is BusinessOkved:
            return self.links_query
        if model in {LegalDocument, ApplicabilityRule}:
            return FakeQuery()
        raise AssertionError(f"Unexpected model: {model}")

    def add_all(self, rows):
        self.added = list(rows)
        if not self.hide_inserted:
            self.links_query.rows = self.added

    def flush(self):
        self.flushed = True

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


def make_context(*, hide_inserted=False):
    business_id = uuid4()
    owner_id = uuid4()
    business = SimpleNamespace(id=business_id, owner_user_id=owner_id)
    user = SimpleNamespace(id=owner_id, role="user")
    code = SimpleNamespace(code="62.01", name="Разработка компьютерного программного обеспечения", is_active=True)
    db = FakeDB(business, [code], hide_inserted=hide_inserted)
    return business_id, user, db


def test_replace_business_okved_flushes_commits_and_confirms_rows():
    business_id, user, db = make_context()

    result = replace_business_okved(
        business_id, BusinessOkvedUpdate(codes=["62.01"]), user, db
    )

    assert result == [{
        "code": "62.01",
        "name": "Разработка компьютерного программного обеспечения",
        "is_primary": True,
    }]
    assert db.flushed is True
    assert db.committed is True
    assert db.rolled_back is False
    assert db.business_query.first_value is not None


def test_replace_business_okved_empty_list_clears_links():
    business_id, user, db = make_context()

    result = replace_business_okved(
        business_id, BusinessOkvedUpdate(codes=[]), user, db
    )

    assert result == []
    assert db.links_query.deleted is True
    assert db.committed is True


def test_replace_business_okved_rolls_back_if_insert_is_not_visible():
    business_id, user, db = make_context(hide_inserted=True)

    with pytest.raises(HTTPException) as exc:
        replace_business_okved(
            business_id, BusinessOkvedUpdate(codes=["62.01"]), user, db
        )

    assert exc.value.status_code == 500
    assert db.flushed is True
    assert db.committed is False
    assert db.rolled_back is True


def test_replace_business_okved_rejects_code_missing_from_catalog():
    business_id, user, db = make_context()

    with pytest.raises(HTTPException) as exc:
        replace_business_okved(
            business_id, BusinessOkvedUpdate(codes=["99.99"]), user, db
        )

    assert exc.value.status_code == 422
    assert db.committed is False
    assert db.rolled_back is False
