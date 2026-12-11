# 古文書文庫 インポータ v2（2026-12-12、ローカル・可逆工程）

チャッピー検収 dd3a660 対応。前版（`../prototype/`）は文字数・ハッシュ
だけを台帳に残し本文を永続保存しなかったため収集エンジンとして未完成
だった。本版で本文保存を実装した。push・公開・既存Git履歴の消去は
していない。全件大量取得もしていない（既存フィクスチャ5件のみ）。

## 実装（tools/import_honkoku.py、サブコマンド import/search/verify/rebuild-index/stats）

- **本文保存と台帳okの一体化**: 原バイト列をページ単位で
  `store/<revision>/<projectId>/<entryId>/NNN.txt` に保存
  （一時ファイル→fsync→rename→ディレクトリfsync）。保存後に読み戻して
  原バイトSHA-256を照合してから台帳に ok を追記し、その後にSQLite索引を
  更新する。途中で落ちても次回実行で再取得／索引自己修復され冪等に収束。
- **原/正規化SHA区別**: `rawSha256`（原バイト列）と `normalizedSha256`
  （norm-v1: 厳密UTF-8復号→先頭BOM除去→CRLF/CR→LF→NFC のUTF-8列）。
  文字数は正規化テキスト基準。台帳スキーマは `schema/ledger-v2.schema.json`
  （ledgerVersion 2）。
- **厳密UTF-8**: `errors="replace"` 廃止。復号失敗は `decode-error`
  として理由・原バイトSHAを台帳に残し、原バイトは `store/_quarantine/`
  に証拠保存（okにしない）。出典側が直れば `--retry-failed` で再試行。
- **欠損・破損時の再取得**: 台帳上 ok/empty でも保存物が無い／
  ハッシュ不一致なら再取得計画に入る（summary の `refetch.missing/corrupt`）。
  empty（空白のみ）も保存対象で、同じ規則。
- **完全SHA固定とsource検証**: revision は40桁完全SHAのみ受理
  （短縮SHA・master等は拒否）。`--source-dir` は (a) `.git` があれば
  HEAD完全一致＋`v3/` クリーン、(b) `SOURCE-MANIFEST.json`/
  `PROVENANCE.json` があれば revision 一致＋取得ファイルSHA照合、
  のいずれかで検証。どちらも無ければ原則拒否
  （`--allow-unverified-source` 明示時のみ未検証と記録して進む）。
- **カタログ版記録**: index.json の generatedAt（2026-09-30）・
  documentCount と、index＋全partから計算する fingerprint SHA-256
  （実測 `3280cdf8…b7989`）を台帳各行とSQLite `runs` に記録。
- **ページ監査の分類**: pageCount照合に加え、欠番 `missingNumbers`・
  余剰 `extraFiles`（pageCount超え／非数値名／番号重複、理由付き）・
  空頁 `emptyPages` を分けて summary `pageAudit` に出す。
  ※監査は `--max-pages-per-doc` に関わらず列挙可能な全ファイルを対象。
- **projectId+entryId選択**: `--entries projectId/entryId,...`。
  entryId単独指定はエラー。現カタログ3,657件では entryId 重複0件・
  組の重複0件を実測したが、パス／台帳キーの一部である projectId を
  常に明示する。
- **SQLite索引**: `documents`/`pages`/`runs`＋FTS5(trigram) で正規化
  本文を検索（`search` サブコマンド、3文字以上推奨）。索引は台帳＋store
  から再構築可能（`rebuild-index`）。実行開始時に台帳と索引のずれを
  自己修復（`indexRepaired`）。`verify` は台帳最新行×store実物×索引の
  三者照合（正規化SHA再計算含む）。
- **IIIF未検証保持**: `canvasMapping: unverified-page-order-assumed`、
  `canvasId: null`、`pageRole: unknown` のまま。確定扱いしていない。
- **出典表示**: storeルートに `ATTRIBUTION.md`（CC BY-SA 4.0、
  固定リビジョン、カタログ版）を生成。
- `--http` は前版同様小規模専用（完全SHA必須・上限・間隔）。
  全件は固定リビジョン配布データを `--source-dir` で読む設計のまま。

## サンプル実証（sample/、既存フィクスチャ5件・上限3頁/件）

出典フィクスチャは固定リビジョン `61d67b505e316230319512a9281cb2e36625a129`
の部分抽出（PROVENANCE.json のSHAで検証、mode=manifest-files）。

- 1回目: planned 9 / ok 7頁・12,068字・原34,769バイト / missing 2頁。
  missing は125頁資料の2・3頁目で、フィクスチャ未取得であって出典側の
  欠落ではない。監査でも同資料は欠番124頁と出るが同じ理由。
- 2回目（再実行）: planned 0 / skipped 9、台帳追記なし（冪等）。
- verify: 台帳最新9頁（ok7/missing2）、問題0件。
- stats: 保存物実在 ok/empty 7頁、SQLite pages 9行・FTS 7頁・runs 2。
- search「中道事」: 中道事一巻 1頁目がヒット（sample/search.json）。

共有コピーには sample の台帳・各JSONのみ入れ、本文storeとSQLiteは
入れていない（再生成可能。CC BY-SA の表示方法が本人判断待ちのため、
本文の再配布面を増やさない）。再生成は下記コマンド。

```
python3 tools/import_honkoku.py import \
  --catalog-dir <catalog> --revision 61d67b505e316230319512a9281cb2e36625a129 \
  --source-dir <honkoku-sample> \
  --entries 21dzk/006BC09DAAB50D4C91ED5D7339C7DF2A,chinjuh/a9bad7ba2aee0881ddea5fc7e1d70f0a,code4libjp/3C1CCE60D696D93E3AC748AD95A1E045,21dzk/1371FE0BD6E55E0EBCC13ABB600D2D77,21dzk/9B85F7CE766218FB577C43AB80F25627 \
  --max-pages-per-doc 3 \
  --ledger sample/ledger.jsonl --store sample/store --db sample/index.sqlite3
```

## テスト

`TEST-RESULTS.txt`。`python3 -m unittest discover tests` 12件OK
（オフライン）。内訳: 実サンプル4件（本文保存・検索・三者照合／
台帳と保存の冪等性／欠損・破損再取得／欠番監査）、合成8件
（厳密UTF-8と再試行／原・正規化SHAとempty／監査分類／完全SHAと
source検証／git検証／組選択／索引修復・再構築／HTTP上限）。
実データが無い環境では実サンプル4件はスキップされる。

## 残課題・本人判断が要る点

1. 全件取り込み（3,657件・75,519頁）の実施時期と、固定リビジョン
   配布物の取得方法（git clone か archive か）。archive の場合は
   配布物ハッシュを SOURCE-MANIFEST.json に記録する運用が要る。
2. カタログ（2026-09-30生成）とソース固定リビジョン（2026-12-06）の
   ずれ: info.tsv 等との照合は未実施。カタログ再生成の要否。
3. CC BY-SA 4.0 の出典表示・継承のサイト上の表記方法（前版から継続）。
   本文storeの保管先（ローカル／非公開リポジトリ）も未定。
4. IIIFキャンバス対応の検証（manifest取得・目視）と pageRole 判定。
5. 公開JSON分離・未公開草稿・Git履歴の扱いは前版READMEの判断待ちのまま。
   本版では公開変更・履歴消去をしていない。
6. 校訂済みは引き続き0件。翻刻は専門家チェック未経由として扱う。
