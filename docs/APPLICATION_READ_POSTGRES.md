# Приёмка чтения заявки на PostgreSQL

Проверка для [#19](https://github.com/Monyzik/MAI-Agent/issues/19) использует действующий MCP-инструмент `sql_query` и сценарии [#10](https://github.com/Monyzik/MAI-Agent/issues/10) и [#15](https://github.com/Monyzik/MAI-Agent/issues/15). [Фикстуры и проверка](../scripts/check_application_postgres.py) содержат две синтетические пары «абитуриент и заявка» по описанию [#4](https://github.com/Monyzik/MAI-Agent/issues/4). Готовые значения и файлы фикстур в связанных задачах отсутствовали, поэтому для этого прогона заданы отдельные UUID.

## Воспроизведение

Из корня репозитория в PowerShell, с запущенным Docker и свободным портом 5432. Проект Compose `mai-task19` создаёт отдельный том `mai-task19_postgres_data`. Одноразовый контейнер backend инициализирует базы и вызывает инструмент через клиент FastMCP внутри процесса. Для прогона ключ LLM и токен Telegram не нужны.

```powershell
docker compose -p mai-task19 up -d --wait postgres
docker compose -p mai-task19 build backend
Get-Content -Raw scripts/check_application_postgres.py | docker compose -p mai-task19 run --rm -T backend sh -c 'python -m app.init_databases && python -'
```

Скрипт печатает версию PostgreSQL и JSON каждого вызова. Повторный запуск использует те же UUID. После проверки остановить тестовый проект можно командой `docker compose -p mai-task19 down`. Тестовый том сохраняется для повторного запуска.

## Контракт чтения

Вызов `sql_query(sql=..., limit=1)` выполняет запрос в базе `mai_agent`:

```sql
SELECT id, applicant_id, program_code, program_name, form, status, created_at, updated_at
FROM applications
WHERE id = '<UUID из сценария>'
```

Поля верхнего уровня для всех случаев — `columns`, `rows`, `row_count`, `limit`. В `columns` ожидаются восемь имён в порядке SELECT, `limit` равен 1.

| UUID (последние 3 цифры) | Ожидаемый ответ |
| --- | --- |
| 001 | `row_count=1`, одна строка со всеми восемью полями, `status=new` |
| 002 | `row_count=1`, одна строка со всеми восемью полями, `status=accepted` |
| 003 | `row_count=0`, `rows=[]`, те же восемь имён в `columns` |

Этот прогон проверяет чтение на уровне MCP. Проверка принадлежности записи пользователю в сценарий не входит. Штатный pytest использует SQLite, прогон PostgreSQL выполняется отдельной командой выше.

## Фактический результат

Прогон прошёл на PostgreSQL 16.16, база `mai_agent`, проект Compose `mai-task19`. Во всех трёх ответах присутствовали `columns`, `rows`, `row_count` и `limit`. Значение `limit` равно 1.

| UUID (последние 3 цифры) | Фактический ответ |
| --- | --- |
| 001 | `row_count=1`, строка содержит `id`, `applicant_id`, `program_code`, `program_name`, `form`, `status`, `created_at`, `updated_at`. Статус `new`. |
| 002 | `row_count=1`, строка содержит те же восемь полей. Статус `accepted`. |
| 003 | `row_count=0`, `rows=[]`. В `columns` остались те же восемь имён. |

