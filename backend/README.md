# Backend

Python + FastAPI modular monolith.

Planned layout:
- app/api — HTTP routes and dependencies
- app/core — configuration, security, logging
- app/models — SQLAlchemy models
- app/schemas — Pydantic contracts
- app/services — application services
- app/modules — bounded business modules
- migrations — Alembic migrations
- tests — unit, integration and contract tests

Backend implementation has not started. Do not place secrets or source-system credentials in this directory.
