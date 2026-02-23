#!/usr/bin/env python3
"""Overlay Fitbit sleep bands, bed/wake arrows, and dates on suiminhyou PDF."""

from __future__ import annotations

import argparse
import calendar
import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from io import BytesIO
from pathlib import Path
from typing import Dict, List, Tuple

from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.pdfgen import canvas


# Template tuning values measured from /Users/kumamoto/Downloads/suiminhyou.pdf thumbnail.
# Coordinates are in source-image pixels (3000 x 2121) for easier visual tuning.
IMG_W = 3000
IMG_H = 2121

HOUR_X0_PX = 348      # Left edge of 0:00
HOUR_X1_PX = 2364     # Right edge of 24:00 (next midnight)
ROW_TOP_PX = 430      # First row (月) top boundary
ROW_BOTTOM_PX = 1632  # Last row (日) bottom boundary
ROW_COUNT = 14

DATE_TEXT_X_PX = 244
DATE_TEXT_DY_PX = 49

BAND_TOP_IN_ROW_PX = 62
BAND_HEIGHT_PX = 16

BED_ARROW_TOP_IN_ROW_PX = 18
WAKE_ARROW_BOTTOM_IN_ROW_PX = 80
ARROW_HEAD_W_PX = 7
ARROW_HEAD_H_PX = 8

BAND_COLOR = colors.Color(0.36, 0.56, 0.78, alpha=0.60)
ARROW_COLOR = colors.Color(0.20, 0.40, 0.64, alpha=0.95)
TEXT_COLOR = colors.Color(0.15, 0.35, 0.60, alpha=1.00)


@dataclass(frozen=True)
class Session:
    log_id: int
    start: datetime
    end: datetime
    is_main: bool


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--template-pdf",
        type=Path,
        default=Path("/Users/kumamoto/Downloads/suiminhyou.pdf"),
        help="Base PDF template path",
    )
    p.add_argument(
        "--takeout-dir",
        type=Path,
        default=Path("Takeout"),
        help="Takeout root directory",
    )
    p.add_argument(
        "--start-date",
        type=str,
        default=None,
        help="Row-1 date (YYYY-MM-DD). Should be Monday for this template.",
    )
    p.add_argument("--days", type=int, default=14, help="Number of rows to fill")
    p.add_argument(
        "--batch-months",
        type=int,
        default=0,
        help="If >0, generate sheets every --days over the past N months ending at latest data week.",
    )
    p.add_argument(
        "--batch-output-dir",
        type=Path,
        default=None,
        help="Output directory for batch mode (default: output dir of --output-pdf).",
    )
    p.add_argument(
        "--output-pdf",
        type=Path,
        default=Path("output/suiminhyou_filled.pdf"),
        help="Output PDF path",
    )
    p.add_argument(
        "--debug-boxes",
        action="store_true",
        help="Draw row/hour guides for calibration",
    )
    return p.parse_args()


def parse_iso_local(dt_str: str) -> datetime:
    dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        # Keep wall clock values; the sheet is local-time based.
        dt = dt.replace(tzinfo=None)
    return dt


def load_sessions(takeout_dir: Path) -> List[Session]:
    glob_path = takeout_dir / "Fitbit" / "Global Export Data"
    files = sorted(glob_path.glob("sleep-*.json"))
    if not files:
        raise FileNotFoundError(f"No sleep-*.json found in {glob_path}")

    dedup: Dict[Tuple[int, str, str], Session] = {}

    for fp in files:
        with fp.open("r", encoding="utf-8") as f:
            rows = json.load(f)

        for r in rows:
            try:
                log_id = int(r["logId"])
                start = parse_iso_local(r["startTime"])
                end = parse_iso_local(r["endTime"])
            except (KeyError, ValueError):
                continue

            if end <= start:
                end = end + timedelta(days=1)

            sess = Session(log_id=log_id, start=start, end=end, is_main=bool(r.get("mainSleep", False)))
            key = (log_id, r.get("startTime", ""), r.get("endTime", ""))
            dedup[key] = sess

    out = sorted(dedup.values(), key=lambda s: (s.start, s.end))
    if not out:
        raise ValueError("No valid sleep sessions found in sleep-*.json")
    return out


