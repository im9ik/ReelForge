r"""
Dub Step 1: har part se
  - audio nikalo
  - Demucs se vocals (dialogue) aur background (music + effects) alag karo
  - Whisper se English transcript (sentence-wise, time ke saath)
  - har line ki pitch (male / female / child pehchanne ke liye)
Output: dub\work\<part>\{audio.wav, vocals.wav, background.wav, transcript.json}

Usage: dub\.venv\Scripts\python.exe dub\prepare.py "output\<video>\*.mp4"
"""
import glob
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import split_video  # noqa: E402  (ending video ki length)
WORK = HERE / "work"
FFMPEG = str(ROOT / "tools" / "ffmpeg" / "ffmpeg.exe")


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def separate(audio: Path, vocals: Path, background: Path):
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    model = get_model("htdemucs")
    model.eval()
    wav, sr = sf.read(str(audio), dtype="float32", always_2d=True)  # (n, 2)
    x = torch.from_numpy(wav.T.copy())
    ref = x.mean(0)
    x = (x - ref.mean()) / (ref.std() + 1e-8)
    with torch.no_grad():
        out = apply_model(model, x[None], split=True, overlap=0.25, shifts=0, progress=False, num_workers=0)[0]
    out = out * (ref.std() + 1e-8) + ref.mean()
    idx = model.sources.index("vocals")
    voc = out[idx]
    bg = out.sum(0) - voc
    sf.write(str(vocals), voc.T.numpy(), sr)
    sf.write(str(background), bg.T.numpy(), sr)


def pitch_hz(y: np.ndarray, sr: int) -> float:
    """Simple autocorrelation F0 (median over voiced frames)."""
    win, hop = int(0.04 * sr), int(0.01 * sr)
    if len(y) < win:
        return 0.0
    energy_thr = 0.25 * np.sqrt(np.mean(y ** 2) + 1e-12)
    lo, hi = int(sr / 500), int(sr / 70)
    f0s = []
    for s in range(0, len(y) - win, hop):
        f = y[s:s + win] * np.hanning(win)
        if np.sqrt(np.mean(f ** 2)) < energy_thr:
            continue
        ac = np.correlate(f, f, mode="full")[win - 1:]
        if ac[0] <= 0:
            continue
        seg = ac[lo:hi]
        k = int(np.argmax(seg)) + lo
        if ac[k] / ac[0] > 0.45:
            f0s.append(sr / k)
    return float(np.median(f0s)) if len(f0s) >= 5 else 0.0


def transcribe(vocals16: Path, model):
    audio16, _ = sf.read(str(vocals16), dtype="float32")  # array do, PyAV ki zaroorat nahi
    segs, _ = model.transcribe(audio16, language="en", vad_filter=True, word_timestamps=True,
                               condition_on_previous_text=False, beam_size=5)
    words = []
    for seg in segs:
        for w in seg.words or []:
            s, e = w.start, w.end
            e = min(e, s + 1.2)  # ek shabd 1.2s se lamba nahi (Whisper kabhi-kabhi khinch deta hai)
            words.append((s, e, w.word))
    lines, cur = [], []

    def flush():
        text = "".join(x[2] for x in cur).strip()
        if text:
            lines.append({"start": round(cur[0][0], 2), "end": round(cur[-1][1], 2), "en": text,
                          "words": [[round(a, 2), round(b, 2), t.strip()] for a, b, t in cur]})
        cur.clear()

    for i, w in enumerate(words):
        if cur:
            gap = w[0] - cur[-1][1]
            dur = w[1] - cur[0][0]
            if gap > 0.45 or dur > 7.0 or len(cur) >= 16:
                flush()
        cur.append(w)
        if w[2].strip().endswith((".", "?", "!")):
            flush()
    if cur:
        flush()
    # bahut chhoti lines (ek hi saans) ko agli se jod do agar gap < 0.25s
    merged = []
    for ln in lines:
        if merged and ln["start"] - merged[-1]["end"] < 0.25 and len(merged[-1]["en"].split()) <= 2:
            merged[-1]["en"] += " " + ln["en"]
            merged[-1]["end"] = ln["end"]
            merged[-1]["words"] += ln["words"]
        else:
            merged.append(ln)
    return merged


