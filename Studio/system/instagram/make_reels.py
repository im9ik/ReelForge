r"""
Instagram Reel Maker
====================
Lambi video ko analyse karke sabse dhamakedar hisse dhoondhta hai, unse 9:16 Reels banata hai,
aur har Reel ke mood ke hisaab se web se royalty-free BGM (Kevin MacLeod / incompetech.com,
CC-BY 4.0) download karke dialogue ke neeche duck karke laga deta hai.

Usage (D:\Ai-Video folder se):
    python instagram\make_reels.py                    # input\ ki saari videos
    python instagram\make_reels.py "input\video.mp4"  # ek video
    python instagram\make_reels.py --count 3 --length 45
    python instagram\make_reels.py --analyze-only     # sirf highlights ki list, render nahi
    python instagram\make_reels.py --no-bgm

Settings: instagram\config.json
Apna gaana lagana ho: config mein "bgm_source": "custom" karke mp3 instagram\music\custom\ mein rakhein.
Output: instagram\reels\<video>\reel_01.mp4, reel_01_cover.jpg, reel_01_caption.txt, report.json
"""
import argparse
import json
import math
import re
import shutil
import statistics
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import paths  # noqa: E402

INPUT_DIR = paths.IN_VIDEOS
MUSIC_DIR = HERE / "music"
CUSTOM_MUSIC_DIR = MUSIC_DIR / "custom"
REELS_DIR = paths.OUT_REELS
CACHE_DIR = HERE / "cache"
VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".wmv"}

CATALOG_URL = "https://incompetech.com/music/royalty-free/pieces.json"
TRACK_URL = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/"
UA = {"User-Agent": "Mozilla/5.0 (reel-maker)"}

STEP = 0.25  # loudness resolution (seconds)


# ---------------------------------------------------------------- helpers
def tool(name: str) -> str:
    local = ROOT / "tools" / "ffmpeg" / f"{name}.exe"
    if local.exists():
        return str(local)
    found = shutil.which(name)
    if found:
        return found
    sys.exit(f"ERROR: {name} nahi mila (tools\\ffmpeg\\ mein rakhein).")


FFMPEG, FFPROBE = tool("ffmpeg"), tool("ffprobe")


def fpath(p: Path) -> str:
    """Path ko ffmpeg filter ke andar use karne layak banao."""
    return str(p).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def ts(sec: float) -> str:
    m, s = divmod(sec, 60)
    return f"{int(m):02d}:{s:05.2f}"


def duration_of(path: Path) -> float:
    out = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def parse_meta(path: Path, key: str):
    out, t = [], None
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            m = re.search(r"pts_time:([\d.]+)", line)
            if m:
                t = float(m.group(1))
            elif key in line and t is not None:
                try:
                    v = float(line.split("=", 1)[1])
                except ValueError:
                    v = -90.0
                out.append((t, max(v, -90.0) if not math.isnan(v) else -90.0))
    return out


def loudness_curve(path: Path, step: float, cache: Path):
    """RMS dB har `step` second par."""
    if not cache.exists():
        n = int(8000 * step)
        subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostats", "-y", "-i", str(path), "-vn",
                        "-af", f"aresample=8000,asetnsamples={n},astats=metadata=1:reset=1,"
                               f"ametadata=print:key=lavfi.astats.Overall.RMS_level:file='{fpath(cache)}'",
                        "-f", "null", "-"], check=True)
    return [v for _, v in parse_meta(cache, "RMS_level")]


# ---------------------------------------------------------------- analysis
def analyze(video: Path) -> dict:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    out = CACHE_DIR / f"{video.stem}.analysis.json"
    if out.exists() and out.stat().st_mtime > video.stat().st_mtime:
        return json.loads(out.read_text(encoding="utf-8"))

    print("  [1/2] Scene changes dhoondh raha hoon...")
    scene_txt = CACHE_DIR / f"{video.stem}.scenes.txt"
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostats", "-y", "-i", str(video), "-an",
                    "-vf", f"scale=136:240,select='gt(scene,0.30)',metadata=print:file='{fpath(scene_txt)}'",
                    "-f", "null", "-"], check=True)
    print("  [2/2] Audio energy / dialogue analyse kar raha hoon...")
    rms_txt = CACHE_DIR / f"{video.stem}.rms.txt"
    rms = loudness_curve(video, STEP, rms_txt)
    data = {
        "duration": duration_of(video),
        "scenes": [t for t, _ in parse_meta(scene_txt, "scene_score")],
        "rms": rms,
    }
    out.write_text(json.dumps(data), encoding="utf-8")
    scene_txt.unlink(missing_ok=True)
    rms_txt.unlink(missing_ok=True)
    return data