def default_start_date(sessions: List[Session], days: int) -> date:
    latest = max(s.end.date() for s in sessions)
    # 2-week sheet with weekday labels (Mon-Sun x2): place latest date in week2.
    return latest - timedelta(days=latest.weekday() + 7)


def shift_months(d: date, months: int) -> date:
    total = d.year * 12 + (d.month - 1) + months
    new_year = total // 12
    new_month = total % 12 + 1
    day = min(d.day, calendar.monthrange(new_year, new_month)[1])
    return date(new_year, new_month, day)


def align_to_monday(d: date) -> date:
    """Return Monday of the same week as d."""
    return d - timedelta(days=d.weekday())


def to_pt_x(px: float, page_w: float) -> float:
    return px * page_w / IMG_W


def to_pt_y(px_top: float, page_h: float) -> float:
    return page_h - (px_top * page_h / IMG_H)


def draw_rect_top(c: canvas.Canvas, x_px: float, y_px_top: float, w_px: float, h_px: float, page_w: float, page_h: float) -> None:
    x = to_pt_x(x_px, page_w)
    y = to_pt_y(y_px_top + h_px, page_h)
    w = to_pt_x(w_px, page_w)
    h = h_px * page_h / IMG_H
    c.rect(x, y, w, h, stroke=0, fill=1)


def draw_down_arrow(c: canvas.Canvas, x_px: float, y_top_px: float, y_tip_px: float, page_w: float, page_h: float) -> None:
    x = to_pt_x(x_px, page_w)
    y1 = to_pt_y(y_top_px, page_h)
    y2 = to_pt_y(y_tip_px, page_h)
    c.line(x, y1, x, y2)

    hw = to_pt_x(ARROW_HEAD_W_PX, page_w)
    hh = ARROW_HEAD_H_PX * page_h / IMG_H
    c.triangle = c.beginPath()
    c.triangle.moveTo(x - hw, y2 + hh)
    c.triangle.lineTo(x + hw, y2 + hh)
    c.triangle.lineTo(x, y2)
    c.triangle.close()
    c.drawPath(c.triangle, stroke=0, fill=1)


def draw_up_arrow(c: canvas.Canvas, x_px: float, y_bottom_px: float, y_tip_px: float, page_w: float, page_h: float) -> None:
    x = to_pt_x(x_px, page_w)
    y1 = to_pt_y(y_bottom_px, page_h)
    y2 = to_pt_y(y_tip_px, page_h)
    c.line(x, y1, x, y2)

    hw = to_pt_x(ARROW_HEAD_W_PX, page_w)
    hh = ARROW_HEAD_H_PX * page_h / IMG_H
    c.triangle = c.beginPath()
    c.triangle.moveTo(x - hw, y2 - hh)
    c.triangle.lineTo(x + hw, y2 - hh)
    c.triangle.lineTo(x, y2)
    c.triangle.close()
    c.drawPath(c.triangle, stroke=0, fill=1)


