"""SQLite database layer with WAL mode for concurrent multi-user scoring."""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from typing import Any

DB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DB_PATH = os.environ.get("CHAM_DIEM_DB_PATH", os.path.join(DB_DIR, "cham_diem.db"))

STEP_MAX = {
    "step1_score": 15.0,
    "step2_score": 15.0,
    "step3_score": 30.0,
    "step4_score": 20.0,
    "step5_score": 20.0,
}


def get_connection() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=10000;")
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS evaluations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                department TEXT NOT NULL,
                eval_date TEXT NOT NULL,
                scenario_no INTEGER NOT NULL CHECK(scenario_no BETWEEN 1 AND 5),
                evaluator_name TEXT NOT NULL,
                group_rep_name TEXT NOT NULL DEFAULT '',
                step1_score REAL NOT NULL,
                step1_note TEXT NOT NULL DEFAULT '',
                step2_score REAL NOT NULL,
                step2_note TEXT NOT NULL DEFAULT '',
                step3_score REAL NOT NULL,
                step3_note TEXT NOT NULL DEFAULT '',
                step4_score REAL NOT NULL,
                step4_note TEXT NOT NULL DEFAULT '',
                step5_score REAL NOT NULL,
                step5_note TEXT NOT NULL DEFAULT '',
                total_score REAL NOT NULL,
                classification TEXT NOT NULL,
                check_no_phone INTEGER NOT NULL DEFAULT 0,
                check_demeanor INTEGER NOT NULL DEFAULT 0,
                check_trap_handling INTEGER NOT NULL DEFAULT 0,
                check_no_blame INTEGER NOT NULL DEFAULT 0,
                check_count INTEGER NOT NULL DEFAULT 0,
                strengths TEXT NOT NULL DEFAULT '',
                improvements TEXT NOT NULL DEFAULT ''
            );
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_eval_rank ON evaluations(total_score DESC, check_count DESC, created_at ASC);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_eval_scenario ON evaluations(scenario_no);"
        )
        conn.commit()


def classify_score(total: float) -> str:
    if total >= 85:
        return "Xuất sắc"
    if total >= 70:
        return "Đạt"
    return "Cần luyện lại"


def _parse_score(val: Any, max_val: float, label: str) -> float:
    try:
        num = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Điểm {label} không hợp lệ.") from exc
    if num < 0 or num > max_val:
        raise ValueError(f"Điểm {label} phải nằm trong khoảng 0 đến {int(max_val)}.")
    return round(num, 2)


def create_evaluation(payload: dict[str, Any]) -> dict[str, Any]:
    department = str(payload.get("department", "")).strip()
    eval_date = str(payload.get("eval_date", "")).strip()
    evaluator_name = str(payload.get("evaluator_name", "")).strip()
    group_rep_name = str(payload.get("group_rep_name", "")).strip()

    if not department:
        raise ValueError("Vui lòng nhập Nhóm / Khoa phòng.")
    if not eval_date:
        raise ValueError("Vui lòng chọn Ngày đánh giá.")
    if not evaluator_name:
        raise ValueError("Vui lòng nhập Họ và tên người chấm.")

    try:
        scenario_no = int(payload.get("scenario_no", 0))
    except (TypeError, ValueError) as exc:
        raise ValueError("Vui lòng chọn Tình huống số (1–5).") from exc
    if scenario_no < 1 or scenario_no > 5:
        raise ValueError("Tình huống số phải từ 1 đến 5.")

    s1 = _parse_score(payload.get("step1_score"), 15.0, "Bước 1")
    s2 = _parse_score(payload.get("step2_score"), 15.0, "Bước 2")
    s3 = _parse_score(payload.get("step3_score"), 30.0, "Bước 3")
    s4 = _parse_score(payload.get("step4_score"), 20.0, "Bước 4")
    s5 = _parse_score(payload.get("step5_score"), 20.0, "Bước 5")

    total = round(s1 + s2 + s3 + s4 + s5, 2)
    classification = classify_score(total)

    c_phone = 1 if payload.get("check_no_phone") else 0
    c_demeanor = 1 if payload.get("check_demeanor") else 0
    c_trap = 1 if payload.get("check_trap_handling") else 0
    c_blame = 1 if payload.get("check_no_blame") else 0
    check_count = c_phone + c_demeanor + c_trap + c_blame

    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO evaluations (
                created_at, department, eval_date, scenario_no, evaluator_name, group_rep_name,
                step1_score, step1_note, step2_score, step2_note,
                step3_score, step3_note, step4_score, step4_note,
                step5_score, step5_note, total_score, classification,
                check_no_phone, check_demeanor, check_trap_handling, check_no_blame, check_count,
                strengths, improvements
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                created_at,
                department,
                eval_date,
                scenario_no,
                evaluator_name,
                group_rep_name,
                s1,
                str(payload.get("step1_note", "")).strip(),
                s2,
                str(payload.get("step2_note", "")).strip(),
                s3,
                str(payload.get("step3_note", "")).strip(),
                s4,
                str(payload.get("step4_note", "")).strip(),
                s5,
                str(payload.get("step5_note", "")).strip(),
                total,
                classification,
                c_phone,
                c_demeanor,
                c_trap,
                c_blame,
                check_count,
                str(payload.get("strengths", "")).strip(),
                str(payload.get("improvements", "")).strip(),
            ),
        )
        conn.commit()
        new_id = cur.lastrowid

    return {
        "id": new_id,
        "created_at": created_at,
        "total_score": total,
        "classification": classification,
        "check_count": check_count,
    }


