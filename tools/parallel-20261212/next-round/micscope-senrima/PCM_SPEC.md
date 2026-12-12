# MicScope → gravity_live.py PCM接続仕様

MicScopeがPCMストリーム出力できる場合の直結仕様。受信側は既存 `asr/gravity_live.py`。
**合成PCMでの配管検証済み (verify_synthetic.py)。MicScope実機との接続は未検証。**

## 音声フォーマット (必須)

| 項目 | 値 |
|---|---|
| サンプルレート | 16000 Hz |
| チャンネル | 1 (mono) |
| サンプル形式 | signed 16bit little-endian (s16le)、ヘッダ無し生PCM |
| バイトレート | 32000 bytes/秒 |
| 送出単位 | 任意 (受信側は20ms=640bytes単位で読む。640bytes刻みが素直) |
| 無音 | 送り続けること。無音を止めると時刻がずれる (時刻は受信サンプル数基準) |

MicScope内部が48kHzステレオ等なら、送信前に16kHz monoへ変換が必要。
変換できない場合はファイル経路 (a) を使う。受信側に変換機能は無い。

## 接続方法A: ソケット (同一端末、推奨)

```sh
# Termux側 (先に起動)
cd ~/chollima
python asr/gravity_live.py            # 既定SenseVoice常駐、6秒チャンク上限
# python asr/gravity_live.py --backend whisper   # Whisper、6秒
# python asr/gravity_live.py --backend qnn       # NPU、5秒
```

1. 起動すると `Capture code: <32桁16進>` と表示され、127.0.0.1:18768 で待受 (接続は1回だけ)
2. 送信側は 127.0.0.1:18768 へTCP接続し、**最初にコード32バイト (ASCII、改行なし)** を送る
3. 続けて生PCMを流し続ける。ヘッダ・長さプレフィックスは付けない
4. 終了は接続を閉じる。それで字幕ファイルが確定する
5. コードが違うと即切断され `Invalid capture code` で終了する (合成検証済み)
6. コードは起動ごとに変わる。固定コードや再接続は現仕様に無い
   (切断したら gravity_live.py を再起動して新しいコードで繋ぎ直す)

## 接続方法B: stdinパイプ

```sh
<PCMを標準出力するコマンド> | python asr/gravity_live.py --stdin --backend whisper
# 例: ffmpegでファイル/デバイスから変換して流す場合
ffmpeg -i input.wav -ac 1 -ar 16000 -f s16le pipe:1 | python asr/gravity_live.py --stdin
```

## 出力

`~/gravity-live/gravity-日時-乱数/` (0700) に逐次書き込み:

- `live.jsonl` — 区間ごとの生行 (audio_start/end、boundary、処理時間、計装時刻、segments)
- `live.txt` — `[HH:MM:SS,mmm] テキスト`
- `live.srt` / `live.vtt` — 字幕。時刻はPCM受信開始からの経過秒
- `engine.log` — ASRエンジンのstderr
- 原音は保存されない。録音も要るならMicScope側のWAV保存と併用する

分割仕様: 無音約360msで発話区間を閉じる (pause)、上限6秒 (QNNは5秒) で強制切断 (limit)。
認識が追いつかない場合は音声を欠落としてJSONLと画面に明示する (黙って捨てない)。
字幕時刻は発話区間単位で、単語単位ではない。

## チャッピー (MicScope側) への依頼文面として使える最小仕様

> 録音中の音声を、16kHz mono s16le生PCMとして 127.0.0.1:18768 へTCP送信する機能がほしい。
> 接続直後に32桁コード (ASCII) を送り、以降PCMを流し続ける。無音区間も送る。
> 送信先ポートとコードは設定画面で入力できる形。WAV保存とは同時でよい。

## 未検証

- MicScopeがこの送信をできるか自体が未確認 (5分確認手順参照)
- 実時間ペースでの長時間 (30分) 連続、認識遅延、欠落率
- GRAVITY配信と同一端末で同時実行した時のマイク競合・無音化・発熱
