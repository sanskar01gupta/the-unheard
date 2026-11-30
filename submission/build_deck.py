"""Build the text-based pitch deck PDF from pitch-deck-content.md.

Run with the project venv:
    .venv\\Scripts\\python.exe submission\\build_deck.py

This script is only a build tool. The web app does not depend on it.
"""

from __future__ import annotations

import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "pitch-deck-content.md"
OUTPUT = HERE / "The-Unheard-Pitch-Deck.pdf"

PAGE_W, PAGE_H = landscape(A4)
MARGIN = 46
CONTENT_W = PAGE_W - 2 * MARGIN

NAVY = colors.HexColor("#111A2B")
ACCENT = colors.HexColor("#5F7FE8")
MUTED = colors.HexColor("#64708A")
LIGHT = colors.HexColor("#EEF2FB")
RULE = colors.HexColor("#D8DEEB")

BODY_FONT = "Helvetica"
BOLD_FONT = "Helvetica-Bold"


def wrap(text: str, font: str, size: float, width: float) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = word if not current else f"{current} {word}"
        if pdfmetrics.stringWidth(trial, font, size) <= width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def is_label(line: str) -> bool:
    if len(line) > 46 or line.startswith(("-", "|")):
        return False
    if re.match(r"^\d+\.", line):
        return False
    return not line.endswith((".", "!", "?", ":", ",", ";"))


def parse_slides() -> list[tuple[str, list[str]]]:
    text = SOURCE.read_text(encoding="utf-8")
    parts = re.split(r"^## Slide \d+ - ", text, flags=re.MULTILINE)[1:]
    slides = []
    for part in parts:
        lines = [line.strip() for line in part.strip().splitlines()]
        title = lines.pop(0).strip()
        body = [line for line in lines if line]
        slides.append((title, body))
    return slides


def draw_cover(c: canvas.Canvas, body: list[str]) -> None:
    c.setFillColor(NAVY)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)

    c.setFillColor(ACCENT)
    c.rect(MARGIN, PAGE_H - 118, 68, 5, fill=1, stroke=0)

    c.setFillColor(colors.white)
    c.setFont(BOLD_FONT, 42)
    c.drawString(MARGIN, PAGE_H - 190, "THE UNHEARD")

    c.setFont(BODY_FONT, 19)
    c.drawString(MARGIN, PAGE_H - 236, "A private, voice-first listening companion.")

    c.setFillColor(colors.HexColor("#A9B6D4"))
    c.setFont(BODY_FONT, 14)
    quote = next((line for line in body if line.startswith('"')), "")
    for i, line in enumerate(wrap(quote, BODY_FONT, 14, CONTENT_W - 80)):
        c.drawString(MARGIN, PAGE_H - 292 - i * 22, line)

    c.setStrokeColor(colors.HexColor("#35425F"))
    c.setLineWidth(0.8)
    c.line(MARGIN, 118, PAGE_W - MARGIN, 118)

    c.setFillColor(colors.HexColor("#8492AF"))
    c.setFont(BODY_FONT, 11)
    c.drawString(MARGIN, 88, "Wispr Flow x Scaler - Build for Bharat, Round 2")
    c.drawRightString(PAGE_W - MARGIN, 88, "Prototype by sanskar01gupta")


