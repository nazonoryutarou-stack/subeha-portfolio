# MicScope橋渡し + 千里馬 現状報告 (2026-12-12)

配分: MicScope・配信文字起こし35% / 千里馬25%。成果は分けて書く。
**合成検証と実機結果を混ぜない。** このVMにはSenseVoice/Whisperモデルが無く
(`asr/engine.py doctor` = whisper/sensevoice/qnn 全て ready:false)、
認識そのものはここでは1回も実行できていない。検証できたのは配管だけ。

## 既存コードの現状 (実際に読んだ)

| もの | 実在 | 中身 |
|---|---|---|
| `repo/gravity.sh` | ○ | 5行。`python asr/gravity.py` へexecするだけ。**`python`前提** (python3しか無い環境では落ちる。今回実証) |
| `repo/asr/gravity.py` | ○ | 録音ファイル/フォルダ→日本語固定。fast=常駐SenseVoice優先→SenseVoice CLI→Whisper、whisper=30秒チャンク、npu=QNN 5秒。出力先にプロファイル別サブフォルダ |
| `repo/asr/engine.py` | ○ 451行 | ffmpegで16kHz mono s16leへ変換→チャンク認識→JSON/TXT/SRT/VTT。15秒チェックポイント再開。live時はpause分割+計装時刻 |
| `repo/asr/gravity_live.py` | ○ 89行 | PCM stdin、または127.0.0.1:18768ソケット+32桁コード認証。live.jsonl/txt/srt/vttを逐次書く。原音は保存しない |
| `repo/gravity-capture/` | ○ | 千里馬側の入力アプリ (内部音声UID指定/別端末マイク→18768へPCM)。**MicScopeではない**。ビルド・実機未検証 (README明記) |
| MicScope本体 | **このrepoに無い** | ソース/APKとも未入手。出力形式 (ファイルのみ/PCM可) は未確認のまま |
| 時計同期 `clock_sync.py`等 | ○ ローカル実装済・未push | `clock-sync.patch` はHEAD 9a4a859へ `git apply --check` 通過を今回再確認、適用後 `test_bench` 31件OK |

## MicScope側: やったこと

1. **(a)ファイル経路ラッパー** `micscope_bridge.sh`
   - 引数なし: よくある保存先 (Documents/Download/Music/Recordings/Android/data等) から最新録音を候補表示して採用
   - 形式プローブ (WAVヘッダ: Hz/ch/bit/長さ + ffmpeg Duration/Audio行)、`--check` で文字起こしせず形式+doctor確認のみ
   - `python`→`python3` シム自動適用、実行後にJSON/TXT/SRT/VTTの有無・サイズ・セグメント数を表示、欠けたら非0終了
2. **(b)PCM経路仕様** `PCM_SPEC.md` に明文化 (16kHz mono s16le、stdin/ソケット手順、コード認証、切断=終了)
3. **5分確認手順** `MICSCOPE_5MIN_CHECK.md` (保存先特定→形式→明瞭さ→PCM可否の判定表)
4. **合成検証** `verify_synthetic.py` + `verify_synthetic.log` (偽whisper-cli注入、自作ノイズWAV/PCM)

### 合成検証の数値 (偽バックエンド。認識精度・実機遅延ではない)

| 経路 | 入力 | 結果 |
|---|---|---|
| ファイル | 48kHzステレオWAV 7.0秒 (MicScope形式未知を想定) | exit 0、0.85秒、JSON/TXT/SRT/VTT生成、audio_seconds=7.0、segments=1 (30秒チャンクのため)、complete=true、VTTヘッダ/SRT矢印あり |
| --check | 同上 | exit 0、"48000Hz 2ch" を検出表示 |
| PCM stdin | 16k mono s16le 7.0秒一括投入 (実時間ペースではない) | exit 0、segments=2、区間 0.88–3.36 / 3.88–6.36 秒 (ノイズ区間1–3/4–6秒に対し前200ms文脈+無音尾360msと整合)、boundary=pause |
| ソケット | 18768へ32桁コード+同PCM | exit 0、live.srt 110B生成 |
| ソケット誤コード | "0"×32 | exit 1、"Invalid capture code" で拒否 |

出力パス注意: `--out X` 指定時、実出力は `X/whisper-whisper/whisper/<名前>.<hash>.srt` のように
プロファイル名+バックエンド名で二重に掘られる (gravity.pyとengine.py両方がサブフォルダを作る)。仕様として記録、未修正。

## 千里馬側: やったこと (再実行して数値を出した)

| テスト | 結果 (2026-12-12再実行) |
|---|---|
| repoルート `unittest discover` | 50件 OK (1.077秒) |
| `asr/` `unittest discover` | 22件 OK |
| `test_clock_sync.py` (repo外試作) | 18件 OK |
| `bench_synthetic.py` (偽ASR/偽翻訳、実分割) | OK。既知発話末尾3.0/5.5s→audio_end 3.36/5.86s (+0.36s無音尾)、区間確定→表示130/131ms (wall-cross-clock、**アンカー無しのためunquantified**と正しく明示) |
| `validate_bench_cases.py` | OK。48例 (dev24/holdout24、8カテゴリ×6)、全例 ko_verified=false / broadcast_quote=false |
| `clock-sync.patch` クリーン適用 | `git apply --check` OK、適用後 test_bench 31件OK |

- 遅延「約2.3〜6.8秒」は**机上推定のまま**。実機数値はまだ無い。
- 翻訳評価は意味単位集計の枠組み維持 (BENCHMARK/HOLDOUT_PROTOCOL)。自作韓国語は未検証明記、`ko_verified=false` 維持。
- pushしていない。差分はローカルrepo+patchのまま。

## 完了判定表: 何が動いて何が未検証か

| 項目 | 状態 |
|---|---|
| WAV→SRT/VTT/JSON/TXT 配管 | ○ 合成+偽バックエンドで通った |
| PCM stdin→字幕ファイル配管 | ○ 合成で通った (一括投入。実時間ペース未試験) |
| ソケット認証+PCM→字幕配管 | ○ 合成で通った。誤コード拒否も確認 |
| 実モデルでの日本語認識 (SenseVoice/Whisper) | **未検証** (このVMにモデル無し。本人端末前提) |
| MicScope録音データ自体の存在・形式・明瞭さ | **未確認** (「同録できてたで」は本人報告のみ) |
| MicScopeがPCMストリームできるか | **未確認** (本人確認待ち。両対応済み) |
| GRAVITY配信中の同時録音が配信に影響しないか | **未検証** (無音化検知はMicScope側機能とされるが実データ無し) |
| 30分連続試験 | **未実施** |
| 実機遅延 (千里馬2.3〜6.8秒推定の置換) | **未実施** |
| 時計同期の実機RTT/不確かさ | **未実施** |
| 翻訳品質 (意味単位採点) | 枠組みのみ。実採点未実施、ko_verified=false |

## 本人判断が要る点

1. MicScopeの出力形式確認 (`MICSCOPE_5MIN_CHECK.md`、5分) — これで(a)/(b)どちらを本線にするか決まる
2. 実機測定の時期と、コードを端末へ入れる方法: push許可→`bash update.sh` か、patch手コピーか (REAL_DEVICE_RUNBOOK.md)
3. push可否 (親が1回にまとめる前提で、こちらはpushしていない)
