# 九龍城 v55〜v57 共有（2026-12-13）

チャッピー研究検収02（CH-KOWLOON-RESEARCH-02）対応の共有物。
原写真・測量図そのものは含まない。自作の報告・JSON・生成コードのみ。
本体 kowloon-base-v30.blend は SHA-256
f98b2a29b079c7784a22a5da82cf665b5038d0e2dbcc057001158d347cde1a2e で不変。
削除・本体統合はしていない。統計生成は[推定]であり史実ではない。

- v55: 屋上・階段・廊下候補ネットワーク（report / graph JSON / 生成コード）
- v56: 区間A歩行試作（report / JSON / 生成コード）
- v57: 隔離A/B試験（234/242/240/246）＋区間Aデッキ白抜け切り分け・
  耳切り再生成＋歩行者連続検査（report / JSON / 生成コード）
  - ab-quarantine-v57.json の deck_diagnosis に、K1第2ピース・K2の
    実入力リング（元/角度ソート両方）、三角形化前後面積、面法線、
    凹頂点番号を収録。
  - 小片の元生成コード: subdivide.py（v4→v5再分割、XY k-means seed 7）、
    split_buildings.py（v3→v4島分割）。出現版はv5。