def vad_regions(v16: Path):
    """earshot VAD: vocals mein jahan-jahan koi bol raha hai (16 ms frames)."""
    import earshot
    y, sr = sf.read(str(v16), dtype="float32")
    det = earshot.Detector()
    hop = 256
    probs = np.array([det.predict_f32(np.ascontiguousarray(y[i:i + hop]))
                      for i in range(0, len(y) - hop, hop)], dtype=np.float32)
    on = probs > 0.5
    regions, start = [], None
    for i, v in enumerate(on):
        t = i * hop / sr
        if v and start is None:
            start = t
        elif not v and start is not None:
            regions.append([start, t])
            start = None
    if start is not None:
        regions.append([start, len(on) * hop / sr])
    merged = []
    for r in regions:
        if merged and r[0] - merged[-1][1] < 0.3:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    return [[round(a, 2), round(b, 2)] for a, b in merged if b - a >= 0.25]


def main():
    files = sorted(Path(p) for a in sys.argv[1:] for p in glob.glob(a))
    if not files:
        sys.exit("Koi part nahi mila.")
    from faster_whisper import WhisperModel
    whisper = None
    for f in files:
        d = WORK / f.stem
        d.mkdir(parents=True, exist_ok=True)
        audio, voc, bg = d / "audio.wav", d / "vocals.wav", d / "background.wav"
        # sirf kahani ka hissa: aakhir mein judi ending video (channel intro) dub nahi hoti
        vdur = split_video.get_duration(f) - split_video.outro_seconds(f)
        # suraksha: part dobara bana (length badli) to purana kaam match nahi karega -> dobara karo
        if audio.exists():
            adur = sf.info(str(audio)).duration
            if vdur and abs(vdur - adur) > 0.3:
                log(f"{f.stem}: part badal gaya ({adur:.1f}s -> {vdur:.1f}s), purana kaam dobara kar raha hoon")
                for name in ("audio.wav", "vocals.wav", "background.wav", "transcript.json", "vad.json",
                             "hindi_mix.wav"):
                    (d / name).unlink(missing_ok=True)
                if (d / "hindi.json").exists():
                    (d / "hindi.json").replace(d / "hindi.old.json")
        if not audio.exists():
            subprocess.run([FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-t", f"{vdur:.3f}",
                            "-i", str(f), "-vn", "-ac", "2", "-ar", "44100", str(audio)], check=True,
                           stdin=subprocess.DEVNULL)
        if not (voc.exists() and bg.exists()):
            log(f"{f.stem}: dialogue / background alag kar raha hoon (Demucs)...")
            t0 = time.time()
            separate(audio, voc, bg)
            log(f"{f.stem}: Demucs done in {time.time() - t0:.0f}s")
        tj, vj = d / "transcript.json", d / "vad.json"
        v16 = d / "vocals16.wav"
        if not (tj.exists() and vj.exists()):
            subprocess.run([FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(voc),
                            "-ac", "1", "-ar", "16000", str(v16)], check=True)
        if not vj.exists():
            log(f"{f.stem}: speech regions (earshot VAD)...")
            vj.write_text(json.dumps(vad_regions(v16)), encoding="utf-8")
        if not tj.exists():
            log(f"{f.stem}: English transcript (Whisper)...")
            if whisper is None:
                whisper = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
            lines = transcribe(v16, whisper)
            y, sr = sf.read(str(v16), dtype="float32")
            for i, ln in enumerate(lines, 1):
                ln["id"] = i
                ln["pitch"] = round(pitch_hz(y[int(ln["start"] * sr):int(ln["end"] * sr)], sr))
            tj.write_text(json.dumps(lines, indent=1, ensure_ascii=False), encoding="utf-8")
            log(f"{f.stem}: {len(lines)} lines")
        v16.unlink(missing_ok=True)
    log("Prepare done.")


if __name__ == "__main__":
    main()
