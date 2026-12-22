"""Dependency-free CSV (UTF-8 BOM) and XLSX (Office Open XML) report exporter."""

from __future__ import annotations

import csv
import io
import zipfile
from typing import Any
from xml.sax.saxutils import escape

SUMMARY_HEADERS = [
    ("rank", "Thứ hạng"),
    ("scenario_no", "Tình huống số"),
    ("evaluator_count", "Số người chấm"),
    ("avg_step1", "TB Bước 1 (/15)"),
    ("avg_step2", "TB Bước 2 (/15)"),
    ("avg_step3", "TB Bước 3 (/30)"),
    ("avg_step4", "TB Bước 4 (/20)"),
    ("avg_step5", "TB Bước 5 (/20)"),
    ("avg_total_score", "Điểm TB chung cuộc (/100)"),
    ("avg_check_count", "Số tích TB (/4)"),
    ("classification", "Xếp loại chung cuộc"),
    ("evaluators", "Danh sách người chấm"),
]

DETAIL_HEADERS = [
    ("rank", "Thứ hạng"),
    ("evaluator_name", "Họ và tên người chấm"),
    ("department", "Nhóm / Khoa phòng"),
    ("eval_date", "Ngày đánh giá"),
    ("scenario_no", "Tình huống số"),
    ("group_rep_name", "Đại diện nhóm thực hành"),
    ("total_score", "Tổng điểm (/100)"),
    ("check_count", "Số tích kiểm tra nhanh (/4)"),
    ("classification", "Xếp loại"),
    ("step1_score", "Bước 1 (/15)"),
    ("step1_note", "Nhận xét Bước 1"),
    ("step2_score", "Bước 2 (/15)"),
    ("step2_note", "Nhận xét Bước 2"),
    ("step3_score", "Bước 3 (/30)"),
    ("step3_note", "Nhận xét Bước 3"),
    ("step4_score", "Bước 4 (/20)"),
    ("step4_note", "Nhận xét Bước 4"),
    ("step5_score", "Bước 5 (/20)"),
    ("step5_note", "Nhận xét Bước 5"),
    ("check_no_phone_label", "✓ Không dùng ĐT cá nhân"),
    ("check_demeanor_label", "✓ Tác phong, ánh mắt, nụ cười"),
    ("check_trap_handling_label", "✓ Xử lý khéo bẫy tình huống"),
    ("check_no_blame_label", "✓ Không đổ lỗi đồng nghiệp/khoa"),
    ("strengths", "Điểm mạnh cần phát huy"),
    ("improvements", "Điểm cần điều chỉnh"),
    ("created_at", "Thời gian nộp"),
]


def _prepare_rows(rows: list[dict[str, Any]], report_type: str) -> tuple[list[tuple[str, str]], list[dict[str, Any]]]:
    headers = DETAIL_HEADERS if report_type == "detail" else SUMMARY_HEADERS
    prepared: list[dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        item["check_no_phone_label"] = "Có" if r.get("check_no_phone") else "Không"
        item["check_demeanor_label"] = "Có" if r.get("check_demeanor") else "Không"
        item["check_trap_handling_label"] = "Có" if r.get("check_trap_handling") else "Không"
        item["check_no_blame_label"] = "Có" if r.get("check_no_blame") else "Không"
        prepared.append(item)
    return headers, prepared


def build_csv_bytes(rows: list[dict[str, Any]], report_type: str = "summary") -> bytes:
    headers, prepared = _prepare_rows(rows, report_type)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([title for _, title in headers])
    for r in prepared:
        writer.writerow([r.get(key, "") for key, _ in headers])
    # UTF-8 with BOM for seamless Vietnamese display in Excel
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _col_letter(idx: int) -> str:
    result = ""
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        result = chr(65 + rem) + result
    return result


def build_xlsx_bytes(rows: list[dict[str, Any]], report_type: str = "summary") -> bytes:
    headers, prepared = _prepare_rows(rows, report_type)
    sheet_name = "Bao cao chi tiet" if report_type == "detail" else "Bao cao tong hop"

    sheet_rows: list[list[Any]] = [[title for _, title in headers]]
    for r in prepared:
        sheet_rows.append([r.get(key, "") for key, _ in headers])

    row_xml_parts: list[str] = []
    for r_idx, row_vals in enumerate(sheet_rows, start=1):
        cells_xml: list[str] = []
        style_attr = ' s="1"' if r_idx == 1 else ""
        for c_idx, val in enumerate(row_vals, start=1):
            ref = f"{_col_letter(c_idx)}{r_idx}"
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                cells_xml.append(f'<c r="{ref}"{style_attr}><v>{val}</v></c>')
            else:
                text = escape(str(val if val is not None else ""))
                cells_xml.append(f'<c r="{ref}" t="inlineStr"{style_attr}><is><t>{text}</t></is></c>')
        row_xml_parts.append(f'<row r="{r_idx}">{"".join(cells_xml)}</row>')

    worksheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<sheetViews><sheetView workbookViewId=\"0\"/></sheetViews>"
        f'<sheetData>{"".join(row_xml_parts)}</sheetData>'
        "</worksheet>"
    )

    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2">'
        '<font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
        "</fonts>"
        '<fills count="3">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF0F766E"/></patternFill></fill>'
        "</fills>"
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
        "</cellXfs>"
        "</styleSheet>"
    )

    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{escape(sheet_name)}" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )

    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        "</Types>"
    )

    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )

    wb_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels_xml)
        zf.writestr("xl/styles.xml", styles_xml)
        zf.writestr("xl/worksheets/sheet1.xml", worksheet_xml)
    return out.getvalue()
