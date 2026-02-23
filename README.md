# SleepTracker (Fitbit -> 睡眠表)

Fitbit Takeout の睡眠ログから、睡眠表 PDF に以下を自動オーバーレイします。

- 日付
- 睡眠帯
- 就床/起床矢印

## 1. テンプレート PDF の準備

睡眠表テンプレートを以下からダウンロードしてください。

- https://www.somnology.com/files/medias/pdf/suiminhyou.pdf

ダウンロード後、例えば次の場所に置きます。

- `/Users/kumamoto/Downloads/suiminhyou.pdf`

## 2. Fitbit Takeout の配置

Takeout データをこのリポジトリ配下に置きます。

- `/Users/kumamoto/Dev/SleepTracker/Takeout`

この中の `Fitbit/Global Export Data/sleep-*.json` を使用します。

## 3. 依存ライブラリのインストール

```bash
cd /Users/kumamoto/Dev/SleepTracker
python3 -m venv .venv
.venv/bin/python -m pip install reportlab pypdf
```

## 4. 2週間分を1枚出力

```bash
cd /Users/kumamoto/Dev/SleepTracker
.venv/bin/python scripts/fill_sleep_pdf.py \
  --takeout-dir Takeout \
  --template-pdf /Users/kumamoto/Downloads/suiminhyou.pdf \
  --start-date 2026-02-16 \
  --output-pdf output/suiminhyou_2026-02-16.pdf
```

- `--start-date` が月曜以外でも、同じ週の月曜に自動補正されます。

## 5. 過去期間を一括出力（2週間ごと）

例: 過去24か月分を生成

```bash
cd /Users/kumamoto/Dev/SleepTracker
.venv/bin/python scripts/fill_sleep_pdf.py \
  --takeout-dir Takeout \
  --template-pdf /Users/kumamoto/Downloads/suiminhyou.pdf \
  --batch-months 24 \
  --batch-output-dir output/batch_24m
```

## 6. 複数PDFを1枚に結合

```bash
cd /Users/kumamoto/Dev/SleepTracker
.venv/bin/python scripts/merge_sleep_pdfs.py \
  --input-dir output/batch_24m \
  --output-pdf output/suiminhyou_24m_merged.pdf
```

## スクリプト

- `scripts/fill_sleep_pdf.py`: 睡眠表へのオーバーレイ生成
- `scripts/merge_sleep_pdfs.py`: 生成済みPDFの結合
