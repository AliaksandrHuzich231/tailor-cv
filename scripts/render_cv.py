#!/usr/bin/env python3
"""Render a grounded CV supplied as UTF-8 JSON. No network or reference CV required."""
import argparse
from dataclasses import dataclass
from datetime import datetime
import re
from io import BytesIO
import json
from pathlib import Path
import unicodedata

from pypdf import PdfReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ASSETS = Path(__file__).resolve().parents[1] / "assets"
PAGE = (596, 842)
LEFT, RIGHT, BOTTOM = 48, 547, 783
NAVY, TEXT, SLATE, RED = "#173A55", "#263744", "#647586", "#C32B3B"
REG, BOLD, ITALIC = "Regular", "Bold", "Italic"


def clean(value):
    if not isinstance(value, str):
        raise ValueError(f"Expected a string, got {type(value).__name__}")
    value = value.replace("\u00ad", "").replace("\u200b", "").replace("‑", "-")
    return " ".join(unicodedata.normalize("NFC", value).split())


def pairs(items):
    for item in items:
        if not isinstance(item, list) or len(item) != 2 or not clean(item[1]):
            raise ValueError("Expected pairs of [label, nonempty text].")
        yield clean(item[0]).rstrip(": "), clean(item[1])


def run(text, face=REG, size=10.2, color=TEXT):
    return text, face, size, color


def wrap(runs, width):
    """Wrap words without discarding style, unsupported glyphs or overflow."""
    lines, row, used = [], [], 0
    for value, face, size, color in runs:
        chars = pdfmetrics.getFont(face).face.charWidths
        missing = {c for c in value if ord(c) not in chars}
        if missing:
            raise ValueError(f"Unsupported glyphs in {face}: {sorted(missing)}")
        for word in value.split():
            part = (" " if row else "") + word
            length = pdfmetrics.stringWidth(part, face, size)
            if used + length > width + .001:
                if row:
                    lines.append(row)
                row, used, part = [], 0, word
                length = pdfmetrics.stringWidth(part, face, size)
                if length > width + .001:
                    raise ValueError(f"Unbreakable text exceeds column width: {word[:32]}")
            if row and row[-1][1:] == (face, size, color):
                part = row.pop()[0] + part
            row.append(run(part, face, size, color))
            used += length
    if row:
        lines.append(row)
    if not lines:
        raise ValueError("Empty paragraph. Omit unused fields.")
    return lines


@dataclass
class Block:
    lines: list
    before: float
    leading: float
    kind: str
    bullet: float = 0


def blocks(data):
    labels = {"skills": "Skills & Competencies", "experience": "Professional Experience",
              "environment": "Environment", **data.get("labels", {})}
    groups = []

    def add(runs, before, leading=14.7, *, kind="text", bullet=0, join=False):
        if not join:
            groups.append([])
        groups[-1].append(Block(wrap(runs, RIGHT - (84 if bullet else LEFT)),
                                before, leading, kind, bullet))

    def section(key):
        add([run(clean(labels[key]), BOLD, 12.4, NAVY)], 31, 16, kind="section")

    def tagged(label, body):
        return [run(label + ":" if label else "", BOLD), run(body)]

    add([run(clean(data["name"]), BOLD, 22.5, NAVY)], 0, 27, kind="name")
    add([run(clean(data["title"]).upper(), BOLD, 10.5, RED)], 20.3, join=True)
    metadata = []
    for label, value in pairs(data.get("meta", [])):
        if metadata:
            metadata.append(run("|", REG, 9.3, SLATE))
        if label:
            metadata.append(run(label + ":", REG, 9.3, SLATE))
        metadata.append(run(value, BOLD, 9.3, SLATE))
    if metadata:
        add(metadata, 20.4, 13, join=True)
    add([run(clean(data["intro"]), REG, 10.3)], 25.7, 14.8, join=True)
    for i, body in enumerate(data.get("highlights", [])):
        add([run(clean(body), REG, 10.3)], 14.8 if i else 26.8, 14.8,
            bullet=66, join=(i == 0), kind="highlight")

    if data.get("skills"):
        section("skills")
        for i, (label, text) in enumerate(pairs(data["skills"])):
            add(tagged(label, text), 24.05 if i else 25.5, 14.1, join=(i == 0), kind="skill")

    if data.get("projects"):
        section("experience")
    for n, project in enumerate(data.get("projects", [])):
        heading = []
        if clean(project.get("name", "")):
            heading.append(run(clean(project["name"]), BOLD, 11.2, RED))
        if clean(project.get("role", "")):
            heading.append(run(("— " if heading else "") + clean(project["role"]), BOLD, 10.2, SLATE))
        add(heading, 36 if n else 31.4, 15, join=(n == 0), kind="project")
        if clean(project.get("dates", "")):
            add([run(clean(project["dates"]), REG, 9.3, SLATE)], 15.6, 13, join=True)
        if clean(project.get("description", "")):
            add([run(clean(project["description"]))], 18.7, join=True)
        for i, (label, body) in enumerate(pairs(project.get("bullets", []))):
            add(tagged(label, body), 18.7 if i else 19.7, bullet=69,
                join=(i == 0), kind="contribution")
        if clean(project.get("environment", "")):
            add([run(clean(labels["environment"]).rstrip(":") + ":", ITALIC, 9.5, SLATE),
                 run(clean(project["environment"]), REG, 9.5, SLATE)], 18, 13.1, join=True)
    return groups