def zscores(vals):
    mu = statistics.fmean(vals)
    sd = statistics.pstdev(vals) or 1.0
    return [(v - mu) / sd for v in vals]


def pick_highlights(data: dict, count: int, length: float, flex: float, gap: float):
    dur, scenes, rms = data["duration"], data["scenes"], data["rms"]
    per_sec = int(round(1 / STEP))
    n_sec = int(dur)
    loud = [statistics.fmean(rms[i * per_sec:(i + 1) * per_sec] or [-90]) for i in range(n_sec)]
    cuts = [0] * (n_sec + 1)
    for t in scenes:
        cuts[min(int(t), n_sec)] += 1

    L = int(length)
    starts = list(range(0, max(1, n_sec - L - 20), 2))  # last 20s (credits) skip
    f_cut, f_loud, f_dyn, f_peak, f_hook = [], [], [], [], []
    for s in starts:
        win = loud[s:s + L]
        f_cut.append(sum(cuts[s:s + L]) / L)
        f_loud.append(statistics.fmean(win))
        f_dyn.append(statistics.pstdev(win))
        f_peak.append(sorted(win)[int(len(win) * 0.9)])
        f_hook.append(sum(cuts[s:s + 5]) + max(0.0, statistics.fmean(loud[s:s + 5]) - statistics.fmean(win)) / 3)
    zc, zl, zd, zp, zh = map(zscores, (f_cut, f_loud, f_dyn, f_peak, f_hook))
    scores = [0.30 * a + 0.20 * b + 0.15 * c + 0.20 * d + 0.15 * e for a, b, c, d, e in zip(zc, zl, zd, zp, zh)]

    med_cut = statistics.median(f_cut) or 0.01
    med_loud = statistics.median(f_loud)

    def rms_at(t0, t1):
        a, b = int(t0 / STEP), max(int(t0 / STEP) + 1, int(t1 / STEP))
        seg = rms[a:b] or [-90]
        return statistics.fmean(seg)

    def snap_start(s):
        near = [c for c in scenes if s - 6 <= c <= s + 6]
        return min(near, key=lambda c: abs(c - s)) if near else float(s)

    def snap_end(start):
        lo, hi = start + length - flex, min(start + length + flex, dur - 0.5)
        near = [c for c in scenes if lo <= c <= hi]
        if not near:
            return min(start + length, dur - 0.5)
        # dialogue ke beech mein na kate: cut se just pehle wala hissa sabse shaant ho
        return min(near, key=lambda c: rms_at(c - 0.6, c) + abs(c - (start + length)) * 0.4)

    order = sorted(range(len(starts)), key=lambda i: scores[i], reverse=True)
    chosen = []
    for i in order:
        st = snap_start(starts[i])
        en = snap_end(st)
        if any(not (en + gap <= c["start"] or st >= c["end"] + gap) for c in chosen):
            continue
        s0 = int(st)
        win = loud[s0:int(en)] or [-90]
        cut_rate = sum(cuts[s0:int(en)]) / max(1.0, en - st)
        intensity = 0.5 * (cut_rate / med_cut) + 0.5 * 10 ** ((statistics.fmean(win) - med_loud) / 20)
        mood = "action" if intensity >= 1.2 else "emotional" if intensity <= 0.85 else "mystery"
        # cover: sabse loud second (peak moment)
        peak = max(range(s0, max(s0 + 1, int(en) - 1)), key=lambda k: loud[k] + cuts[k] * 2)
        chosen.append({"start": round(st, 3), "end": round(en, 3), "score": round(scores[i], 3),
                       "intensity": round(intensity, 2), "mood": mood, "cover_at": peak + 0.5})
        if len(chosen) == count:
            break
    chosen.sort(key=lambda c: c["start"])  # story order
    return chosen


# ---------------------------------------------------------------- music
def load_catalog():
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    cat = MUSIC_DIR / "catalog.json"
    if not cat.exists():
        print("  Royalty-free music catalog download kar raha hoon (incompetech.com)...")
        with urllib.request.urlopen(urllib.request.Request(CATALOG_URL, headers=UA), timeout=60) as r:
            cat.write_bytes(r.read())
    return json.loads(cat.read_text(encoding="utf-8"))


def track_secs(t):
    try:
        h, m, s = (int(x) for x in (t.get("length") or "0:0:0").split(":"))
        return h * 3600 + m * 60 + s
    except ValueError:
        return 0


