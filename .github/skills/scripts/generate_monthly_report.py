import argparse
import sqlite3
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Mm, Pt


STATUSES = ("未対応", "対応中", "対応完了")
CATEGORIES = ("端末", "ネットワーク", "アカウント", "ソフトウェア", "その他")


def next_month(year: int, month: int) -> date:
    if month == 12:
        return date(year + 1, 1, 1)
    return date(year, month + 1, 1)


def read_counts(database: Path, first_day: date, last_day: date) -> tuple[int, dict[str, int], dict[str, int]]:
    uri = f"file:{database.resolve().as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        total = connection.execute(
            "SELECT COUNT(*) FROM tickets WHERE created_at >= ? AND created_at < ?",
            (first_day.isoformat(), last_day.isoformat()),
        ).fetchone()[0]

        status_rows = connection.execute(
            "SELECT status, COUNT(*) FROM tickets WHERE created_at >= ? AND created_at < ? GROUP BY status",
            (first_day.isoformat(), last_day.isoformat()),
        ).fetchall()
        category_rows = connection.execute(
            "SELECT category, COUNT(*) FROM tickets WHERE created_at >= ? AND created_at < ? GROUP BY category",
            (first_day.isoformat(), last_day.isoformat()),
        ).fetchall()

    statuses = {status: 0 for status in STATUSES}
    statuses.update({status: count for status, count in status_rows})

    categories = {category: 0 for category in CATEGORIES}
    categories.update({category: count for category, count in category_rows})
    return total, statuses, categories


def configure_document(document: Document) -> None:
    for section in document.sections:
        section.page_height = Mm(297)
        section.page_width = Mm(210)
        section.top_margin = Cm(1.5)
        section.bottom_margin = Cm(1.5)
        section.left_margin = Cm(1.5)
        section.right_margin = Cm(1.5)

    normal = document.styles["Normal"]
    normal.font.size = Pt(9)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(2)
    normal.paragraph_format.line_spacing = 1

    for style_name, size in (("Heading 1", 16), ("Heading 2", 11)):
        style = document.styles[style_name]
        style.font.size = Pt(size)
        style.paragraph_format.space_before = Pt(4)
        style.paragraph_format.space_after = Pt(2)
        style.paragraph_format.keep_with_next = True


def configure_table(table) -> None:
    table.style = "Table Grid"
    table.autofit = True
    for row in table.rows:
        row.height = Cm(0.55)
        row.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
        for cell in row.cells:
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_before = Pt(0)
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.paragraph_format.line_spacing = 1
                for run in paragraph.runs:
                    run.font.size = Pt(8.5)


def create_template(template: Path) -> None:
    document = Document()
    configure_document(document)

    title = document.add_heading("問い合わせ状況報告書", level=1)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    document.add_heading("対象月", level=2)
    document.add_paragraph("{{対象月}}")

    document.add_heading("概要", level=2)
    document.add_paragraph("登録総数：{{登録総数}}件")

    document.add_heading("状態別件数", level=2)
    status_table = document.add_table(rows=1, cols=2)
    status_table.rows[0].cells[0].text = "状態"
    status_table.rows[0].cells[1].text = "件数"
    for name in STATUSES:
        row = status_table.add_row()
        row.cells[0].text = name
        row.cells[1].text = "{{件数}}"
    configure_table(status_table)

    document.add_heading("カテゴリー別件数", level=2)
    category_table = document.add_table(rows=1, cols=2)
    category_table.rows[0].cells[0].text = "カテゴリー"
    category_table.rows[0].cells[1].text = "件数"
    for name in CATEGORIES:
        row = category_table.add_row()
        row.cells[0].text = name
        row.cells[1].text = "{{件数}}"
    configure_table(category_table)

    document.add_heading("所見", level=2)
    document.add_paragraph("{{所見}}")

    template.parent.mkdir(parents=True, exist_ok=True)
    document.save(template)


def set_cell_shading(cell, color: str) -> None:
    shading = cell._tc.get_or_add_tcPr()
    fill = shading.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}shd")
    if fill is None:
        from docx.oxml import OxmlElement
        fill = OxmlElement("w:shd")
        shading.append(fill)
    fill.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}fill", color)


