r"""
Dub Step 2: hindi.json se Hindi awaaz bana kar video mein lagao.
  - har line ke speaker / type ke hisaab se awaaz (male, female, child, old, crowd = bheed...)
  - line ko original time slot mein fit karna (zaroorat ho to thoda tez)
  - original line jitni zor se boli gayi thi, Hindi bhi utni hi zor se
  - background music + sound effects original wale; bina-shabd ki awaazein (cheekh, hansi) bhi rehti hain
Output: dub\output\<part>_hindi.mp4 + <part>_hindi.srt

Usage: dub\.venv\Scripts\python.exe dub\render.py "output\<video>\*.mp4"
"""
import asyncio
import glob
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parent.parent))
import openverse  # noqa: E402
import split_video  # noqa: E402  (logo helpers)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WORK = HERE / "work"
import paths  # noqa: E402

OUT = paths.OUT_DUB
TTS_CACHE = WORK / "tts_cache"
FFMPEG = str(ROOT / "tools" / "ffmpeg" / "ffmpeg.exe")
SR = 44100
MAX_SPEED = 1.35


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def voice_for(line, cfg):
    sp = line.get("speaker", "")
    if sp in cfg["characters"]:
        return cfg["characters"][sp]
    return cfg["types"].get(line.get("type", "male"), cfg["types"]["male"])


async def tts_one(text, v, sem, retries=4):
    import edge_tts
    key = hashlib.md5(f"{text}|{v['voice']}|{v['pitch']}|{v['rate']}".encode()).hexdigest()
    mp3 = TTS_CACHE / f"{key}.mp3"
    if mp3.exists() and mp3.stat().st_size > 500:
        return mp3
    async with sem:
        for attempt in range(retries):
            try:
                c = edge_tts.Communicate(text, v["voice"], rate=f"{v['rate']:+d}%", pitch=f"{v['pitch']:+d}Hz")
                await asyncio.wait_for(c.save(str(mp3)), timeout=60)
                if mp3.stat().st_size > 500:
                    return mp3
            except Exception as e:
                if attempt == retries - 1:
                    raise RuntimeError(f"TTS fail: {text[:40]} ({e})")
                await asyncio.sleep(2 + attempt * 3)
    return mp3


def decode(path: Path) -> np.ndarray:
    """Audio file -> mono float32 @ SR. Process ke andar hi (har line par ffmpeg chalana bahut dheema tha)."""
    import torch
    import torchaudio.functional as AF
    y, sr = sf.read(str(path), dtype="float32", always_2d=True)
    y = y.mean(1)
    if sr != SR:
        y = AF.resample(torch.from_numpy(y.copy()), sr, SR).numpy()
    y = np.ascontiguousarray(y, dtype=np.float32)
    # TTS ke shuru/aakhir ki khamoshi hatao
    nz = np.where(np.abs(y) > 0.01)[0]
    if len(nz):
        y = y[max(0, nz[0] - int(0.02 * SR)): nz[-1] + int(0.05 * SR)]
    return y


CROWD_SFX = {"murmur": "crowd murmur", "cheer": "crowd cheering", "gasp": "crowd gasp", "angry": "angry crowd shouting"}
_sfx_cache = {}
USED_SFX = set()


def crowd_bed(kind: str, seconds: float) -> np.ndarray:
    """Openverse se asli bheed ki awaaz (CC0/CC-BY), line ki length jitni, fade ke saath."""
    q = CROWD_SFX.get(kind, CROWD_SFX["murmur"])
    if q not in _sfx_cache:
        try:
            files = openverse.get_sfx(q, 1)
            _sfx_cache[q] = (decode(files[0]), files[0]) if files else (None, None)
        except Exception as e:
            print(f"  Openverse ({q}) nahi mila: {e}")
            _sfx_cache[q] = (None, None)
    y, path = _sfx_cache[q]
    if y is None or len(y) < SR:
        return np.zeros(0, dtype=np.float32)
    USED_SFX.add(path)
    need = int(seconds * SR)
    reps = int(np.ceil(need / len(y)))
    out = np.tile(y, reps)[:need].copy()
    f = min(int(0.4 * SR), need // 3)
    if f > 0:
        out[:f] *= np.linspace(0, 1, f)
        out[-f:] *= np.linspace(1, 0, f)
    return out


def rms(x):
    return float(np.sqrt(np.mean(x ** 2) + 1e-12))


def srt_time(t):
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s % 1) * 1000):03d}"


