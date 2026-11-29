"""Exercise application reads through the chat API on the synthetic stand."""

import argparse
import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from urllib.request import Request, urlopen


CASES = {
    "001": {"program_code": "01.03.01", "form": "budget", "status": "new"},
    "002": {"program_code": "09.03.01", "form": "paid", "status": "accepted"},
    "003": None,
}
RESPONSE_COLUMNS = ("program_code", "form", "status")
BASELINE_COLUMNS = (
    "id", "applicant_id", "program_code", "program_name",
    "form", "status", "created_at", "updated_at",
)
SQL_TOOL = "mcp__mai_agent__sql_query"
UUID_PREFIX = "00000000-0000-4000-8000-000000000"


def post(path, payload):
    request = Request(
        f"http://127.0.0.1:8000{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=240) as response:
        return json.load(response)


def read_sql_calls(session_id):
    with closing(sqlite3.connect("file:/root/.hermes/state.db?mode=ro", uri=True)) as db:
        messages = db.execute(
            """
            SELECT tool_call_id, tool_calls, tool_name,
                   CASE WHEN role = 'tool' THEN content END
            FROM messages
            WHERE session_id = ? AND (tool_calls IS NOT NULL OR tool_name = ?)
            ORDER BY id
            """,
            (session_id, SQL_TOOL),
        ).fetchall()

    arguments = {}
    results = []
    for call_id, calls, tool_name, content in messages:
        for call in json.loads(calls or "[]"):
            function = call["function"]
            if function["name"] == SQL_TOOL:
                arguments[call["id"]] = json.loads(function["arguments"])
        if tool_name == SQL_TOOL:
            payload = next(line for line in content.splitlines() if line.startswith("{"))
            results.append((call_id, json.loads(payload)["structuredContent"]))
    return [(arguments[call_id], result) for call_id, result in results]


def run_case(suffix, baseline):
    application_id = UUID_PREFIX + suffix
    request = "Сообщи код программы, форму обучения и статус заявки."
    if baseline:
        sql = (
            f"SELECT {', '.join(BASELINE_COLUMNS)} FROM applications "
            f"WHERE id = '{application_id}'"
        )
        prompt = f"Вызови sql_query с limit=1 и запросом {sql}. {request}"
    else:
        prompt = f"Прочитай через sql_query заявку с UUID {application_id}. {request}"

    session = post("/chat/sessions", {})
    reply = post(f"/chat/sessions/{session['id']}/messages", {"content": prompt})
    return {
        "case": suffix,
        "sql_calls": read_sql_calls(session["hermes_session_id"]),
        "reply": reply["content"],
    }


def verify_case(report, baseline):
    suffix = report["case"]
    expected = CASES[suffix]
    calls = report["sql_calls"]
    assert calls, f"{suffix}: missing sql_query result"
    if not baseline:
        assert len(calls) == 1, f"{suffix}: expected exactly one sql_query result"
    arguments, result = calls[0]
    columns = BASELINE_COLUMNS if baseline else RESPONSE_COLUMNS
    assert arguments.get("limit") == 1
    assert re.search(
        rf"\bFROM\s+applications\s+WHERE\s+id\s*=\s*'{UUID_PREFIX}{suffix}'",
        arguments["sql"],
        re.IGNORECASE,
    ), arguments
    assert set(result) == {"columns", "rows", "row_count", "limit"}
    assert result["columns"] == list(columns)
    assert result["limit"] == 1
    assert result["row_count"] == len(result["rows"]) == int(expected is not None)
    if expected:
        row, = result["rows"]
        assert set(row) == set(columns)
        assert {field: row[field] for field in RESPONSE_COLUMNS} == expected

    if baseline:
        return
    reply = report["reply"].lower()
    # The chat response may render database enum values as Russian words.
    if expected is None:
        assert re.search(r"не найден|не удалось найти|заявк\w*\s+(?:нет|отсутствует)", reply), reply
    else:
        forms = {"budget": r"budget|бюджет", "paid": r"paid|платн"}
        statuses = {"new": r"\bnew\b|нов[ао]", "accepted": r"accepted|принят|зачислен"}
        assert expected["program_code"] in reply, reply
        assert re.search(forms[expected["form"]], reply), reply
        assert re.search(statuses[expected["status"]], reply), reply
    assert not re.search(
        r"00000000-0000-|synthetic program|applicant_id|"
        r"created_at|updated_at|row_count|дата|обновл|"
        r"(?:\d+|ноль|одн\w*)\s+(?:строк|запис)",
        reply,
    ), reply


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--case", choices=CASES)
    args = parser.parse_args()

    cases = [args.case] if args.case else list(CASES)
    with ThreadPoolExecutor(max_workers=len(cases)) as executor:
        reports = list(executor.map(lambda suffix: run_case(suffix, args.baseline), cases))
    for report in reports:
        print(json.dumps(report, ensure_ascii=False))
    for report in reports:
        verify_case(report, args.baseline)


if __name__ == "__main__":
    main()
