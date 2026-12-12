#!/usr/bin/env bash
# MicScope 配信後WAV -> 千里馬 gravity.sh -> JSON/TXT/SRT/VTT
# 使い方:
#   bash micscope_bridge.sh                 # よくある保存先から最新録音を自動選択
#   bash micscope_bridge.sh /path/to/rec.wav
#   bash micscope_bridge.sh --check [file]  # 文字起こしせず、ファイル形式とASR準備だけ確認
#   bash micscope_bridge.sh file.wav --profile whisper   # fast(既定)/whisper/npu
# 環境変数: CHOLLIMA_DIR=千里馬repoの場所 (既定: ~/chollima, 次にこのスクリプトの ../../repo)
set -euo pipefail

PROFILE="fast"; CHECK=0; INPUT=""; OUT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --check) CHECK=1; shift ;;
    --profile) PROFILE="$2"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) INPUT="$1"; shift ;;
  esac
done

# --- repo を探す ---
REPO=""
for d in "${CHOLLIMA_DIR:-}" "$HOME/chollima" "$(cd "$(dirname "$0")/../.." 2>/dev/null && pwd)/repo" "$(cd "$(dirname "$0")" && pwd)"; do
  if [ -n "$d" ] && [ -f "$d/gravity.sh" ]; then REPO="$d"; break; fi
done
[ -n "$REPO" ] || { echo "NG: gravity.sh が見つからない。CHOLLIMA_DIR=/path/to/chollima bash $0 ..." >&2; exit 2; }
echo "repo: $REPO"

# --- 入力ファイル決定 (引数なし=最新録音) ---
if [ -z "$INPUT" ]; then
  echo "録音候補を探しています (MicScopeの保存先が未確認のため複数箇所)..."
  INPUT="$(python3 - <<'PY'
import os, glob
roots = [os.path.expanduser(p) for p in (
    "~/storage/shared/Documents", "~/storage/shared/Download",
    "~/storage/shared/Music", "~/storage/shared/Recordings",
    "~/storage/shared/Android/data", "~/gravity-live", "~")]
cands = []
for r in roots:
    for pat in ("*.wav", "*.m4a", "*.mp3", "*.aac", "*.flac", "*.ogg", "*.opus"):
        cands += glob.glob(os.path.join(r, "**", pat), recursive=True)
cands = [c for c in cands if os.path.isfile(c)]
cands.sort(key=os.path.getmtime, reverse=True)
for c in cands[:5]:
    import time
    print(f"# 候補 {time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(c)))} {os.path.getsize(c)}B {c}", flush=True)
print(cands[0] if cands else "")
PY
)"
  # 上の #候補 行を表示し、最後の行を採用
  echo "$INPUT" | grep '^# ' || true
  INPUT="$(echo "$INPUT" | tail -n 1)"
  [ -n "$INPUT" ] || { echo "NG: 録音ファイルが見つからない。パスを直接渡してください: bash $0 /path/to/rec.wav" >&2; exit 2; }
fi
[ -f "$INPUT" ] || { echo "NG: ファイルが無い: $INPUT" >&2; exit 2; }
echo "入力: $INPUT ($(wc -c < "$INPUT") bytes)"

# --- 形式プローブ (WAVヘッダ / ffmpeg) ---
python3 - "$INPUT" <<'PY'
import sys, wave, contextlib
p = sys.argv[1]
try:
    with contextlib.closing(wave.open(p)) as w:
        n, rate, ch, width = w.getnframes(), w.getframerate(), w.getnchannels(), w.getsampwidth()
        print(f"WAV: {rate}Hz {ch}ch {width*8}bit 長さ{n/rate:.1f}秒")
        if rate != 16000 or ch != 1:
            print("  -> 16kHz monoでなくてもOK。gravity.sh側でffmpegが変換する。")
except Exception as e:
    print(f"WAVヘッダでは読めない ({e})。m4a等ならffmpeg変換で処理される。壊れたWAVならここで止める判断材料。")
PY
if command -v ffmpeg >/dev/null; then
  ffmpeg -hide_banner -i "$INPUT" 2>&1 | grep -E 'Duration|Audio:' || true
else
  echo "ffmpeg無し: pkg install ffmpeg が必要"
fi
# gravity.sh は `python` を呼ぶ。python3しか無い環境ではシムを噛ませる
if ! command -v python >/dev/null && command -v python3 >/dev/null; then
  SHIM="$(mktemp -d)"; ln -s "$(command -v python3)" "$SHIM/python"
  export PATH="$SHIM:$PATH"; echo "(python->python3 シム適用)"
fi

if [ "$CHECK" = 1 ]; then
  echo "--- ASR準備確認 (doctor) ---"
  (cd "$REPO" && python3 asr/engine.py doctor) || echo "doctor NG: 上の ready:false が不足分 (モデル/バイナリ未配置)"
  echo "確認のみで終了。文字起こしは --check なしで実行。"
  exit 0
fi

# --- 文字起こし実行 ---
ARGS=("$INPUT" --profile "$PROFILE")
[ -n "$OUT" ] && ARGS+=(--out "$OUT")
echo "実行: bash $REPO/gravity.sh ${ARGS[*]}"
bash "$REPO/gravity.sh" "${ARGS[@]}"

# --- 出力確認 (SRT/VTT/JSON/TXT が揃ったか) ---
OUTDIR="${OUT:-$HOME/storage/shared/Documents/gravity-transcripts}"
[ -d "$OUTDIR" ] || OUTDIR="$HOME/gravity-transcripts"
echo "--- 出力確認: $OUTDIR ---"
python3 - "$OUTDIR" <<'PY'
import os, glob, sys, json
root = sys.argv[1]
found = {}
for ext in ("json", "txt", "srt", "vtt"):
    fs = sorted(glob.glob(os.path.join(root, "**", f"*.{ext}"), recursive=True),
                key=os.path.getmtime, reverse=True)
    fs = [f for f in fs if "checkpoint" not in f]
    found[ext] = fs[0] if fs else None
    print(f"{ext}: {found[ext] or '無し'} ({os.path.getsize(found[ext]) if found[ext] else 0}B)")
missing = [k for k, v in found.items() if not v]
if found["json"]:
    d = json.load(open(found["json"], encoding="utf-8"))
    segs = d.get("segments", [])
    print(f"セグメント数: {len(segs)} / 音声{d.get('audio_seconds')}秒 / complete={d.get('complete')}")
if found["txt"]:
    print("--- txt 先頭 ---")
    print("".join(open(found["txt"], encoding="utf-8").readlines()[:5]))
sys.exit(1 if missing else 0)
PY
echo "完了。SRT/VTTは動画編集・字幕表示にそのまま使える。"
