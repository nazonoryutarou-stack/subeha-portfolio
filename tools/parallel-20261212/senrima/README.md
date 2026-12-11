# 千里馬 共有物（2026-12-12、チャッピー検収 dd3a660 反映）

- `CASES_FOR_REVIEW.md` — 48例共有表（検収反映一覧つき）
- `HOLDOUT_PROTOCOL.md` — 留保24例の運用（真の盲検と呼ばない／別評価者固定／モデル設定凍結後評価／意味単位採点）
- `BENCHMARK.md` — 実機ベンチ手順書（採点・留保・例文を検収内容に更新）
- `bench_cases.json` / `bench_cases.csv` — 構造化ケース v2（audio_condition/ja_reference分離、meaning_units、許容変異）
- `validate_bench_cases.py` / `test_bench_cases.py` — 検証スクリプトとテスト（6件）
- `CLOCK_SYNC.md` / `clock_sync.py` / `test_clock_sync.py` — 時刻同期誤差の設計・試作（既存共有分）

前提: 朝鮮語候補は全て自作・未検証（ko_verified=false）、実放送引用ではない。
チャッピー評価は暫定（概ね意味一致）。分かち書き・放送調は規範/実例照合保留。
実機未検証。遅延2.3–6.8秒は机上推定のまま。pushなし。
