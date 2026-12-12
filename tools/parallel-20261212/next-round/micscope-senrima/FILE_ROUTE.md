# (a) 配信後WAV → 字幕 手順 (そのまま実行用)

前提: Termuxに千里馬repo (`~/chollima`) とffmpeg、ASRモデル配置済み。
モデル未配置なら先に `cd ~/chollima && python asr/engine.py doctor` で不足を確認。

```sh
# 1. 形式と準備だけ確認 (文字起こししない)
bash micscope_bridge.sh --check

# 2. 最新録音を自動選択して文字起こし (fast=常駐SenseVoice優先)
bash micscope_bridge.sh

# ファイルを明示する場合 / Whisperで精度寄りにする場合
bash micscope_bridge.sh ~/storage/shared/Documents/録音.wav
bash micscope_bridge.sh ~/storage/shared/Documents/録音.wav --profile whisper
```

- 出力: `~/storage/shared/Documents/gravity-transcripts/` 配下
  (プロファイル/バックエンド別サブフォルダの中) に JSON / TXT / SRT / VTT。
  実行末尾に4形式のパスとセグメント数が表示される。欠けたら非0終了。
- 元録音は変更されない。途中で止めても15秒チェックポイントから再開できる
  (同じコマンド再実行。入力や設定を変えたら `--restart` 相当が必要な場合は
  gravity.sh へ直接渡す: `bash ~/chollima/gravity.sh <file> --restart`)。
- SenseVoiceの字幕時刻はチャンク単位の概算。Whisperはセグメント時刻。
  切り抜きの字幕合わせにはWhisper経路の方が時刻が細かい。
- 相談パートを含む配信の文字起こしは公開物に使わない (端末内に留める)。

未検証: 実モデルでの速度・精度、長時間 (1時間超) 録音、MicScope実ファイルの形式。
合成WAV+偽バックエンドでの配管検証のみ済み (README参照)。
