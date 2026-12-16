import argparse
import sqlite3
from pathlib import Path


STATUSES = ("未対応", "対応中")
LIMIT = 5


def read_handover(database: Path) -> dict:
    uri = f"file:{database.resolve().as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        counts = {}
        oldest = {}
        for status in STATUSES:
            counts[status] = connection.execute(
                "SELECT COUNT(*) FROM tickets WHERE status = ?",
                (status,),
            ).fetchone()[0]
            oldest[status] = connection.execute(
                """
                SELECT id, title, created_at
                FROM tickets
                WHERE status = ?
                ORDER BY created_at ASC, id ASC
                LIMIT ?
                """,
                (status, LIMIT),
            ).fetchall()

        closed_count = connection.execute(
            "SELECT COUNT(*) FROM tickets WHERE status = ?",
            ("対応完了",),
        ).fetchone()[0]

    return {
        "counts": counts,
        "oldest": oldest,
        "closed_count": closed_count,
    }


def format_ticket_list(rows: list[tuple]) -> str:
    if not rows:
        return "- 該当する問い合わせはありません。"
    return "\n".join(
        f"- 受付番号{ticket_id} / {title} / 登録日 {created_at}"
        for ticket_id, title, created_at in rows
    )


def build_memo(demo_database: Path, empty_database: Path, template: Path | None = None) -> str:
    demo = read_handover(demo_database)
    empty = read_handover(empty_database)

    lines = [
        "ITサポート 引き継ぎメモ",
        "",
        f"確認DB: {demo_database}",
        "",
        "現在の件数",
        f"- 未対応: {demo['counts']['未対応']}件",
        f"- 対応中: {demo['counts']['対応中']}件",
        f"- 引き継ぎ対象合計: {sum(demo['counts'].values())}件",
        f"- 対応完了（引き継ぎ対象外）: {demo['closed_count']}件",
        "",
    ]

    for status in STATUSES:
        lines.append(f"{status}（登録が古い順・最大{LIMIT}件）")
        rows = demo["oldest"][status]
        if not rows:
            lines.append("- 該当する問い合わせはありません。")
        else:
            for ticket_id, title, created_at in rows:
                lines.append(f"- 受付番号{ticket_id} / {title} / 登録日 {created_at}")
        lines.append("")

    lines.extend([
        "空DBの確認",
        f"確認DB: {empty_database}",
        f"- 未対応: {empty['counts']['未対応']}件",
        f"- 対応中: {empty['counts']['対応中']}件",
    ])
    if sum(empty["counts"].values()) == 0:
        lines.append("- 引き継ぎ対象の問い合わせはありません。")

    fallback_memo = "\n".join(lines).rstrip() + "\n"

    memo = fallback_memo
    if template is not None and template.exists():
        memo = template.read_text(encoding="utf-8")
        replacements = {
            "{{デモDBパス}}": str(demo_database),
            "{{未対応件数}}": str(demo["counts"]["未対応"]),
            "{{対応中件数}}": str(demo["counts"]["対応中"]),
            "{{引き継ぎ対象合計}}": str(sum(demo["counts"].values())),
            "{{対応完了件数}}": str(demo["closed_count"]),
            "{{未対応案件一覧}}": format_ticket_list(demo["oldest"]["未対応"]),
            "{{対応中案件一覧}}": format_ticket_list(demo["oldest"]["対応中"]),
            "{{空DBパス}}": str(empty_database),
            "{{空DB未対応件数}}": str(empty["counts"]["未対応"]),
            "{{空DB対応中件数}}": str(empty["counts"]["対応中"]),
        }
        for placeholder, value in replacements.items():
            memo = memo.replace(placeholder, value)

    demo_ticket_ids = {
        row[0]
        for status in STATUSES
        for row in demo["oldest"][status]
    }
    if demo_ticket_ids:
        uri = f"file:{demo_database.resolve().as_posix()}?mode=ro"
        with sqlite3.connect(uri, uri=True) as connection:
            closed_ids = {
                row[0]
                for row in connection.execute(
                    "SELECT id FROM tickets WHERE status = ?",
                    ("対応完了",),
                )
            }
        if demo_ticket_ids & closed_ids:
            raise RuntimeError("対応完了の問い合わせが引き継ぎ対象に含まれています。")

    return memo


def main() -> None:
    skill_directory = Path(__file__).resolve().parents[1]
    root = skill_directory.parents[2]

    parser = argparse.ArgumentParser(description="未対応・対応中の引き継ぎ情報を読み取ります")
    parser.add_argument("--demo-db", type=Path, default=root / "data" / "helpdesk-demo.sqlite3")
    parser.add_argument("--empty-db", type=Path, default=root / "data" / "empty-ui-check.sqlite3")
    parser.add_argument(
        "--output",
        type=Path,
        default=skill_directory / "handover" / "handover_memo.txt",
    )
    parser.add_argument(
        "--template",
        type=Path,
        default=skill_directory / "assets" / "handover-memo.txt",
    )
    args = parser.parse_args()

    demo_database = args.demo_db if args.demo_db.is_absolute() else root / args.demo_db
    empty_database = args.empty_db if args.empty_db.is_absolute() else root / args.empty_db

    if not demo_database.exists():
        parser.error(f"デモDBが見つかりません: {demo_database}")
    if not empty_database.exists():
        parser.error(f"空DBが見つかりません: {empty_database}")

    template = args.template if args.template.is_absolute() else root / args.template
    memo = build_memo(demo_database, empty_database, template)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(memo, encoding="utf-8")
    print(f"引き継ぎ文書を作成しました: {args.output}")


if __name__ == "__main__":
    main()
