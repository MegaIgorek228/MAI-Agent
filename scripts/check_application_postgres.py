"""Run the application read acceptance check in the test Compose backend."""

import asyncio
import json

from fastmcp import Client
from sqlalchemy import text

from app.db import own_engine
from app.mcp_tools import mcp


COLUMNS = [
    "id", "applicant_id", "program_code", "program_name",
    "form", "status", "created_at", "updated_at",
]
FIXTURES = (
    ("00000000-0000-4000-8000-000000000001", "01.03.01", "budget", "new"),
    ("00000000-0000-4000-8000-000000000002", "09.03.01", "paid", "accepted"),
)
MISSING_ID = "00000000-0000-4000-8000-000000000003"



async def main():
    assert own_engine.dialect.name == "postgresql"
    with own_engine.begin() as connection:
        database, version = connection.execute(
            text("SELECT current_database(), current_setting('server_version')")
        ).one()
        assert database == "mai_agent"
        print(f"PostgreSQL {version}, database={database}")
        for index, (application_id, code, form, status) in enumerate(FIXTURES, 1):
            applicant_id = f"00000000-0000-4000-8000-00000000001{index}"
            connection.execute(
                text("""
                    INSERT INTO applicants (id, full_name)
                    VALUES (:id, :name) ON CONFLICT (id) DO NOTHING
                """),
                {"id": applicant_id, "name": f"Synthetic applicant {index}"},
            )
            connection.execute(
                text("""
                    INSERT INTO applications
                        (id, applicant_id, program_code, program_name, form, status)
                    VALUES (:id, :applicant_id, :code, :name, :form, :status)
                    ON CONFLICT (id) DO NOTHING
                """),
                {"id": application_id, "applicant_id": applicant_id, "code": code,
                 "name": f"Synthetic program {index}", "form": form, "status": status},
            )

    async with Client(mcp) as client:
        for application_id, code, form, status in (*FIXTURES, (MISSING_ID, None, None, None)):
            result = await client.call_tool(
                "sql_query",
                {"sql": f"SELECT {', '.join(COLUMNS)} FROM applications "
                        f"WHERE id = '{application_id}'", "limit": 1},
            )
            data = result.data
            assert set(data) == {"columns", "rows", "row_count", "limit"}, data
            assert data["columns"] == COLUMNS and data["limit"] == 1, data
            rows = data["rows"]
            assert data["row_count"] == len(rows) == int(code is not None), data
            if rows:
                row = rows[0]
                assert set(row) == set(COLUMNS), row
                assert (row["id"], row["program_code"], row["form"], row["status"]) == (
                    application_id, code, form, status,
                ), row
            print(json.dumps({"application_id": application_id, **data}))


if __name__ == "__main__":
    asyncio.run(main())

