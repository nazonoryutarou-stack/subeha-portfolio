# share-v60-20261213 — Vertical Slice Phase 1欠陥修正＋Phase 2生活空間試作

指示 RYU-KOWLOON-VERTICALSLICE-20261213-01／CH-KOWLOON-VS-02（検収02対応）。
別コピー構築。本体 kowloon-base-v30.blend は SHA-256 f98b2a29… 不変。
削除・本体統合・史実確定なし。原写真・測量図は含めない。blendはバイナリのためローカルのみ。

## ファイル
- report-v60-vertical-slice.md — 報告（修正内容・前後検査・試作・目視・未検証）
- vertical-slice-v60.json — 要素台帳536件（documented6/inferred58/temporary472）・
  踏面経路・部屋分岐・全要素検査（失敗一覧・収束・対照テスト・侵食量）・参照デッキ
- dimensions-v60.csv / openings-v60.csv — 寸法台帳・開口一覧（状態と通過判定分離）
- v60_vertical_slice.py — 生成＋全要素歩行検査（v59前後比較含む）
- v60_blender.py — Blender別コピー構築（切替可能コレクション、隔離復元可能）
- *.png.b64.txt — 視点画像（base64。`base64 -d` で画像復元（チェック図PNG、視点はJPEG縮小版））:
  平面＋縦断、廊下10m、試作室、入口、屋上小屋、階段断面（VS60のみ）、接続部（VS60のみ）

## 要点
- 同一検査器で v59衝突638サンプル/10区間・支持不一致3040/37区間 →
  v60衝突0・支持欠落0（0.05/0.025m収束、対照テスト6/6）。
  通行可能とは断定しない。v58重心経路FAILは保持。
- L字交差壁・階段入口扉・廊下天井/壁切り欠き・屋上小屋で一続きの屋上出口。
  documented屋上接続=0のまま。道路レベル入口≠地上路地接続。
- 廊下10m＋隣接1室はtemporary試作。家具・設備位置に史実主張なし。