def render_sheet(
    template_pdf: Path,
    sessions: List[Session],
    start_day: date,
    days_count: int,
    output_pdf: Path,
    debug_boxes: bool,
) -> None:
    days = [start_day + timedelta(days=i) for i in range(days_count)]
    day_to_idx = {d: i for i, d in enumerate(days)}

    template_reader = PdfReader(str(template_pdf))
    template_page = template_reader.pages[0]
    page_w = float(template_page.mediabox.width)
    page_h = float(template_page.mediabox.height)

    row_h_px = (ROW_BOTTOM_PX - ROW_TOP_PX) / ROW_COUNT
    hour_w_px = HOUR_X1_PX - HOUR_X0_PX

    sessions_by_day: Dict[date, List[Tuple[float, float]]] = {d: [] for d in days}

    for s in sessions:
        day = s.start.date()
        end_day = s.end.date()
        while day <= end_day:
            if day in day_to_idx:
                day_start = datetime.combine(day, time.min)
                day_end = day_start + timedelta(days=1)
                seg_start = max(s.start, day_start)
                seg_end = min(s.end, day_end)
                if seg_end > seg_start:
                    h0 = (seg_start - day_start).total_seconds() / 3600.0
                    h1 = (seg_end - day_start).total_seconds() / 3600.0
                    sessions_by_day[day].append((h0, h1))
            day += timedelta(days=1)

    packet = BytesIO()
    c = canvas.Canvas(packet, pagesize=(page_w, page_h))

    c.setFillColor(TEXT_COLOR)
    c.setStrokeColor(TEXT_COLOR)
    c.setFont("Helvetica", 9)

    for i, d in enumerate(days):
        row_top = ROW_TOP_PX + i * row_h_px
        date_text = f"{d.month}/{d.day}"
        c.drawCentredString(
            to_pt_x(DATE_TEXT_X_PX, page_w),
            to_pt_y(row_top + DATE_TEXT_DY_PX, page_h),
            date_text,
        )

    c.setFillColor(BAND_COLOR)
    c.setStrokeColor(ARROW_COLOR)
    c.setLineWidth(1)

    for i, d in enumerate(days):
        row_top = ROW_TOP_PX + i * row_h_px
        band_top = row_top + BAND_TOP_IN_ROW_PX
        band_bottom = band_top + BAND_HEIGHT_PX

        segments = sorted(sessions_by_day[d], key=lambda x: x[0])
        for h0, h1 in segments:
            x0 = HOUR_X0_PX + hour_w_px * (h0 / 24.0)
            x1 = HOUR_X0_PX + hour_w_px * (h1 / 24.0)
            draw_rect_top(c, x0, band_top, x1 - x0, BAND_HEIGHT_PX, page_w, page_h)

            c.setFillColor(ARROW_COLOR)
            draw_down_arrow(c, x0, row_top + BED_ARROW_TOP_IN_ROW_PX, band_top, page_w, page_h)
            draw_up_arrow(c, x1, row_top + WAKE_ARROW_BOTTOM_IN_ROW_PX, band_bottom, page_w, page_h)
            c.setFillColor(BAND_COLOR)

    if debug_boxes:
        c.setStrokeColor(colors.red)
        c.setLineWidth(0.5)
        for i in range(ROW_COUNT + 1):
            y = ROW_TOP_PX + i * row_h_px
            c.line(to_pt_x(HOUR_X0_PX, page_w), to_pt_y(y, page_h), to_pt_x(HOUR_X1_PX, page_w), to_pt_y(y, page_h))
        for h in range(25):
            x = HOUR_X0_PX + hour_w_px * (h / 24.0)
            c.line(to_pt_x(x, page_w), to_pt_y(ROW_TOP_PX, page_h), to_pt_x(x, page_w), to_pt_y(ROW_BOTTOM_PX, page_h))

    c.save()
    packet.seek(0)

    overlay_page = PdfReader(packet).pages[0]
    out_page = template_reader.pages[0]
    out_page.merge_page(overlay_page)

    writer = PdfWriter()
    writer.add_page(out_page)

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    with output_pdf.open("wb") as f:
        writer.write(f)

    print(f"Wrote: {output_pdf}")
    print(f"Range: {days[0]} .. {days[-1]}")


def main() -> None:
    args = parse_args()

    sessions = load_sessions(args.takeout_dir)
    latest_default_start = default_start_date(sessions, args.days)

    if args.batch_months > 0:
        batch_output_dir = args.batch_output_dir if args.batch_output_dir else args.output_pdf.parent
        earliest = align_to_monday(shift_months(latest_default_start, -args.batch_months))

        starts: List[date] = []
        cur = earliest
        while cur <= latest_default_start:
            starts.append(cur)
            cur += timedelta(days=args.days)

        for start_day in starts:
            out = batch_output_dir / f"suiminhyou_{start_day.isoformat()}.pdf"
            render_sheet(
                template_pdf=args.template_pdf,
                sessions=sessions,
                start_day=start_day,
                days_count=args.days,
                output_pdf=out,
                debug_boxes=args.debug_boxes,
            )
        print(f"Batch done: {len(starts)} files in {batch_output_dir}")
        return

    start_day_raw = date.fromisoformat(args.start_date) if args.start_date else latest_default_start
    start_day = align_to_monday(start_day_raw)
    if start_day != start_day_raw:
        print(f"Adjusted start date to Monday: {start_day_raw} -> {start_day}")
    render_sheet(
        template_pdf=args.template_pdf,
        sessions=sessions,
        start_day=start_day,
        days_count=args.days,
        output_pdf=args.output_pdf,
        debug_boxes=args.debug_boxes,
    )


if __name__ == "__main__":
    main()
