# share-v59-20261213 — Vertical Slice Phase 1

指示 RYU-KOWLOON-VERTICALSLICE-20261213-01（本人承認2026-12-13 19:03 JST直接確認）。
区間A（K1-X-K2）を基に、街路入口→アプローチ路地→K1廊下→段差→X/K2廊下→
K2階段塔（temporary候補）→K2屋上の代表ルート1本を別コピーで構築。
本体 kowloon-base-v30.blend は SHA-256 f98b2a29… 不変。削除・本体統合・
史実確定なし。原写真・測量図は含めない。

## ファイル
- report-v59-vertical-slice.md — 報告（ルート構成・要素469内訳・歩行検査・阻害要因）
- vertical-slice-v59.json — 要素台帳（documented6/inferred53/temporary410）・
  ルート・歩行検査結果・参照デッキ（ノッチ未充填）
- dimensions-v59.csv — 寸法台帳
- openings-v59.csv — 仮設開口一覧
- v59_vertical_slice.py — 生成＋カプセル歩行検査＋確認画像
- v59_blender.py — Blender別コピー構築（コレクション切替可能、隔離復元可能）
- *.png.b64.txt — 視点画像（base64。`base64 -d` でPNG復元）:
  平面＋縦断チェック、廊下、接続部段差、階段塔断面（塔壁非表示）

## 要点
- カプセル（半径0.30m、第三棟のみ）PASS、最小クリアランス0.36m（225）。
  通行可能とは断定しない。v58重心経路FAIL（0.013m、217/225/243）は保持。
- 地上入口・路地の実位置は不明（現モデルでは北側道路アプローチのみ開通）。
- K2階段位置・屋上開口は temporary/unknown。documented屋上接続=0。
