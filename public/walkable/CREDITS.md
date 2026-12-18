# クレジット・素材台帳（歩行版 v1）

## 魚モデルについて（2026-12-18）

### 本来使う予定だった素材（九州大学 生物標本3Dモデル）

- 提供元: 九州大学 持続可能な社会のための決断科学センター（鹿野雄一特任准教授ら）「バイオフォトグラメトリ」生物標本3Dモデル
- 配布アカウント: Sketchfab「ffish.asia / floraZia.com」(@ffishAsia-and-floraZia)
  - https://sketchfab.com/ffishAsia-and-floraZia
- ライセンス: 大半のモデルが CC BY 4.0（モデルごとに要確認。一部は学術利用限定や CC BY-NC-SA のものもあり）
- 確認したモデルの例:
  - 「CC0 オイカワ 🐟 ♂ Pale Bleak, Z. platypus, Animation」
    https://sketchfab.com/3d-models/none-83a46c7261ef471194f0a268c5b5aafc （ダウンロード可・CC0表記）

### ダウンロード試行の結果 → 代替に切り替え

- Sketchfab のダウンロードAPI（api.sketchfab.com/v3/models/{uid}/download）は
  アカウント認証（OAuth）が必須で、未ログインでは HTTP 401 が返りダウンロードできませんでした。
- ffish.asia 公式サイトにもモデルファイルの直接配布はありませんでした（配布は Sketchfab 経由のみ）。
- そのため v1 では下記の**自作の簡易低ポリ魚**で代替しています。
  Sketchfab のアカウント認証が用意できれば、本来の標本モデルへの差し替えが可能です
  （その場合はモデルごとのライセンス表記をこの台帳に追記すること）。

### 実際に同梱している魚モデル（自作）

Blender で自動生成した簡易低ポリ魚（体・尾びれ・背びれ・胸びれ・目）。
尾びれは別パーツになっており、ビューア側で揺らして泳がせています。

| ファイル | 内容 |
|---|---|
| `fish/fish-aka.glb` | 赤い魚 |
| `fish/fish-ao.glb` | 青い魚 |
| `fish/fish-gin.glb` | 銀色の魚 |

生成スクリプト: `~/workspace/goals/kowloon-walled-city-historical-reconstruction/hidden_files/walkable-v1-work/make_fish.py`

## 城モデル

- `walk-part-*.glb` / `proxy-part-*.glb`: 自プロジェクトの Blender ファイル
  `kowloon-facade-v381-visible-life.blend` から書き出したもの（外部素材なし）

## ライブラリ

- three.js 0.187.0（MIT License）— `lib/` に同梱