def add_count_table(document: Document, heading_text: str, counts: dict[str, int]) -> None:
    heading = document.add_heading(heading_text, level=2)
    table = document.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.rows[0].cells[0].text = "項目"
    table.rows[0].cells[1].text = "件数"
    for index, (name, count) in enumerate(counts.items(), start=1):
        row = table.add_row()
        row.cells[0].text = name
        row.cells[1].text = str(count)
        if index % 2 == 0:
            set_cell_shading(row.cells[0], "F2F2F2")
            set_cell_shading(row.cells[1], "F2F2F2")


def build_observation(total: int, statuses: dict[str, int], categories: dict[str, int]) -> str:
    if total == 0:
        return "対象月に登録された問い合わせはありません。"

    busiest_status = max(statuses, key=statuses.get)
    busiest_category = max(categories, key=categories.get)
    return (
        f"対象月には{total}件が登録されました。"
        f"状態別では「{busiest_status}」が{statuses[busiest_status]}件と最も多く、"
        f"カテゴリー別では「{busiest_category}」が{categories[busiest_category]}件で最多です。"
    )


def generate(template: Path, database: Path, year: int, month: int, output: Path) -> None:
    first_day = date(year, month, 1)
    last_day = next_month(year, month)
    total, statuses, categories = read_counts(database, first_day, last_day)

    document = Document(template)
    configure_document(document)
    body = document._element.body
    for element in list(body):
        if element.tag.endswith("sectPr"):
            continue
        body.remove(element)

    title = document.add_heading("問い合わせ状況報告書", level=1)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    document.add_heading("対象月", level=2)
    document.add_paragraph(f"{year}年{month:02d}月")

    document.add_heading("概要", level=2)
    document.add_paragraph(f"登録総数：{total}件")

    document.add_heading("状態別件数", level=2)
    status_table = document.add_table(rows=1, cols=2)
    status_table.style = "Table Grid"
    status_table.rows[0].cells[0].text = "状態"
    status_table.rows[0].cells[1].text = "件数"
    for name, count in statuses.items():
        row = status_table.add_row()
        row.cells[0].text = name
        row.cells[1].text = str(count)
    configure_table(status_table)

    document.add_heading("カテゴリー別件数", level=2)
    category_table = document.add_table(rows=1, cols=2)
    category_table.style = "Table Grid"
    category_table.rows[0].cells[0].text = "カテゴリー"
    category_table.rows[0].cells[1].text = "件数"
    for name, count in categories.items():
        row = category_table.add_row()
        row.cells[0].text = name
        row.cells[1].text = str(count)
    configure_table(category_table)

    document.add_heading("所見", level=2)
    document.add_paragraph(build_observation(total, statuses, categories))

    output.parent.mkdir(parents=True, exist_ok=True)
    document.save(output)


def parse_year_month(value: str) -> tuple[int, int]:
    parts = value.strip().split("/")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("年月は YYYY/MM 形式で指定してください。")
    try:
        year, month = (int(part) for part in parts)
        if not 1 <= month <= 12:
            raise ValueError
        date(year, month, 1)
        return year, month
    except (ValueError, OverflowError):
        raise argparse.ArgumentTypeError("年月は有効な YYYY/MM 形式で指定してください。")


def main() -> None:
    root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser(description="月別問い合わせWord報告書を生成します")
    parser.add_argument("year_month", type=parse_year_month, help="対象年月（例: 2026/10）")
    parser.add_argument("--database", type=Path, default=root / "data" / "analysis.sqlite3")
    parser.add_argument("--template", type=Path, default=root / ".github" / "skills" / "word-report" / "assets" / "monthly_report_template.docx")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    year, month = args.year_month
    database = args.database if args.database.is_absolute() else root / args.database
    template = args.template if args.template.is_absolute() else root / args.template

    if not template.exists():
        create_template(template)
    if not database.exists():
        parser.error(f"入力DBが見つかりません: {database}")

    output = args.output or root / "reports" / f"{year}年{month:02d}月の問い合わせ状況.docx"
    output = output if output.is_absolute() else root / output
    generate(template, database, year, month, output)
    print(f"報告書を生成しました: {output}")


if __name__ == "__main__":
    main()