def paginate(groups, spacing):
    """Choose legal breaks, favouring intact projects and a useful last page."""
    count = len(groups)
    best = {count: (0, [])}
    for start in range(count - 1, -1, -1):
        placed = []
        y = 69.4 if start == 0 else 57.8
        for end in range(start, count):
            for block in groups[end]:
                if placed:
                    y += block.before - max(0, block.before - 14.8) * (1 - spacing)
                placed.append((block, y))
                y += (len(block.lines) - 1) * block.leading
            if y > BOTTOM:
                break
            if end + 1 not in best:
                continue
            cost, rest = best[end + 1]
            penalty = 0
            if rest:
                next_kind = groups[end + 1][0].kind
                penalty = 0 if next_kind in ("project", "section") else 48
            empty = BOTTOM - y
            score = cost + 10000 + penalty + (empty / (44 if rest else 70)) ** 2
            if start not in best or score < best[start][0]:
                best[start] = (score, [placed.copy()] + rest)
    if 0 not in best:
        raise ValueError("A paragraph group exceeds the page. Shorten it or split its content.")
    return best[0][1]


def month_number(label):
    label = clean(label)
    for pattern in ("%m.%Y", "%b %Y", "%B %Y"):
        try:
            stamp = datetime.strptime(label, pattern)
        except ValueError:
            continue
        return stamp.year * 12 + stamp.month
    raise ValueError(f"Expected MM.YYYY, received {label!r}")


def validate_timeline(data):
    """Use inclusive month ranges in newest-first order for synthetic profiles."""
    if data.get("timeline") == "custom":
        return
    now = month_number(data.get("as_of", datetime.now().strftime("%m.%Y")))
    next_start = None
    months = 0
    for i, project in enumerate(data.get("projects", [])):
        period = clean(project.get("dates", ""))
        parts = re.split(r"\s*[–—-]\s*", period)
        if len(parts) != 2:
            raise ValueError(f"Project {i+1}: expected a monthly range, got {period!r}")
        start = month_number(parts[0])
        present = parts[1].casefold() == "present"
        if present and i:
            raise ValueError("Only the newest project can end in Present.")
        end = now if present else month_number(parts[1])
        if start > end or end > now:
            raise ValueError(f"Project {i+1}: reversed or future range {period!r}")
        if next_start is not None and end + 1 != next_start:
            raise ValueError(f"Projects {i} and {i+1}: end the older project one month before the newer one starts.")
        # For an ongoing project, do not count the incomplete current month.
        duration = end - start + (0 if present else 1)
        months += duration
        if not i and duration < 6:
            raise ValueError("The newest project must cover at least six months.")
        next_start = start
    if "experience_years" in data:
        value = str(data["experience_years"]).strip()
        match = re.fullmatch(r"([0-9]+)([+]?)", value)
        if not match:
            raise ValueError("Use a whole number or a whole number with + for experience_years.")
        target = 12 * int(match[1])
        if months < target or (not match[2] and months != target):
            raise ValueError(f"Expected {value} years of experience, found {months} complete months.")


