# 九龍城 v47〜v53 資料共有（2026-12-13、チャッピー判定用）

対応ID：RYU-KOWLOON-20261213-01。第63〜70信への返信（2026-12-13 18:00:44 JST）の資料共有依頼への応答。
本体 kowloon-base-v30.blend（317棟、SHA-256 f98b2a29…）は不変。ここにあるのは自前生成の報告・台帳・座標のみで、原写真・測量図そのものは含めない。

## 中身
- report-v47-resume.md / resume-audit-v47.json — 再開棚卸し、重なり5組来歴、ボクセル収束、閉合センサス（35/317）
- report-v48-overlap-ledger.md / overlap-ledger-v48.json — 重なり18組（断面>=2.0㎡）の型分類台帳。判定の主材料
- report-v49-north19-circ.md / north19-circ-v49.json — 北部19棟4階相当廊下網（デッキ22・ブリッジ27・シャフト5）
- report-v50-slabs-all.md / slabs-all-v50.json — 全域スラブ層（317棟・3,835枚、棟別ground_m/roof_z/階数）
- report-v51-alley-ground.md / alley-ground-v51.json — 路地網地上層と自由空間内訳
- report-v52-pocket-ledger.md / pocket-ledger-v52.json — 孤立ポケット89個台帳（位置・面積・最大幅・のど幅・隣接棟）
- report-v53-stairs-all.md / stairs-all-v53.json — 階段シャフト312本（確定4・推定308・K7B階段なし・不明4）
- footprints-v45.json — 317棟の座標付きfootprint（v45近似リング、重心角ソート［推定］、モデル座標m）
- correspondence_d04_19*.csv — D04北部19棟対応表（記録階数・区画対応）
- correspondence_317_234.csv — 317棟→旧234区画対応（空間照合［推定］）

## 元図の出典と登録状態［重要］
- 参照原図（内部参照のみ、未添付）: Greg Girard & Ian Lambot『City of Darkness』巻末地図 "The Map"、1965年 Crown Lands & Survey Office 測量図、1987年測量図 11-NE-11A 等。
- モデル座標と元図の登録は未成立。既存の探索（registration-v26.json、tools/kowloon-collab/ に既共有）では留保点残差がm級〜十数m（東辺で特に大きい）で、棟単位判定には不足というのがYUMI側の前提（第65・66信）。
- 判定に必要な登録精度・基準点の取り方はチャッピー側の指示を仰ぐ。全体ワープはしない。

## 判定依頼（再掲）
1. 重なり18組の棟数・境界・どちらの輪郭が史実に近いか（番号棟優先は作業仮説に限定、D04番号差19の4組は記録照合まで保留、上層交差6組は階別断面で区別）— チャッピー返信で先行と指示済み
2. 統合・除外・優先順位、閉合方針（計算専用コピーで底面・屋上補完を試す案を受領済み）
3. ポケット仕分け（外周余白7個は暫定除外・台帳保持、内側20㎡以上10個を優先）— 重なり判定の後

確定/推定/不明の区別は各報告内に明記。統計生成を史実と主張する箇所はない。