async def build_part(video: Path, cfg):
    d = WORK / video.stem
    lines = json.loads((d / "hindi.json").read_text(encoding="utf-8"))
    lines = [l for l in lines if l.get("hi", "").strip()]
    bg, _ = sf.read(str(d / "background.wav"), dtype="float32", always_2d=True)
    voc, _ = sf.read(str(d / "vocals.wav"), dtype="float32", always_2d=True)
    n = len(bg)
    log(f"{video.stem}: {len(lines)} Hindi lines ki awaaz bana raha hoon...")

    def voices_of(ln, extra_rate=0):
        vs = cfg["crowd"] if ln.get("type") == "crowd" else [voice_for(ln, cfg)]
        return [{**v, "rate": int(v["rate"]) + extra_rate} for v in vs]

    def assemble(ln, mp3s, vs):
        if ln.get("type") != "crowd":
            return decode(mp3s[0])
        clips = [decode(m) for m in mp3s]
        L = max(len(c) for c in clips) + int(0.3 * SR)
        y = np.zeros(L, dtype=np.float32)
        for c, v in zip(clips, vs):
            off = int(v.get("delay", 0) * SR)
            y[off:off + len(c)] += c[:L - off] * 0.55
        e = int(0.09 * SR)  # halka echo = bheed / hall ka ehsaas
        y[e:] += 0.35 * y[:-e]
        return y

    async def synth(ln, extra_rate=0):
        vs = voices_of(ln, extra_rate)
        return vs, await asyncio.gather(*[tts_one(ln["hi"], v, sem) for v in vs])

    sem = asyncio.Semaphore(6)
    slots = []
    for i, ln in enumerate(lines):
        nxt = lines[i + 1]["start"] if i + 1 < len(lines) else ln["start"] + 30
        slots.append(max(0.4, min(nxt, max(ln["end"] + 0.8, ln["start"] + 0.4)) - ln["start"] - 0.05))

    first = await asyncio.gather(*[synth(ln) for ln in lines])
    clips = [assemble(ln, mp3s, vs) for ln, (vs, mp3s) in zip(lines, first)]
    # jo line apne slot se lambi hai: TTS se hi tez bulwao (natural awaaz, ffmpeg stretch nahi)
    redo = {}
    for i, (ln, y) in enumerate(zip(lines, clips)):
        speed = len(y) / SR / slots[i]
        if speed > 1.03:
            redo[i] = int(np.ceil((min(MAX_SPEED, speed) - 1) * 100)) + 3
    if redo:
        log(f"{video.stem}: {len(redo)} lambi lines ko thoda tez bulwa raha hoon...")
        again = await asyncio.gather(*[synth(lines[i], r) for i, r in redo.items()])
        for i, (vs, mp3s) in zip(redo, again):
            clips[i] = assemble(lines[i], mp3s, vs)

    # original dialogue ka loudness reference
    ref_levels = [rms(voc[int(l["start"] * SR):int(l["end"] * SR)].mean(1)) for l in lines]
    med_ref = float(np.median([r for r in ref_levels if r > 1e-4] or [0.05]))

    track = np.zeros(n, dtype=np.float32)
    keep = np.ones(n, dtype=np.float32)  # original vocals jahan line nahi hai (cheekh, hansi)
    for i, (ln, y) in enumerate(zip(lines, clips)):
        start = ln["start"]
        y = y.copy()
        if ln.get("type") == "crowd":
            bed = crowd_bed(ln.get("sfx", "murmur"), len(y) / SR + 1.0)
            if len(bed):
                bed *= 0.6 * rms(y) / rms(bed)
                y = np.concatenate([y, np.zeros(len(bed) - len(y), np.float32)]) + bed
        # loudness: original line jaisa (shout -> zor se, whisper -> dheere), +-6 dB tak
        ref = ref_levels[i] if ref_levels[i] > 1e-4 else med_ref
        target = med_ref * np.clip(ref / med_ref, 0.5, 2.0)
        y = y * (target / rms(y)) * 1.15
        a = int(start * SR)
        b = min(n, a + len(y))
        fi, fo = min(int(0.015 * SR), len(y) // 4), min(int(0.04 * SR), len(y) // 4)  # click na aaye
        if fi > 0:
            y[:fi] *= np.linspace(0, 1, fi)
            y[-fo:] *= np.linspace(1, 0, fo)
        track[a:b] += y[:b - a]
        ka, kb = max(0, int((ln["start"] - 0.12) * SR)), min(n, int((ln["end"] + 0.15) * SR))
        keep[ka:kb] = 0.0

    # earshot VAD: jahan bolna hai par koi line nahi (Whisper se chhoot gaya) -> English leak na ho
    vad_file = d / "vad.json"
    if vad_file.exists():
        muted = 0
        for a_, b_ in json.loads(vad_file.read_text(encoding="utf-8")):
            covered = any(l["start"] - 0.3 < b_ and l["end"] + 0.3 > a_ for l in lines)
            if not covered and b_ - a_ >= 0.6:
                keep[int(a_ * SR):int(b_ * SR)] = 0.0
                muted += 1
        log(f"{video.stem}: {muted} bina-transcript wale speech hisse mute kiye (earshot)")

    # keep-mask ko smooth karo (click na aaye)
    k = int(0.05 * SR)
    c = np.concatenate([[0.0], np.cumsum(keep, dtype=np.float64)])
    pad = k // 2
    lo = np.clip(np.arange(n) - pad, 0, n)
    hi = np.clip(np.arange(n) + (k - pad), 0, n)
    keep = ((c[hi] - c[lo]) / np.maximum(hi - lo, 1)).astype(np.float32)
    leftover = voc * (keep[:, None] * 0.8)
    mix = bg + leftover + np.repeat(track[:, None], 2, axis=1)
    peak = np.max(np.abs(mix))
    if peak > 0.98:
        mix *= 0.98 / peak
    mix_wav = d / "hindi_mix.wav"
    sf.write(str(mix_wav), mix, SR)

    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{video.stem}_hindi.mp4"
    # Video = [kahani + Hindi awaaz + logo] + [ending video apni awaaz ke saath]
    # - logo: split ke waqt laga tha to dobara nahi
    # - ending: split ke waqt judi thi to part ka wahi aakhri hissa, warna logo folder se
    sv = split_video
    w, h, fps = sv.video_info(video)
    main_len = len(mix) / SR
    tail = sv.outro_seconds(video)
    cmd = [FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
           "-t", f"{main_len:.3f}", "-i", str(video), "-i", str(mix_wav)]
    idx, logo_in, ov, oa, scale = 2, None, None, None, True
    logo = sv.find_logo()
    logo_done = sv.has_logo(video)
    if logo and not logo_done:
        cmd += ["-loop", "1", "-t", f"{main_len:.3f}", "-i", str(sv.logo_png_for(logo, w))]
        logo_in, idx = f"{idx}:v", idx + 1
        log(f"{video.stem}: logo laga raha hoon")
    outro_len = 0.0
    if tail:
        cmd += ["-ss", f"{main_len:.3f}", "-i", str(video)]
        ov, oa, scale, outro_len = f"{idx}:v", f"{idx}:a", False, tail
    else:
        outro = sv.find_outro(h > w)
        if outro:
            cmd += ["-i", str(outro)]
            ov, oa, outro_len = f"{idx}:v", f"{idx}:a", sv.get_duration(outro)
            log(f"{video.stem}: aakhir mein ending video jod raha hoon ({outro.name})")
    fc = sv.finish_filter(w, h, fps, "0:v", "1:a", logo_in, ov, oa,
                          main_a_extra=",loudnorm=I=-15:TP=-1.5:LRA=12", outro_scale=scale)
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]", *sv.ENCODE,
            "-metadata", f"comment={sv.make_tag(bool(logo) or logo_done, outro_len)}",
            "-metadata:s:a:0", "language=hin", str(out)]
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
    with open(OUT / f"{video.stem}_hindi.srt", "w", encoding="utf-8") as fh:
        for i, ln in enumerate(lines, 1):
            fh.write(f"{i}\n{srt_time(ln['start'])} --> {srt_time(max(ln['end'], ln['start'] + 1.0))}\n{ln['hi']}\n\n")
    # sfxwright se mix ka quality check (clipping, DC, clicks) - sirf report, rokta nahi
    sfx = ROOT / "tools" / "sfxwright" / "skills" / "sfxwright" / "scripts" / "sfx.py"
    if sfx.exists():
        r = subprocess.run([sys.executable, str(sfx), "check", "--json", str(mix_wav)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        (OUT / f"{video.stem}_qa.json").write_text(r.stdout or r.stderr, encoding="utf-8")
        log(f"{video.stem}: sfxwright QA -> {video.stem}_qa.json")
    log(f"{video.stem}: done -> {out}")


def main():
    cfg = json.loads((HERE / "voices.json").read_text(encoding="utf-8"))
    TTS_CACHE.mkdir(parents=True, exist_ok=True)
    files = sorted(Path(p) for a in sys.argv[1:] for p in glob.glob(a))
    files = [f for f in files if (WORK / f.stem / "hindi.json").exists()]
    if not files:
        sys.exit("Koi part taiyaar nahi (hindi.json nahi mila).")
    for f in files:
        asyncio.run(build_part(f, cfg))
    if USED_SFX:
        with open(OUT / "CREDITS.txt", "w", encoding="utf-8") as fh:
            fh.write("Sound effects (Openverse):\n")
            for p in sorted(USED_SFX):
                fh.write(f"- {openverse.credit(p)}\n")
        log(f"Credits: {OUT / 'CREDITS.txt'}")


if __name__ == "__main__":
    main()