def draw(data):
    validate_timeline(data)
    template = str(data.get("template", "classic")).lower()
    if template in ("2", "corporate", "innowise"):
        from corporate import render
        return render(data, ASSETS / "innowise")
    if template not in ("1", "classic"):
        raise ValueError("Unknown CV template")
    for face in (REG, BOLD, ITALIC):
        pdfmetrics.registerFont(TTFont(face, str(ASSETS / f"Roboto-{face}.ttf")))
    groups = blocks(data)
    pages = paginate(groups, 1)
    if len(pages) > 1:
        for factor in (.9, .8, .7):
            compact = paginate(groups, factor)
            if len(compact) < len(pages):
                pages = compact
                break
    stream = BytesIO()
    canvas = Canvas(stream, pagesize=PAGE, pageCompression=True)
    canvas.setTitle(clean(data["name"]) + " | " + clean(data["title"]))
    canvas.setAuthor(clean(data["name"]))
    expected = []

    def rule(x, top, color, weight):
        canvas.setLineWidth(weight)
        canvas.setStrokeColor(color)
        canvas.line(x, PAGE[1] - top, RIGHT, PAGE[1] - top)

    for number, page in enumerate(pages, 1):
        lines = []
        rule(27, 26.5 if number == 1 else 36.5, RED, .65)
        for idx, (block, y) in enumerate(page):
            if block.kind == "project" and idx and page[idx-1][0].kind != "section":
                rule(LEFT, y - 22, "#D7E0E8", .65)
            if block.bullet:
                canvas.setFont(REG, 10.2)
                canvas.setFillColor(TEXT)
                canvas.drawString(block.bullet, PAGE[1] - y, "●")
                lines.append("●")
            for line_index, line in enumerate(block.lines):
                baseline = y + block.leading * line_index
                x = 84 if block.bullet else LEFT
                txt = canvas.beginText(x, PAGE[1] - baseline)
                for text, face, size, color in line:
                    txt.setFillColor(color)
                    txt.setFont(face, size)
                    txt.textOut(text)
                    lines.append(text)
                if txt.getX() > RIGHT + .01 or baseline > BOTTOM:
                    raise ValueError("Text outside content area.")
                canvas.drawText(txt)
            if block.kind == "section":
                rule(LEFT, baseline + 9.4, "#D7E6E8", .7)
        canvas.setFillColor("#B7B7B7")
        canvas.setFont(REG, 9)
        canvas.drawRightString(564, PAGE[1] - 816.7, str(number))
        lines.append(str(number))
        expected.append("".join(lines))
        canvas.showPage()
    canvas.save()
    stream.seek(0)
    pdf = PdfReader(stream)
    if len(pdf.pages) != len(expected):
        raise ValueError("Page count mismatch.")
    for n, (page, wanted) in enumerate(zip(pdf.pages, expected), 1):
        if "".join(page.extract_text().split()) != "".join(wanted.split()):
            raise ValueError(f"Text extraction mismatch on page {n}.")
    return stream.getvalue(), len(pages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--preview-dir", type=Path)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".pdf" or args.input.resolve() == args.output.resolve():
        parser.error("Use a distinct PDF output path.")
    content, count = draw(json.loads(args.input.read_text(encoding="utf-8-sig")))
    if args.preview_dir:
        import pdfplumber
        args.preview_dir.mkdir(exist_ok=True, parents=True)
        with pdfplumber.open(BytesIO(content)) as pdf:
            for n, page in enumerate(pdf.pages, 1):
                page.to_image(resolution=112, antialias=True).save(args.preview_dir / f"page-{n:02}.png")
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_bytes(content)
    print(f"{count} page(s), embedded fonts and verified extractable text. {args.output}")


if __name__ == "__main__":
    main()
