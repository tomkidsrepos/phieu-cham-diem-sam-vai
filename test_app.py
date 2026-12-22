"""Automated verification tests for the scoring app (DB concurrency, ranking, exports, HTTP endpoints)."""

import io
import json
import os
import tempfile
import threading
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer

# Point DB to a temporary file so real data/cham_diem.db stays clean
TMP_DIR = tempfile.mkdtemp()
os.environ["CHAM_DIEM_DB_PATH"] = os.path.join(TMP_DIR, "test_cham_diem.db")

import database  # noqa: E402
import exporter  # noqa: E402
import server  # noqa: E402


def make_payload(name: str, s1: float, s2: float, s3: float, s4: float, s5: float, checks: int, sc: int = 1):
    return {
        "department": "Khoa Nội",
        "eval_date": "2026-12-21",
        "scenario_no": sc,
        "evaluator_name": name,
        "group_rep_name": "Nhóm A",
        "step1_score": s1,
        "step1_note": "Tốt",
        "step2_score": s2,
        "step2_note": "",
        "step3_score": s3,
        "step3_note": "Rõ ràng",
        "step4_score": s4,
        "step4_note": "",
        "step5_score": s5,
        "step5_note": "",
        "check_no_phone": checks >= 1,
        "check_demeanor": checks >= 2,
        "check_trap_handling": checks >= 3,
        "check_no_blame": checks >= 4,
        "strengths": "Giao tiếp tốt",
        "improvements": "Cần nói chậm hơn",
    }


def run_tests():
    database.init_db()

    # 1. Test concurrent inserts (12 threads at once)
    payloads = [
        make_payload("Nguyễn Văn A", 15, 15, 30, 20, 20, 4, 1),  # 100đ, 4/4 -> Rank 1
        make_payload("Trần Thị B", 15, 15, 30, 20, 20, 4, 1),    # 100đ, 4/4 -> Rank 1
        make_payload("Lê Văn C", 15, 15, 30, 20, 20, 3, 1),      # 100đ, 3/4 -> Rank 3
        make_payload("Phạm Thị D", 14, 14, 28, 18, 18, 4, 2),    # 92đ, 4/4  -> Rank 4
        make_payload("Hoàng Văn E", 10, 10, 20, 10, 10, 2, 2),   # 60đ, 2/4  -> Rank 5
    ] + [make_payload(f"Giám khảo {i}", 12, 12, 24, 16, 16, 3, 3) for i in range(7)]

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(database.create_evaluation, payloads))
    assert len(results) == 12, f"Expected 12 results, got {len(results)}"

    # 2. Verify ranking logic
    ranked = database.list_evaluations()
    assert len(ranked) == 12
    assert ranked[0]["rank"] == 1 and ranked[0]["total_score"] == 100 and ranked[0]["check_count"] == 4
    assert ranked[1]["rank"] == 1 and ranked[1]["total_score"] == 100 and ranked[1]["check_count"] == 4
    assert ranked[2]["rank"] == 3 and ranked[2]["total_score"] == 100 and ranked[2]["check_count"] == 3
    assert ranked[3]["rank"] == 4 and ranked[3]["total_score"] == 92
    assert ranked[-1]["rank"] == 12 and ranked[-1]["classification"] == "Cần luyện lại"

    # 2b. Verify scenario-average summary ranking (e.g., 14 evaluators on scenario 3)
    for i in range(7):
        database.create_evaluation(make_payload(f"Extra {i}", 15, 15, 30, 20, 20, 4, 3))
    summary = database.list_scenario_rankings()
    sc3 = [s for s in summary if s["scenario_no"] == 3][0]
    assert sc3["evaluator_count"] == 14
    # 7 * 80 + 7 * 100 = 1260 / 14 = 90.0
    assert sc3["avg_total_score"] == 90.0, f"Expected 90.0, got {sc3['avg_total_score']}"
    assert sc3["avg_check_count"] == 3.5, f"Expected 3.5, got {sc3['avg_check_count']}"
    assert sc3["classification"] == "Xuất sắc"

    # 3. Verify XLSX & CSV export
    summary_xlsx = exporter.build_xlsx_bytes(summary, report_type="summary")
    with zipfile.ZipFile(io.BytesIO(summary_xlsx), "r") as zf:
        sheet_xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        assert "Điểm TB chung cuộc (/100)" in sheet_xml
        assert "Số tích TB (/4)" in sheet_xml
        assert "Số người chấm" in sheet_xml

    detail_xlsx = exporter.build_xlsx_bytes(ranked, report_type="detail")
    with zipfile.ZipFile(io.BytesIO(detail_xlsx), "r") as zf:
        sheet_xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        assert "Thứ hạng" in sheet_xml
        assert "Tổng điểm (/100)" in sheet_xml
        assert "Số tích kiểm tra nhanh (/4)" in sheet_xml

    csv_bytes = exporter.build_csv_bytes(summary, report_type="summary")
    assert csv_bytes.startswith(b"\xef\xbb\xbf")
    assert "Điểm TB chung cuộc (/100)" in csv_bytes.decode("utf-8")

    # 4. Verify live HTTP server endpoints
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.ScoringHandler)
    port = httpd.server_port
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"
        for path, expected_sub in [
            ("/", "PHIẾU CHẤM ĐIỂM THỰC HÀNH SẮM VAI"),
            ("/admin", "QUẢN TRỊ CHẤM ĐIỂM THỰC HÀNH SẮM VAI"),
            ("/api/qr.svg", "<svg"),
        ]:
            with urllib.request.urlopen(base + path) as resp:
                assert resp.status == 200
                text = resp.read().decode("utf-8")
                assert expected_sub in text, f"Missing {expected_sub} in {path}"

        # POST via HTTP
        req = urllib.request.Request(
            base + "/api/evaluations",
            data=json.dumps(make_payload("HTTP Tester", 15, 15, 25, 15, 15, 4, 4)).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 201
            body = json.loads(resp.read().decode("utf-8"))
            assert body["ok"] is True
            assert body["data"]["total_score"] == 85.0
            assert body["data"]["classification"] == "Xuất sắc"

        # Export XLSX via HTTP
        with urllib.request.urlopen(base + "/api/export?type=detail&format=xlsx") as resp:
            assert resp.status == 200
            data = resp.read()
            assert data[:2] == b"PK"  # Valid ZIP/XLSX signature
    finally:
        httpd.shutdown()
        httpd.server_close()

    print("ALL TESTS PASSED (12 concurrent inserts, ranking, XLSX/CSV, HTTP + QR SVG).")


if __name__ == "__main__":
    run_tests()
