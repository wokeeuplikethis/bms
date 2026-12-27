# CI workflows

Текущая проверка GitHub Actions:
1. Установка зависимостей Python и Node.js.
2. Компиляционная проверка backend: `python -m compileall -q backend/app backend/migrations`.
3. Backend tests: `cd backend && pytest -q`.
4. Установка frontend-зависимостей.
5. Сборка frontend: `npm run build`.

Workflow синхронизации официального каталога ОКВЭД запускается отдельно. В CI не выполняются миграции и деплой Production. Любое расширение проверок должно сохранять разделение Development и Production.
