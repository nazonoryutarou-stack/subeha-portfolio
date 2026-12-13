# 九龍城 v58 グラフ証拠ラベル再集計（2026-12-13）

チャッピー研究検収03の監査対応。v55はシャフトclass=documentedなら
stair_to_roof / stair_to_corridor辺も「documented:topology」としていたが、
屋上開口・廊下アクセスは未記載である。v58では辺ごとに5属性
（stair_existence / floor_range / connection_to_roof /
connection_to_corridor / geometric_passability）を
documented / estimated / unknown で分離し、再集計した。
本体 kowloon-base-v30.blend は変更なし（SHA-256 f98b2a29…、読取のみで照合）。
削除・史実確定はしていない。入力は network-graph-v55.json /
stairs-all-v53.json / ab-quarantine-v57.json（隔離A/B）。

## 属性分離の規則

- stair_existence・floor_range: 記載のある4シャフト（K1・K3・X・K7C、
  およびK7B階段なし・K7C依存）のみ documented。他308候補シャフトは
  棟ごとの存在・階範囲が未記載のため estimated。
- connection_to_roof: documented は0本。stair_to_roof は全310本 estimated
  （シャフト頂がモデル上屋上高に達するが、屋上開口自体は未記載。
  v55で documented だった2本＝K1・K7Cもここで推定に降格）。
  gangway_candidate 195本も estimated（渡り板・梯子は総体として記載が
  あるが位置不明のため、個別辺に documented を継承させない）。
- connection_to_corridor: documented は存在記載のある3本のみ
  （K1-X、X-K2、K7B→K7C依存）。stair_to_corridor は確定シャフト4本を
  含め全21本 estimated（デッキ高がモデル上のシャフト範囲内という
  幾何判定のみで、廊下アクセス・開口は未記載）。
  他の廊下接続23本は間隙<=1mの候補で estimated。
- geometric_passability: documented は0本（開口幅・廊下幅・頭上・
  パラペット・障害物の記録がどの辺にもない）。モデル幾何がv55の
  作業閾値を満たす辺は estimated（通行可能の断定ではない）、
  幾何経路が未測定のK7B→K7Cのみ unknown。
- 辺が主張しない属性（例: stair_to_roof辺の connection_to_corridor）は
  unknown とし applicable_attributes から外す。辺をまたいで証拠を
  漏らさないためである。なお後述の通り、適用属性のみで見ても
  確定辺は0本で、結論はこの扱いに依存しない。

属性別 documented 数（全552辺）: stair_existence 7、floor_range 7、
connection_to_roof 0、connection_to_corridor 3、
geometric_passability 0。つまり「接続と通行可否が資料で言える辺」は
1本もなく、言えるのは階段・接続の存在までである。

## 再集計

隔離4棟（234/242/240/246）はノード・辺に暫定非表示フラグを付けた
だけで削除しておらず、復元可能。含む版／除く版の両方を集計した。
孤立屋上はv55定義（屋上を1棟だけ含む成分数＝屋上同士がつながって
いない屋上数）。南北経路は最北屋上030→最南屋上S017_3について、
全辺経由と渡り板のみの両方で判定した。

| グラフ | 隔離 | ノード | 辺 | 成分 | 最大成分ノード | 最大成分の屋上 | 孤立屋上 | 南北経路 |
|---|---|---|---|---|---|---|---|---|
| 確定のみ（全5属性documented） | 含む | 644 | 0 | 644 | 1 | 1 | 313 | なし |
| 確定のみ | 除く | 636 | 0 | 636 | 1 | 1 | 309 | なし |
| 存在のみdocumented（参考） | 含む | 644 | 9 | 635 | 6 | 1 | 313 | なし |
| 存在のみdocumented（参考） | 除く | 636 | 9 | 627 | 6 | 1 | 309 | なし |
| 仮説（推定・不明含む全候補辺） | 含む | 644 | 552 | 132 | 65 | 23 | 86 | なし |
| 仮説 | 除く | 636 | 547 | 129 | 63 | 22 | 83 | なし |

- 確定のみグラフは辺0本。適用属性のみ全てdocumentedという緩い
  定義でも0本（接続・通行可否が documented の辺がないため）。
- 存在のみdocumentedの9本は、階段→屋上2（K1・K7C）、階段→廊下4
  （K1・K3・K7C・X）、廊下接続2（K1-X・X-K2）、依存1（K7B→K7C）。
  最大成分6ノードは廊下K1-K2-X＋階段2＋屋上1（K1）で、屋上同士は
  1棟もつながっていない（次数0の屋上311棟、残り2棟は自棟階段のみ）。
- 仮説グラフでも南北経路は全辺経由・渡り板のみとも存在しない。
  最大成分の屋上23棟（隔離除く22棟）、孤立屋上86棟（同83棟）。

## 旧集計との差分

- 数値の再現: 仮説グラフ（含む）はv55推定込み集計（成分132・最大屋上
  23・孤立86）と完全一致し、仮説（除く）はv57 B集計（ノード636・辺547・
  成分129・最大屋上22・孤立83）と完全一致した。存在のみdocumentedは
  v55「確定辺のみ」（成分635・最大6ノード・孤立313）と一致する。
  幾何・辺集合は変えておらず、差分はラベルの意味だけである。
- 意味の差分: v55の「確定辺9本」は存在の記載を接続・通行可否まで
  含むかのように読めた。v58ではその9本は「存在のみdocumented」に
  格下げされ、全属性documentedの確定辺は9本→0本になった。
  特に階段→屋上2本・階段→廊下4本は、シャフト存在は確定でも
  屋上開口・廊下アクセスは推定であることが明示された。
  K7B→K7C依存とK1-X / X-K2の存在は資料記載として保持している。

## 未検証

- 屋上開口・廊下開口の有無と位置、廊下幅・天井高、渡り板の幅・
  パラペット・障害物は全辺未検証。geometric_passability=estimated は
  モデル幾何の候補判定にすぎず、通行可能を意味しない。
- シャフト位置はfootprint重心の仮置き[不明]、屋上高・footprint自体が
  推定のため、辺の有無はモデル依存。推定シャフト308本の実在も未検証。
- 隔離4棟の最終処分（削除・統合は禁止のまま判定待ち）、18組重なりの
  史実判定（原図未取得）は未了。v57の歩行者探針で衝突した廊下接続
  4組も、今回のラベルでは幾何候補estimatedのままで、実経路は[不明]。
- 目視確認: graph-v58-check.png（左=仮説552辺、右=存在のみdocumented
  9辺、紫×=隔離4棟。階段辺は重心仮置きでほぼ点のため図では省略）。

成果物: v58_graph_labels.py / network-graph-v58.json /
graph-v58-check.png / report-v58-graph.md（未push、郵便受け未投入）