def choose_track(catalog, mood: str, need_sec: float, cfg: dict, used: set):
    prof = cfg["moods"][mood]
    want = {f.lower() for f in prof["feel"]}
    avoid = {f.lower() for f in cfg["avoid_feel"]}
    pref = [p.lower() for p in cfg["prefer_instruments"]]
    best, best_score = None, -1e9
    for t in catalog:
        if t["filename"] in used or not t.get("filename", "").lower().endswith(".mp3"):
            continue
        if track_secs(t) < need_sec * 0.6:
            continue
        feels = {f.strip().lower() for f in (t.get("feel") or "").split(",") if f.strip()}
        if feels & avoid or not feels & want:
            continue
        score = 3 * len(feels & want)
        inst = (t.get("instruments") or "").lower()
        score += 1.5 * min(3, sum(p in inst for p in pref))
        try:
            bpm = float(t.get("bpm") or 0)
            if prof["bpm"][0] <= bpm <= prof["bpm"][1]:
                score += 2
        except ValueError:
            pass
        if track_secs(t) >= need_sec + 15:
            score += 1
        if score > best_score:
            best, best_score = t, score
    return best


def download_track(t) -> Path:
    dest = MUSIC_DIR / t["filename"]
    if dest.exists() and dest.stat().st_size > 100_000:
        return dest
    url = TRACK_URL + urllib.parse.quote(t["filename"])
    print(f"    BGM download: {t['title']}")
    tmp = dest.with_suffix(".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        tmp.write_bytes(r.read())
    if tmp.stat().st_size < 100_000:
        tmp.unlink()
        raise RuntimeError(f"BGM download fail: {t['title']}")
    tmp.replace(dest)
    return dest


def bgm_offset(track: Path, need: float) -> float:
    """Gaane ka shaant intro chhod kar wahan se shuru karo jahan energy aati hai."""
    rms = loudness_curve(track, 1.0, CACHE_DIR / f"bgm_{track.stem}.rms.txt")
    if len(rms) < 5:
        return 0.0
    target = statistics.median(rms) - 3
    for i, v in enumerate(rms[:25]):
        if v >= target:
            return float(i) if len(rms) - i >= need else 0.0
    return 0.0


def credit_line(t) -> str:
    return (f'Music: "{t["title"]}" Kevin MacLeod (incompetech.com)\n'
            "Licensed under Creative Commons: By Attribution 4.0 License\n"
            "http://creativecommons.org/licenses/by/4.0/")


# ---------------------------------------------------------------- render
def render(video: Path, clip: dict, out: Path, bgm: Path | None, bgm_off: float, cfg: dict, title: str):
    dur = clip["end"] - clip["start"]
    font = fpath(Path(cfg["font"]))
    title_file = out.with_name(out.stem + "_title.txt")
    end_file = out.with_name(out.stem + "_end.txt")
    title_file.write_text(title, encoding="utf-8")
    end_file.write_text(cfg["end_text"], encoding="utf-8")

    v = ("[0:v]scale=1080:1920:force_original_aspect_ratio=decrease:flags=lanczos,"
         "pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,unsharp=5:5:0.5:5:5:0.0")
    txt = (f"fontfile='{font}':fontcolor=white:borderw=3:bordercolor=black@0.8:box=1:boxcolor=black@0.35:"
           f"boxborderw=22:text_align=C:x=(w-text_w)/2")
    if title and cfg["title_seconds"] > 0:
        v += f",drawtext=textfile='{fpath(title_file)}':{txt}:fontsize=54:y=h*0.10:enable='lt(t,{cfg['title_seconds']})'"
    if cfg["end_text"] and cfg["end_text_seconds"] > 0:
        v += (f",drawtext=textfile='{fpath(end_file)}':{txt}:fontsize=50:y=h*0.10:"
              f"enable='gte(t,{dur - cfg['end_text_seconds']:.2f})'")
    v += f",fade=in:st=0:d=0.3,fade=out:st={dur - 0.6:.2f}:d=0.6[v]"

    lufs = cfg["target_loudness_lufs"]
    if bgm:
        a = (f"[0:a]aresample=48000,asplit=2[dlg][sc];"
             f"[1:a]aresample=48000,aformat=channel_layouts=stereo,volume={cfg['bgm_volume_db']}dB,"
             f"afade=in:st=0:d=1.5,afade=out:st={max(0, dur - 2.5):.2f}:d=2.5[bg];")
        if cfg["bgm_duck_under_dialogue"]:
            a += "[bg][sc]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=400[bgd];"
        else:
            a += "[sc]anullsink;[bg]anull[bgd];"
        a += (f"[dlg][bgd]amix=inputs=2:duration=first:normalize=0,"
              f"loudnorm=I={lufs}:TP=-1.5:LRA=11,afade=out:st={dur - 0.6:.2f}:d=0.6[a]")
    else:
        a = f"[0:a]loudnorm=I={lufs}:TP=-1.5:LRA=11,afade=out:st={dur - 0.6:.2f}:d=0.6[a]"

    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-stats", "-y",
           "-ss", f"{clip['start']:.3f}", "-t", f"{dur:.3f}", "-i", str(video)]
    if bgm:
        cmd += ["-stream_loop", "-1", "-ss", f"{bgm_off:.2f}", "-i", str(bgm)]
    cmd += ["-filter_complex", f"{v};{a}", "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-r", "30", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
            "-t", f"{dur:.3f}", str(out)]
    try:
        subprocess.run(cmd, check=True)
    finally:
        title_file.unlink(missing_ok=True)
        end_file.unlink(missing_ok=True)

    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{clip['cover_at']:.2f}",
                    "-i", str(video), "-frames:v", "1", "-vf", "scale=1080:1920:flags=lanczos",
                    "-q:v", "2", str(out.with_name(out.stem + "_cover.jpg"))], check=True)


