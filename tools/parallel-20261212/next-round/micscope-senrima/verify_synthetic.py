#!/usr/bin/env python3
"""合成検証 (実機・実モデル・実放送ではない)。
このVMにはSenseVoice/Whisperモデルが無いため、偽whisper-cliを注入して
配管(ffmpeg変換->チャンク->JSON/TXT/SRT/VTT生成、PCM stdin、ソケット認証)だけを検証する。
認識精度・実機遅延の数値ではない。
使い方: python3 verify_synthetic.py [repoパス]
"""
import json, math, os, random, socket, subprocess, sys, tempfile, time, wave
from pathlib import Path

REPO = Path(sys.argv[1] if len(sys.argv) > 1 else
            Path(__file__).resolve().parents[1] / "repo").resolve()
FAKE_TEXT = "合成テスト発話"  # 偽バックエンドの固定出力。実認識結果ではない

def synth_pcm(rate=16000, channels=1):
    """1s無音+2sノイズ+1s無音+2sノイズ+1s無音 = 7s。seed固定。"""
    rng = random.Random(42)
    frames = []
    for kind, sec in [("sil",1),("noise",2),("sil",1),("noise",2),("sil",1)]:
        for _ in range(int(rate*sec)):
            v = 0 if kind == "sil" else rng.randint(-9000, 9000)
            frames += [v] * channels
    return b"".join(int(v).to_bytes(2, "little", signed=True) for v in frames)

def write_wav(path, rate, channels):
    with wave.open(str(path), "wb") as w:
        w.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        w.writeframes(synth_pcm(rate, channels))

FAKE_WHISPER = '''#!/usr/bin/env python3
import json, sys, wave
args = sys.argv[1:]
src = args[args.index("-f")+1]; out = args[args.index("-of")+1]
with wave.open(src) as w: dur_ms = int(w.getnframes()/w.getframerate()*1000)
json.dump({"transcription":[{"offsets":{"from":0,"to":dur_ms},
  "text":"合成テスト発話"}]}, open(out+".json","w",encoding="utf-8"), ensure_ascii=False)
'''

def main():
    results = {}
    with tempfile.TemporaryDirectory(prefix="micscope-synth-") as td:
        td = Path(td)
        fake = td/"whisper-cli"; fake.write_text(FAKE_WHISPER); fake.chmod(0o755)
        model = td/"fake-model.bin"; model.write_bytes(b"fake")
        env = {**os.environ, "ASR_WHISPER_BIN": str(fake),
               "ASR_WHISPER_MODEL": str(model), "CHOLLIMA_DIR": str(REPO)}
        bridge = Path(__file__).resolve().parent/"micscope_bridge.sh"

        # (a) ファイル経路: MicScope想定の48kHzステレオWAV (形式未知への耐性)
        wav48 = td/"micscope-like-48k-stereo.wav"; write_wav(wav48, 48000, 2)
        t0 = time.monotonic()
        p = subprocess.run(["bash", str(bridge), str(wav48), "--profile", "whisper",
                            "--out", str(td/"out-file")],
                           capture_output=True, text=True, env=env, timeout=120)
        results["file_route"] = {"exit": p.returncode,
                                 "wall_s": round(time.monotonic()-t0, 2),
                                 "tail": p.stdout.strip().splitlines()[-8:]}
        assert p.returncode == 0, p.stdout + p.stderr
        outs = {e: list((td/"out-file").rglob(f"*.{e}")) for e in ("json","txt","srt","vtt")}
        outs["json"] = [f for f in outs["json"] if "checkpoint" not in f.name]
        assert all(outs[e] for e in outs), outs
        state = json.loads(outs["json"][0].read_text(encoding="utf-8"))
        srt = outs["srt"][0].read_text(encoding="utf-8")
        vtt = outs["vtt"][0].read_text(encoding="utf-8")
        results["file_route"].update(
            audio_seconds=state["audio_seconds"], segments=len(state["segments"]),
            complete=state["complete"], srt_has_arrow="-->" in srt,
            vtt_header=vtt.startswith("WEBVTT"), fake_text_in_txt=FAKE_TEXT in
            outs["txt"][0].read_text(encoding="utf-8"))

        # (a2) --check 経路
        p = subprocess.run(["bash", str(bridge), "--check", str(wav48)],
                           capture_output=True, text=True, env=env, timeout=60)
        results["check_route"] = {"exit": p.returncode,
                                  "saw_48k": "48000Hz 2ch" in p.stdout}
        assert p.returncode == 0 and results["check_route"]["saw_48k"], p.stdout

        # (b1) PCM stdin経路: 16k mono s16le を一括投入 (実時間ペースではない)
        pcm = synth_pcm(16000, 1)
        t0 = time.monotonic()
        p = subprocess.run([sys.executable, str(REPO/"asr/gravity_live.py"),
                            "--stdin", "--backend", "whisper", "--out", str(td/"out-stdin")],
                           input=pcm, capture_output=True, env=env, timeout=120)
        live = sorted((td/"out-stdin").rglob("live.jsonl"))
        rows = [json.loads(l) for l in live[0].read_text(encoding="utf-8").splitlines()] if live else []
        segs = [s for r in rows for s in r.get("segments", [])]
        results["pcm_stdin_route"] = {
            "exit": p.returncode, "wall_s": round(time.monotonic()-t0, 2),
            "pcm_seconds": len(pcm)/32000, "jsonl_rows": len(rows),
            "segments": len(segs),
            "boundaries": [r.get("boundary") for r in rows],
            "seg_times": [[s["start"], s["end"]] for s in segs]}
        assert p.returncode == 0 and segs, (p.stdout, p.stderr, results)

        # (b2) ソケット経路: 127.0.0.1:18768 + 32桁コード -> PCM
        proc = subprocess.Popen([sys.executable, str(REPO/"asr/gravity_live.py"),
                                 "--backend", "whisper", "--out", str(td/"out-sock")],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, env=env)
        code = None
        for line in proc.stdout:
            if line.startswith("Capture code:"):
                code = line.split()[-1].strip(); break
        assert code and len(code) == 32, code
        with socket.create_connection(("127.0.0.1", 18768), timeout=5) as s:
            s.sendall(code.encode()); s.sendall(pcm)
        out, _ = proc.communicate(timeout=120)
        live = sorted((td/"out-sock").rglob("live.srt"))
        results["socket_route"] = {"exit": proc.returncode, "code_len": len(code),
                                   "srt_exists": bool(live),
                                   "srt_bytes": live[0].stat().st_size if live else 0}
        assert proc.returncode == 0 and live and live[0].stat().st_size > 0, out

        # (b3) 誤コード拒否
        proc = subprocess.Popen([sys.executable, str(REPO/"asr/gravity_live.py"),
                                 "--backend", "whisper", "--out", str(td/"out-bad")],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, env=env)
        for line in proc.stdout:
            if line.startswith("Capture code:"): break
        with socket.create_connection(("127.0.0.1", 18768), timeout=5) as s:
            s.sendall(b"0"*32)
        out, _ = proc.communicate(timeout=60)
        results["socket_wrong_code"] = {"exit": proc.returncode,
                                        "rejected": "Invalid capture code" in out}
        assert proc.returncode != 0 and results["socket_wrong_code"]["rejected"], out

    print(json.dumps(results, ensure_ascii=False, indent=2))
    print("SYNTHETIC VERIFY OK (偽バックエンド。認識精度・実機遅延ではない)")

if __name__ == "__main__":
    main()
