from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from app.models.identity import User
from app.models.business import OkvedCode


def _compiled(statement):
    return statement.compile(
        dialect=postgresql.dialect(),
        compile_kwargs={"render_postcompile": True},
    )


def test_auth_email_is_a_bound_parameter_not_sql():
    attack = "' OR 1=1; DROP TABLE users; --"
    compiled = _compiled(select(User).where(User.email == attack))
    assert attack not in str(compiled)
    assert attack in compiled.params.values()


def test_okved_search_text_is_a_bound_parameter_not_sql():
    attack = "' OR 1=1; DROP TABLE okved_codes; --"
    pattern = f"%{attack}%"
    compiled = _compiled(select(OkvedCode).where(OkvedCode.name.ilike(pattern)))
    assert attack not in str(compiled)
    assert pattern in compiled.params.values()
