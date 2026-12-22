"""Multi-threaded HTTP server for LAN & Cloud deployment (zero external dependencies)."""

from __future__ import annotations

import io
import json
import mimetypes
import os
import socket
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import qrcode
import qrcode.image.svg

from database import (
    DB_PATH,
    clear_all_evaluations,
    create_evaluation,
    delete_evaluation,
    init_db,
    list_evaluations,
    list_scenario_rankings,
)
from exporter import build_csv_bytes, build_xlsx_bytes

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")


def get_lan_ip() -> str:
    """Detect the primary LAN IPv4 address of this machine."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        hostname_ip = socket.gethostbyname(socket.gethostname())
        if hostname_ip and not hostname_ip.startswith("127."):
            return hostname_ip
    except OSError:
        pass
    return "127.0.0.1"


class ScoringHandler(BaseHTTPRequestHandler):
    server_version = "BVPD-Scoring/1.0"

    def log_message(self, format: str, *args: object) -> None:
        # Clean concise console log
        sys.stdout.write(f"[{self.log_date_time_string()}] {self.address_string()} - {format % args}\n")

    def _send_json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(
        self,
        status: int,
        data: bytes,
        content_type: str,
        filename: str | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def _serve_file(self, rel_path: str) -> None:
        safe_path = os.path.normpath(os.path.join(STATIC_DIR, rel_path.lstrip("/")))
        if not safe_path.startswith(STATIC_DIR) or not os.path.isfile(safe_path):
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        ctype, _ = mimetypes.guess_type(safe_path)
        if not ctype:
            ctype = "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype = f"{ctype}; charset=utf-8"
        with open(safe_path, "rb") as f:
            data = f.read()
        self._send_bytes(HTTPStatus.OK, data, ctype)

    def _parse_filters(self, query: dict[str, list[str]]) -> tuple[int | None, str | None, str | None]:
        raw_sc = (query.get("scenario") or [""])[0].strip()
        scenario_no = int(raw_sc) if raw_sc.isdigit() and 1 <= int(raw_sc) <= 5 else None
        department = (query.get("department") or [""])[0].strip() or None
        search = (query.get("q") or [""])[0].strip() or None
        return scenario_no, department, search

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            return self._serve_file("index.html")
        if path == "/admin" or path == "/admin.html":
            return self._serve_file("admin.html")
        if path.startswith("/static/"):
            return self._serve_file(path[len("/static/"):])

        if path == "/api/info":
            port = self.server.server_port
            lan_ip = get_lan_ip()
            host_header = self.headers.get("Host", "")
            # If accessed via domain/reverse proxy (e.g. Render/Railway), prefer origin
            if host_header and not host_header.startswith(("127.0.0.1", "localhost")):
                scheme = "https" if self.headers.get("X-Forwarded-Proto") == "https" else "http"
                base_url = f"{scheme}://{host_header}"
            else:
                base_url = f"http://{lan_ip}:{port}"
            items = list_evaluations()
            return self._send_json(
                HTTPStatus.OK,
                {
                    "lan_ip": lan_ip,
                    "port": port,
                    "base_url": base_url,
                    "total_count": len(items),
                },
            )

        if path == "/api/evaluations":
            scenario_no, department, search = self._parse_filters(query)
            items = list_evaluations(scenario_no=scenario_no, department=department, search=search)
            summary_rankings = list_scenario_rankings(department=department, search=search)
            total = len(items)
            avg_score = round(sum(float(x["total_score"]) for x in items) / total, 1) if total else 0.0
            excellent = sum(1 for x in items if x["classification"] == "Xuất sắc")
            passed = sum(1 for x in items if x["classification"] == "Đạt")
            retry = sum(1 for x in items if x["classification"] == "Cần luyện lại")
            return self._send_json(
                HTTPStatus.OK,
                {
                    "items": items,
                    "summary_rankings": summary_rankings,
                    "stats": {
                        "total": total,
                        "avg_score": avg_score,
                        "excellent": excellent,
                        "passed": passed,
                        "retry": retry,
                    },
                },
            )

        if path == "/api/export":
            scenario_no, department, search = self._parse_filters(query)
            report_type = (query.get("type") or ["summary"])[0]
            fmt = (query.get("format") or ["xlsx"])[0].lower()
            if report_type == "detail":
                rows = list_evaluations(scenario_no=scenario_no, department=department, search=search)
                prefix = "bao-cao-chi-tiet"
            else:
                rows = list_scenario_rankings(department=department, search=search)
                if scenario_no is not None:
                    rows = [r for r in rows if r["scenario_no"] == scenario_no]
                prefix = "bao-cao-tong-hop-xep-hang"

            if fmt == "csv":
                data = build_csv_bytes(rows, report_type=report_type)
                return self._send_bytes(
                    HTTPStatus.OK,
                    data,
                    "text/csv; charset=utf-8",
                    filename=f"{prefix}.csv",
                )
            data = build_xlsx_bytes(rows, report_type=report_type)
            return self._send_bytes(
                HTTPStatus.OK,
                data,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                filename=f"{prefix}.xlsx",
            )

        if path == "/api/qr.svg":
            target_url = (query.get("url") or [""])[0].strip()
            if not target_url:
                port = self.server.server_port
                target_url = f"http://{get_lan_ip()}:{port}/"
            img = qrcode.make(target_url, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
            buf = io.BytesIO()
            img.save(buf)
            download = (query.get("download") or ["0"])[0] == "1"
            return self._send_bytes(
                HTTPStatus.OK,
                buf.getvalue(),
                "image/svg+xml; charset=utf-8",
                filename="qr-cham-diem.svg" if download else None,
            )

        if path == "/api/backup-db":
            if not os.path.isfile(DB_PATH):
                return self._send_json(HTTPStatus.NOT_FOUND, {"error": "Chưa có file database."})
            with open(DB_PATH, "rb") as f:
                data = f.read()
            return self._send_bytes(
                HTTPStatus.OK,
                data,
                "application/octet-stream",
                filename="cham_diem.db",
            )

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/evaluations":
            return self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Dữ liệu JSON không hợp lệ."})

        try:
            created = create_evaluation(payload)
        except ValueError as err:
            return self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(err)})

        return self._send_json(HTTPStatus.CREATED, {"ok": True, "data": created})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/evaluations":
            deleted = clear_all_evaluations()
            return self._send_json(HTTPStatus.OK, {"ok": True, "deleted": deleted})

        if parsed.path.startswith("/api/evaluations/"):
            raw_id = parsed.path.split("/")[-1]
            if not raw_id.isdigit():
                return self._send_json(HTTPStatus.BAD_REQUEST, {"error": "ID không hợp lệ."})
            ok = delete_evaluation(int(raw_id))
            if not ok:
                return self._send_json(HTTPStatus.NOT_FOUND, {"error": "Không tìm thấy phiếu."})
            return self._send_json(HTTPStatus.OK, {"ok": True})

        return self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})


def main() -> None:
    init_db()
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    lan_ip = get_lan_ip()

    httpd = ThreadingHTTPServer((host, port), ScoringHandler)
    print("=" * 60)
    print("  APP CHAM DIEM THUC HANH SAM VAI - BVDK PHU DIEN")
    print("=" * 60)
    print(f"  * Form cham diem (Dien thoai): http://{lan_ip}:{port}/")
    print(f"  * Trang Quan tri & Ma QR:      http://localhost:{port}/admin")
    print(f"  * File Database SQLite:        {DB_PATH}")
    print("=" * 60)
    print("  Nhan Ctrl+C de dung server.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nDang dung server...")
        httpd.server_close()


if __name__ == "__main__":
    main()
