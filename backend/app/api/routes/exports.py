import csv
import io
from datetime import datetime, timezone
from html import escape
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.identity import User
from app.services.weekly_digest import build_weekly_rows

router = APIRouter(prefix="/exports", tags=["business exports"])


def _safe_cell(value):
    if value is None:
        return ""
    text = str(value).replace("\x00", "")
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _rows_or_404(business_id: UUID, user: User, db: Session):
    result = build_weekly_rows(business_id, user, db)
    if result is None:
        raise HTTPException(status_code=404, detail="Business profile not found")
    return result


@router.get("/businesses/{business_id}/weekly.csv")
def export_weekly_digest_csv(
    business_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    since, now, rows = _rows_or_404(business_id, user, db)
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerow(["BMS — недельный дайджест", "Период", since.date().isoformat(), now.date().isoformat()])
    for row in rows:
        writer.writerow([_safe_cell(cell) for cell in row])
    content = "\ufeff" + output.getvalue()
    filename = "bms-weekly-digest-" + now.date().isoformat() + ".csv"
    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="' + filename + '"'},
    )


@router.get("/businesses/{business_id}/weekly.xlsx")
def export_weekly_digest_xlsx(
    business_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    since, now, rows = _rows_or_404(business_id, user, db)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Недельный дайджест"
    sheet.append(["BMS — недельный дайджест"])
    sheet.append(["Период", since.date().isoformat(), "—", now.date().isoformat()])
    sheet.append([])
    for row in rows:
        sheet.append([_safe_cell(value) for value in row])
    sheet.freeze_panes = "A4"
    sheet.auto_filter.ref = "A4:G" + str(sheet.max_row)
    for cell in sheet[4]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="252535")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    widths = [24, 24, 48, 24, 38, 70, 52]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[chr(64 + index)].width = width
    for row in sheet.iter_rows(min_row=5):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    output = io.BytesIO()
    workbook.save(output)
    filename = "bms-weekly-digest-" + now.date().isoformat() + ".xlsx"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="' + filename + '"'},
    )


@router.get("/businesses/{business_id}/weekly.pdf")
def export_weekly_digest_pdf(
    business_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    since, now, rows = _rows_or_404(business_id, user, db)
    font_regular = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    font_bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    try:
        pdfmetrics.registerFont(TTFont("BMSDejaVu", font_regular))
        pdfmetrics.registerFont(TTFont("BMSDejaVu-Bold", font_bold))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="PDF-шрифт недоступен на сервере") from exc

    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=landscape(A4),
        rightMargin=24, leftMargin=24, topMargin=24, bottomMargin=24,
        title="BMS — недельный дайджест",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "BMSTitle", parent=styles["Title"], fontName="BMSDejaVu-Bold",
        fontSize=16, leading=20, textColor=colors.HexColor("#20202B"), spaceAfter=8,
    )
    small_style = ParagraphStyle(
        "BMSSmall", parent=styles["Normal"], fontName="BMSDejaVu",
        fontSize=7, leading=9, wordWrap="CJK",
    )
    header_style = ParagraphStyle(
        "BMSHeader", parent=small_style, fontName="BMSDejaVu-Bold",
        textColor=colors.white,
    )
    story = [
        Paragraph("BMS — недельный дайджест", title_style),
        Paragraph("Период: " + since.date().isoformat() + " — " + now.date().isoformat(), small_style),
        Spacer(1, 12),
    ]
    table_data = []
    for row_index, row in enumerate(rows):
        style = header_style if row_index == 0 else small_style
        table_data.append([Paragraph(escape(_safe_cell(value)), style) for value in row])
    table = Table(
        table_data,
        colWidths=[72, 72, 130, 72, 105, 190, 100],
        repeatRows=1,
        hAlign="LEFT",
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#29293A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D7D7DE")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F4F7")]),
    ]))
    story.append(table)
    document.build(story)
    filename = "bms-weekly-digest-" + now.date().isoformat() + ".pdf"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="' + filename + '"'},
    )