def nice_title(video: Path) -> str:
    t = re.sub(r"\b(full\s*hd|hd|1080p|720p|4k)\b", "", video.stem, flags=re.I)
    t = re.sub(r"[_\-]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def wrap(text: str, width: int = 22) -> str:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return "\n".join(lines + [cur] if cur else lines)


# ---------------------------------------------------------------- main
def process(video: Path, cfg: dict, args) -> None:
    print(f"\n=== {video.name} ===")
    data = analyze(video)
    clips = pick_highlights(data, args.count, args.length, cfg["length_flex_sec"], cfg["min_gap_between_reels_sec"])
    print(f"  Video {ts(data['duration'])} | {len(data['scenes'])} scene cuts | {len(clips)} best highlights:")
    for i, c in enumerate(clips, 1):
        print(f"   Reel {i}: {ts(c['start'])} -> {ts(c['end'])}  ({c['end'] - c['start']:.0f}s, "
              f"mood={c['mood']}, score={c['score']})")
    if args.analyze_only:
        return

    out_dir = REELS_DIR / video.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    title = cfg["title"] or nice_title(video)
    use_bgm = cfg["bgm_enabled"] and not args.no_bgm
    custom = sorted(CUSTOM_MUSIC_DIR.glob("*.mp3")) if CUSTOM_MUSIC_DIR.exists() else []
    catalog = load_catalog() if use_bgm and cfg["bgm_source"] == "auto" else []
    used, report = set(), []

    for i, c in enumerate(clips, 1):
        name = f"reel_{i:02d}"
        need = c["end"] - c["start"]
        bgm, off, credit, track_title = None, 0.0, "", ""
        if use_bgm:
            if cfg["bgm_source"] == "custom" and custom:
                bgm = custom[(i - 1) % len(custom)]
                track_title = bgm.stem
            elif catalog:
                t = choose_track(catalog, c["mood"], need, cfg, used)
                if t:
                    used.add(t["filename"])
                    try:
                        bgm = download_track(t)
                        credit, track_title = credit_line(t), t["title"]
                    except Exception as e:  # network fail -> bina BGM ke bana do
                        print(f"    WARNING: {e} -> BGM ke bina bana raha hoon")
            if bgm:
                off = bgm_offset(bgm, need)
        print(f"  Rendering {name}.mp4  (BGM: {track_title or 'none'}) ...")
        render(video, c, out_dir / f"{name}.mp4", bgm, off, cfg,
               wrap(f"{title} | Part {i}") if title else "")

        caption = (f"{title} | Part {i}/{len(clips)}\n\n"
                   f"Kya hoga aage? Comment karo aur next part ke liye follow karo!\n\n"
                   f"{cfg['hashtags']}\n")
        if credit:
            caption += f"\n{credit}\n"
        (out_dir / f"{name}_caption.txt").write_text(caption, encoding="utf-8")
        report.append({**c, "file": f"{name}.mp4", "bgm": track_title, "bgm_offset": off})

    (out_dir / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nDone! Reels yahan hain: {out_dir}")


def main() -> None:
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    ap = argparse.ArgumentParser(description="Video se Instagram Reels banao (auto highlights + BGM)")
    ap.add_argument("videos", nargs="*")
    ap.add_argument("--count", type=int, default=cfg["reel_count"])
    ap.add_argument("--length", type=float, default=cfg["reel_length_sec"])
    ap.add_argument("--analyze-only", action="store_true")
    ap.add_argument("--no-bgm", action="store_true")
    args = ap.parse_args()

    videos = [Path(v) for v in args.videos] or sorted(
        p for p in INPUT_DIR.iterdir() if p.suffix.lower() in VIDEO_EXTS)
    if not videos:
        sys.exit(f"Koi video nahi mili. Video yahan rakhein: {INPUT_DIR}")
    for v in videos:
        process(v, cfg, args)


if __name__ == "__main__":
    main()
