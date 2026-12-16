---
name: word-report
description: 管理者向けのWord報告書を作成
---

# Word報告書作成

1. ユーザーに年月を指定してもらう。
2. 指定された年月の問い合わせデータをSQLiteから読み取り専用で集計する。
3. 集計結果をもとに、`docs/report-style-guide.md` を参照してWord報告書を`docx`形式で作成する。
4. 作成したWord報告書は`reports`ディレクトリに保存する。ファイル名は`YYYY年MM月の問い合わせ状況.docx`とする。`YYYY`は西暦4桁、`MM`は2桁の月を表す。
5. 実行前後で入力DBとテンプレートが変わっていないことを確認する。

## 実装ファイル

- 入力DB: `data/analysis.sqlite3`
- テンプレート: `assets/monthly_report_template.docx`
- 生成スクリプト: `scripts/generate_monthly_report.py`

## 実行

```powershell
python -m pip install -r requirements-dev.txt
py -3 scripts/generate_monthly_report.py YYYY/MM
```

テンプレートが存在しない場合は、スクリプトがテンプレートを作成します。テンプレートと入力DBは読み取り専用または変更禁止として扱い、生成先の`.docx`だけを更新します。