def draw_table(c: canvas.Canvas, rows: list[list[str]], y: float) -> float:
    widths = [130, 178, CONTENT_W - 130 - 178]
    header = rows[0]
    data = rows[2:] if len(rows) > 1 and set(rows[1][0].replace(" ", "")) <= set("-:") else rows[1:]

    prepared = []
    for row in data:
        cells = []
        for i, value in enumerate(row[:3]):
            cells.append(wrap(value, BODY_FONT, 9.5, widths[i] - 16))
        prepared.append(cells)

    def row_height(cells: list[list[str]]) -> float:
        return max(20, max(len(cell) for cell in cells) * 13 + 10)

    total = sum(row_height(cells) for cells in prepared) + 26
    if y - total < MARGIN + 30:
        total = y - MARGIN - 30

    x = MARGIN
    c.setFillColor(NAVY)
    c.rect(x, y - 26, CONTENT_W, 26, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont(BOLD_FONT, 10)
    cx = x + 8
    for i, name in enumerate(header[:3]):
        c.drawString(cx, y - 17, name)
        cx += widths[i]

    y -= 26
    for index, cells in enumerate(prepared):
        h = row_height(cells)
        if y - h < MARGIN + 24:
            break
        c.setFillColor(LIGHT if index % 2 == 0 else colors.white)
        c.rect(x, y - h, CONTENT_W, h, fill=1, stroke=0)
        c.setStrokeColor(RULE)
        c.setLineWidth(0.4)
        c.line(x, y - h, x + CONTENT_W, y - h)

        cx = x + 8
        for i, lines in enumerate(cells):
            c.setFillColor(NAVY)
            c.setFont(BODY_FONT, 9.5)
            for j, line in enumerate(lines):
                c.drawString(cx, y - 15 - j * 13, line)
            cx += widths[i]
        y -= h
    return y - 10


def draw_slide(c: canvas.Canvas, number: int, title: str, body: list[str]) -> None:
    c.setFillColor(colors.white)
    c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)

    c.setFillColor(NAVY)
    c.rect(MARGIN, PAGE_H - 92, 5, 34, fill=1, stroke=0)
    c.setFont(BOLD_FONT, 25)
    c.drawString(MARGIN + 18, PAGE_H - 88, title)

    c.setStrokeColor(RULE)
    c.setLineWidth(0.8)
    c.line(MARGIN, PAGE_H - 110, PAGE_W - MARGIN, PAGE_H - 110)

    y = PAGE_H - 140
    table_rows = []
    for line in body:
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            table_rows.append(cells)
            continue

        if table_rows:
            y = draw_table(c, table_rows, y)
            table_rows = []

        if y < MARGIN + 40:
            break

        if line.startswith("- ") or re.match(r"^\d+\.", line):
            content = re.sub(r"^- ", "", line)
            lines = wrap(content, BODY_FONT, 12, CONTENT_W - 30)
            c.setFillColor(ACCENT)
            c.circle(MARGIN + 5, y - 4, 2.6, fill=1, stroke=0)
            c.setFillColor(NAVY)
            c.setFont(BODY_FONT, 12)
            for text_line in lines:
                c.drawString(MARGIN + 18, y - 8, text_line)
                y -= 17
            y -= 5
        elif is_label(line):
            c.setFillColor(ACCENT)
            c.setFont(BOLD_FONT, 12)
            c.drawString(MARGIN, y - 10, line)
            y -= 25
        else:
            lines = wrap(line, BODY_FONT, 12, CONTENT_W)
            c.setFillColor(NAVY)
            c.setFont(BODY_FONT, 12)
            for text_line in lines:
                c.drawString(MARGIN, y - 10, text_line)
                y -= 17
            y -= 7

    if table_rows:
        draw_table(c, table_rows, y)

    c.setStrokeColor(RULE)
    c.line(MARGIN, 62, PAGE_W - MARGIN, 62)
    c.setFillColor(MUTED)
    c.setFont(BODY_FONT, 9)
    c.drawString(MARGIN, 42, "THE UNHEARD | Round 2 prototype")
    c.drawRightString(PAGE_W - MARGIN, 42, f"{number} / 8")


def main() -> None:
    slides = parse_slides()
    c = canvas.Canvas(str(OUTPUT), pagesize=landscape(A4))
    c.setTitle("The Unheard - Pitch Deck")
    c.setAuthor("sanskar01gupta")
    c.setSubject("Build for Bharat Round 2 pitch deck")

    for index, (title, body) in enumerate(slides, start=1):
        if index == 1:
            draw_cover(c, body)
        else:
            draw_slide(c, index, title, body)
        c.showPage()

    c.save()
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size} bytes, {len(slides)} slides)")


if __name__ == "__main__":
    main()
