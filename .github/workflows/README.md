# CI workflows

Planned pipeline:
1. Python lint/type checks and pytest.
2. Frontend lint, type checks and build.
3. Dependency/security checks.
4. Docker build validation.
5. Migration checks in a disposable test database.

Production deployment must be a separate protected workflow with explicit environment secrets and a controlled migration/rollback procedure.
