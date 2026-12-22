r"""
Video Split System
------------------
Kisi bhi video ko barabar N parts mein todta hai (default: 6), har part par logo lagata hai,
aur har part ke AAKHIR mein ending video (channel intro) jodta hai.

Logo folder (Studio\1-INPUT\logo\):
  - pehli image (png/jpg/webp) = logo. Gol logo (square, bina transparency) apne aap gol kaat diya jaata hai.
  - video files = ending video. Part vertical ho to vertical wali, landscape ho to landscape wali.

Usage (Studio\system se):
    python split_video.py                       # 1-INPUT\videos ki saari videos
    python split_video.py "my video.mp4" --parts 4
    python split_video.py --no-logo --no-outro  # sirf kaatna (fast copy)
    python split_video.py --logo-pos tl         # logo jagah: tr (default), tl, br, bl
    python split_video.py --logo-size 0.12 --logo-opacity 0.7
Output: Studio\2-OUTPUT\parts\<video-name>\<video-name>_part1.mp4 ...
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import paths  # noqa: E402

INPUT_DIR = paths.IN_VIDEOS
OUTPUT_DIR = paths.OUT_PARTS
LOGO_DIR = paths.IN_LOGO
CACHE_DIR = paths.TOOLS / "cache"
VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".m4v", ".wmv", ".ts"}
IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
LOGO_TAG = "logo-applied"  # video metadata: logo lag chuka hai (dub dobara nahi lagata)


def find_tool(name: str) -> str:
    local = paths.FFMPEG_DIR / f"{name}.exe"
    if local.exists():
        return str(local)
    found = shutil.which(name)
    if found:
        return found
    sys.exit(f"ERROR: {name} nahi mila. system\\tools\\ffmpeg\\ mein {name}.exe rakhein.")


FFMPEG = find_tool("ffmpeg")
FFPROBE = find_tool("ffprobe")


def probe(path: Path, entries: str) -> dict:
    out = subprocess.run([FFPROBE, "-v", "error", "-show_entries", entries, "-of", "json", str(path)],
                         capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL).stdout
    return json.loads(out)


def get_duration(video: Path) -> float:
    return float(probe(video, "format=duration")["format"]["duration"])


def video_info(video: Path):
    st = probe(video, "stream=width,height,r_frame_rate")["streams"]
    v = next(s for s in st if s.get("width"))
    num, den = (v.get("r_frame_rate") or "30/1").split("/")
    return int(v["width"]), int(v["height"]), round(float(num) / float(den or 1), 3)


def fmt(sec: float) -> str:
    h, rem = divmod(int(round(sec)), 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


# ------------------------------------------------------------ tags (part par kya lag chuka hai)
def _comment(video: Path) -> str:
    return str(probe(video, "format_tags=comment").get("format", {}).get("tags", {}).get("comment", ""))


def has_logo(video: Path) -> bool:
    return LOGO_TAG in _comment(video)


def outro_seconds(video: Path) -> float:
    """Part ke aakhir mein judi ending video ki length (0 = nahi judi)."""
    m = re.search(r"outro=([\d.]+)", _comment(video))
    return float(m.group(1)) if m else 0.0


def make_tag(logo: bool, outro: float) -> str:
    parts = ([LOGO_TAG] if logo else []) + ([f"outro={outro:.3f}"] if outro else [])
    return ";".join(parts)


# ------------------------------------------------------------ logo + ending video
def find_logo() -> Path | None:
    if not LOGO_DIR.exists():
        return None
    imgs = sorted(p for p in LOGO_DIR.iterdir() if p.suffix.lower() in IMG_EXTS)
    return imgs[0] if imgs else None


def find_outro(portrait: bool) -> Path | None:
    """logo\\ folder ki video: part ke orientation (vertical / landscape) se match karti hui."""
    if not LOGO_DIR.exists():
        return None
    vids = sorted(p for p in LOGO_DIR.iterdir() if p.suffix.lower() in VIDEO_EXTS)
    if not vids:
        return None
    for v in vids:
        w, h, _ = video_info(v)
        if (h > w) == portrait:
            return v
    return vids[0]


def prepare_logo(logo: Path, width_px: int) -> Path:
    """Logo ko sahi size par, transparency ke saath, ek baar bana kar cache karo."""
    st = probe(logo, "stream=width,height,pix_fmt")["streams"][0]
    has_alpha = "a" in st.get("pix_fmt", "").replace("gray", "")  # rgba, yuva, ya8...
    circle = not has_alpha and abs(st["width"] - st["height"]) <= 2
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    out = CACHE_DIR / f"logo_{logo.stem[:30]}_{width_px}_{int(logo.stat().st_mtime)}.png"
    if out.exists():
        return out
    vf = f"scale={width_px}:-1:flags=lanczos,format=rgba"
    if circle:  # gol mask: circle ke bahar transparent (kinare halke smooth)
        vf += (",geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
               "a='255*clip((W/2-1-hypot(X-W/2,Y-H/2))/1.5,0,1)'")
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", str(logo),
                    "-vf", vf, "-frames:v", "1", str(out)], check=True, stdin=subprocess.DEVNULL)
    return out


def logo_png_for(logo: Path, video_w: int, size: float = 0.16) -> Path:
    return prepare_logo(logo, max(32, int(video_w * size) // 2 * 2))


def finish_filter(w: int, h: int, fps: float, main_v: str, main_a: str, logo_in: str | None = None,
                  outro_v: str | None = None, outro_a: str | None = None, pos: str = "tr",
                  opacity: float = 0.9, main_a_extra: str = "", outro_scale: bool = True) -> str:
    """Filter: [main + logo] + [ending video] -> [v][a]."""
    m = max(8, int(w * 0.03))
    x = {"tr": f"W-w-{m}", "br": f"W-w-{m}", "tl": f"{m}", "bl": f"{m}"}[pos]
    y = {"tr": f"{m}", "tl": f"{m}", "br": f"H-h-{m}", "bl": f"H-h-{m}"}[pos]
    aform = "aformat=sample_rates=48000:channel_layouts=stereo"
    f = [f"[{main_v}]fps={fps},setsar=1,format=yuv420p[mv0]"]
    if logo_in:
        f.append(f"[{logo_in}]format=rgba,colorchannelmixer=aa={opacity}[lg]")
        f.append(f"[mv0][lg]overlay={x}:{y}:format=auto,format=yuv420p[mv]")
    else:
        f.append("[mv0]null[mv]")
    f.append(f"[{main_a}]{aform}{main_a_extra}[ma]")
    if outro_v:
        sc = (f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,"
              f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2," if outro_scale else "")
        f.append(f"[{outro_v}]{sc}fps={fps},setsar=1,format=yuv420p[ov]")
        f.append(f"[{outro_a}]{aform}[oa]")
        f.append("[mv][ma][ov][oa]concat=n=2:v=1:a=1[v][a]")
    else:
        f.append("[mv]null[v]")
        f.append("[ma]anull[a]")
    return ";".join(f)


ENCODE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
          "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart"]


# ------------------------------------------------------------ split
def split(video: Path, parts: int, exact: bool, logo: Path | None, outro_on: bool,
          pos: str, size: float, opacity: float) -> None:
    duration = get_duration(video)
    seg = duration / parts
    out_dir = OUTPUT_DIR / video.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    w, h, fps = video_info(video)
    outro = find_outro(h > w) if outro_on else None
    outro_len = get_duration(outro) if outro else 0.0
    logo_png = logo_png_for(logo, w, size) if logo else None
    reencode = exact or logo_png or outro
    ext = ".mp4" if reencode else video.suffix

    extra = (f" | logo: {logo.name}" if logo else "") + (f" | ending: {outro.name}" if outro else "")
    print(f"\n=== {video.name} | total {fmt(duration)} | {parts} parts x ~{fmt(seg)}{extra} ===")
    for i in range(parts):
        start = i * seg
        length = seg if i < parts - 1 else duration - start
        out = out_dir / f"{video.stem}_part{i + 1}{ext}"
        cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
               "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(video)]
        if logo_png or outro:
            idx = 1
            logo_in = outro_v = outro_a = None
            if logo_png:
                cmd += ["-loop", "1", "-t", f"{length:.3f}", "-i", str(logo_png)]
                logo_in, idx = f"{idx}:v", idx + 1
            if outro:
                cmd += ["-i", str(outro)]
                outro_v, outro_a = f"{idx}:v", f"{idx}:a"
            fc = finish_filter(w, h, fps, "0:v", "0:a", logo_in, outro_v, outro_a, pos, opacity)
            cmd += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                    "-metadata", f"comment={make_tag(bool(logo_png), outro_len)}"] + ENCODE
        elif exact:
            cmd += ["-map", "0"] + ENCODE
        else:
            cmd += ["-map", "0", "-c", "copy", "-avoid_negative_ts", "make_zero"]
        cmd += [str(out)]
        print(f"  Part {i + 1}: {fmt(start)} -> {fmt(start + length)}  ...", end="", flush=True)
        subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)
        print(" done")
    print(f"Saved in: {out_dir}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Video ko barabar parts mein split karo (logo + ending video)")
    ap.add_argument("videos", nargs="*", help="Video file(s). Khaali = Studio\\1-INPUT\\videos")
    ap.add_argument("--parts", type=int, default=6, help="Kitne parts (default 6)")
    ap.add_argument("--exact", action="store_true", help="Frame-accurate cut")
    ap.add_argument("--logo", help="Logo image ka path (default: logo folder ki pehli image)")
    ap.add_argument("--no-logo", action="store_true", help="Logo mat lagao")
    ap.add_argument("--no-outro", action="store_true", help="Aakhir mein ending video mat jodo")
    ap.add_argument("--logo-pos", choices=["tr", "tl", "br", "bl"], default="tr",
                    help="tr=upar-daayein (default), tl=upar-baayein, br=neeche-daayein, bl=neeche-baayein")
    ap.add_argument("--logo-size", type=float, default=0.16, help="Video ki chaudai ka hissa (default 0.16)")
    ap.add_argument("--logo-opacity", type=float, default=0.9, help="0-1 (default 0.9)")
    args = ap.parse_args()

    logo = None
    if not args.no_logo:
        logo = Path(args.logo) if args.logo else find_logo()
        if logo and not logo.exists():
            sys.exit(f"Logo nahi mila: {logo}")
        if not logo:
            print("NOTE: logo folder mein koi image nahi mili - bina logo ke.")

    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    videos = [Path(v) for v in args.videos] or sorted(
        p for p in INPUT_DIR.iterdir() if p.suffix.lower() in VIDEO_EXTS)
    if not videos:
        sys.exit(f"Koi video nahi mili. Video ko yahan rakhein: {INPUT_DIR}")
    for v in videos:
        if not v.exists():
            print(f"SKIP: {v} nahi mili")
            continue
        split(v, args.parts, args.exact, logo, not args.no_outro, args.logo_pos, args.logo_size,
              args.logo_opacity)


if __name__ == "__main__":
    main()