def list_evaluations(
    scenario_no: int | None = None,
    department: str | None = None,
    search: str | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if scenario_no is not None and 1 <= scenario_no <= 5:
        clauses.append("scenario_no = ?")
        params.append(scenario_no)
    if department:
        clauses.append("LOWER(department) LIKE ?")
        params.append(f"%{department.strip().lower()}%")
    if search:
        q = f"%{search.strip().lower()}%"
        clauses.append("(LOWER(evaluator_name) LIKE ? OR LOWER(department) LIKE ? OR LOWER(group_rep_name) LIKE ?)")
        params.extend([q, q, q])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT * FROM evaluations
        {where_sql}
        ORDER BY total_score DESC, check_count DESC, created_at ASC, id ASC
    """

    with get_connection() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    # Standard competition ranking (1, 1, 3...) by (total_score, check_count)
    prev_key: tuple[float, int] | None = None
    current_rank = 0
    for idx, row in enumerate(rows, start=1):
        key = (float(row["total_score"]), int(row["check_count"]))
        if key != prev_key:
            current_rank = idx
            prev_key = key
        row["rank"] = current_rank

    return rows


def list_scenario_rankings(
    department: str | None = None,
    search: str | None = None,
) -> list[dict[str, Any]]:
    """Aggregate evaluations by scenario_no using arithmetic mean of all evaluators."""
    clauses: list[str] = []
    params: list[Any] = []

    if department:
        clauses.append("LOWER(department) LIKE ?")
        params.append(f"%{department.strip().lower()}%")
    if search:
        q = f"%{search.strip().lower()}%"
        clauses.append("(LOWER(evaluator_name) LIKE ? OR LOWER(department) LIKE ? OR LOWER(group_rep_name) LIKE ?)")
        params.extend([q, q, q])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT
            scenario_no,
            COUNT(*) AS evaluator_count,
            ROUND(AVG(step1_score), 2) AS avg_step1,
            ROUND(AVG(step2_score), 2) AS avg_step2,
            ROUND(AVG(step3_score), 2) AS avg_step3,
            ROUND(AVG(step4_score), 2) AS avg_step4,
            ROUND(AVG(step5_score), 2) AS avg_step5,
            ROUND(AVG(total_score), 2) AS avg_total_score,
            ROUND(AVG(check_count), 2) AS avg_check_count,
            GROUP_CONCAT(evaluator_name, ', ') AS evaluators
        FROM evaluations
        {where_sql}
        GROUP BY scenario_no
        ORDER BY avg_total_score DESC, avg_check_count DESC, scenario_no ASC
    """

    with get_connection() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    prev_key: tuple[float, float] | None = None
    current_rank = 0
    for idx, row in enumerate(rows, start=1):
        avg_total = float(row["avg_total_score"] or 0.0)
        avg_checks = float(row["avg_check_count"] or 0.0)
        key = (avg_total, avg_checks)
        if key != prev_key:
            current_rank = idx
            prev_key = key
        row["rank"] = current_rank
        row["classification"] = classify_score(avg_total)

    return rows


def delete_evaluation(eval_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM evaluations WHERE id = ?", (eval_id,))
        conn.commit()
        return cur.rowcount > 0


def clear_all_evaluations() -> int:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM evaluations")
        conn.commit()
        return cur.rowcount
