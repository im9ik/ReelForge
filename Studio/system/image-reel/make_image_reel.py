r"""
Image se Instagram Reel (bina music)
====================================
1 se 100+ images do, ye unse 9:16 (1080x1920) Reel banata hai:
  - har image par Ken Burns effect (zoom in / zoom out / pan) - har image alag direction
  - images ke beech smooth transitions (fade, slide, circle, zoom, blur...)
  - image ke peeche blurred background (koi bhi size ki photo fit ho jaati hai)
  - halka color grade + vignette, shuru/aakhir mein fade

Timing apne aap images ki ginti se:
  total = 30 sec (config: target_length_sec), har image = 30 / ginti.
  Agar images itni zyada hain ki har ek 0.5 sec se kam milti (60+ images), to video lambi ho jaati hai
  taaki har image dikhe (config: min_sec_per_image).

Usage (D:\Ai-Video folder se):
    python image-reel\make_image_reel.py                   # input-images\ ki saari images
    python image-reel\make_image_reel.py a.jpg b.png ...   # specific images
    python image-reel\make_image_reel.py "D:\Photos\Trip"  # poora folder
    python image-reel\make_image_reel.py --length 20
Output: image-reel\output\image_reel_<date-time>.mp4
"""
import argparse
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import paths  # noqa: E402

IMAGES_DIR = paths.IN_IMAGES  # photos yahan store karein
OUTPUT_DIR = paths.OUT_IMAGE_REELS
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".avif"}
W, H = 1080, 1920
SS = 2  # supersampling: 2x badi image par zoom karte hain taaki movement smooth rahe


def tool(name: str) -> str:
    local = ROOT / "tools" / "ffmpeg" / f"{name}.exe"
    if local.exists():
        return str(local)
    found = shutil.which(name)
    if found:
        return found
    sys.exit(f"ERROR: {name} nahi mila (tools\\ffmpeg\\ mein rakhein).")


FFMPEG = tool("ffmpeg")


def natural_key(p: Path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


def collect(paths) -> list[Path]:
    found = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            found += sorted((f for f in p.iterdir() if f.suffix.lower() in IMG_EXTS), key=natural_key)
        elif p.suffix.lower() in IMG_EXTS and p.exists():
            found.append(p)
        else:
            print(f"SKIP: {p}")
    return found


# Ken Burns moves. `on` = frame number, `d` = total frames, Z = zoom amount
def motion(i: int, frames: int, z: float):
    d = max(frames - 1, 1)
    p = f"(on/{d})"
    ease = f"(0.5-0.5*cos(PI*{p}))"  # smooth start/stop
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    moves = [
        (f"1+{z}*{ease}", cx, cy),                                              # zoom in
        (f"1+{z}-{z}*{ease}", cx, cy),                                          # zoom out
        (f"1+{z}", f"(iw-iw/zoom)*{ease}", cy),                                 # pan right
        (f"1+{z}", f"(iw-iw/zoom)*(1-{ease})", cy),                             # pan left
        (f"1+{z}", cx, f"(ih-ih/zoom)*(1-{ease})"),                             # pan up
        (f"1+{z*0.6}+{z*0.6}*{ease}", f"(iw-iw/zoom)*{ease}", f"(ih-ih/zoom)*{ease}"),  # diagonal zoom
        (f"1+{z}", cx, f"(ih-ih/zoom)*{ease}"),                                 # pan down
    ]
    return moves[i % len(moves)]


def render_clip(img: Path, out: Path, frames: int, i: int, cfg: dict, single: bool):
    fps = cfg["fps"]
    z = cfg["zoom_amount"] * (1.8 if single else 1.0)
    zx, xx, yx = motion(i, frames, z) if not single else (
        f"1+{z}*(0.5-0.5*cos(PI*on/{frames - 1}))",
        "(iw-iw/zoom)*(0.3+0.4*on/%d)" % (frames - 1),
        "(ih-ih/zoom)*(0.5-0.2*on/%d)" % (frames - 1))
    bw, bh = W * SS, H * SS
    grade = ",eq=contrast=1.06:saturation=1.12:gamma=0.98" if cfg["color_grade"] else ""
    vig = ",vignette=PI/5" if cfg["vignette"] else ""
    fc = (f"[0:v]format=rgb24,split[a][b];"
          f"[a]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
          f"gblur=sigma=8,eq=brightness=-0.10:saturation=1.2,scale={bw}:{bh}:flags=bicubic[bg];"
          f"[b]scale={bw}:{bh}:force_original_aspect_ratio=decrease:flags=lanczos[fg];"
          f"[bg][fg]overlay=(W-w)/2:(H-h)/2,"
          f"zoompan=z='{zx}':x='{xx}':y='{yx}':d={frames}:s={W}x{H}:fps={fps}"
          f"{grade}{vig},setsar=1,format=yuv420p[v]")
    subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", str(img),
                    "-filter_complex", fc, "-map", "[v]", "-frames:v", str(frames),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-r", str(fps), str(out)], check=True)


def build(images: list[Path], length: float, cfg: dict, out: Path):
    n, fps = len(images), cfg["fps"]
    if n == 1:
        per, tr = length, 0.0
    else:
        # transition ka time image ke time ka ~25% (0.2s - 0.8s)
        per_guess = length / n
        tr = min(0.8, max(0.2, per_guess * 0.25))
        per = (length + (n - 1) * tr) / n
        if per - tr < cfg["min_sec_per_image"]:
            per = cfg["min_sec_per_image"] + tr
            length = n * per - (n - 1) * tr
    tr_f = round(tr * fps)
    target_f = round(length * fps)
    frames = max(2, (target_f + (n - 1) * tr_f) // n)
    tr_f = min(tr_f, (frames - 1) // 2)
    # rounding se bache frames aakhri image ko de do, taaki length bilkul sahi rahe
    last_frames = frames + max(0, target_f - (n * frames - (n - 1) * tr_f))
    clip_frames = [frames] * (n - 1) + [last_frames]
    total = (sum(clip_frames) - (n - 1) * tr_f) / fps
    print(f"  {n} image(s) | har image ~{frames / fps:.2f}s | transition {tr_f / fps:.2f}s | video {total:.1f}s")

    with tempfile.TemporaryDirectory(prefix="imgreel_") as tmp:
        clips = [Path(tmp) / f"c{i:04d}.mp4" for i in range(n)]
        workers = max(1, min(6, (os.cpu_count() or 2) // 2))
        done = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            jobs = [pool.submit(render_clip, img, clips[i], clip_frames[i], i, cfg, n == 1)
                    for i, img in enumerate(images)]
            for j in as_completed(jobs):
                j.result()
                done += 1
                print(f"  Effects laga raha hoon: {done}/{n}", end="\r", flush=True)
        print()

        inputs = []
        for c in clips:
            inputs += ["-i", str(c)]
        trans = cfg["transitions"]
        if n == 1:
            chain, last = "", "[0:v]"
        else:
            # Har clip ko head / body / tail mein todo. Transition sirf tail(k-1)+head(k) par lagta hai,
            # phir sab concat. (Lambi xfade chain se kai guna tez.)
            T, parts, seq = tr_f, [], []
            for i in range(n):
                F = clip_frames[i]
                outs = []
                if i > 0:
                    outs.append(f"[h{i}]")
                outs.append(f"[b{i}]")
                if i < n - 1:
                    outs.append(f"[t{i}]")
                parts.append(f"[{i}:v]split={len(outs)}" + "".join(o.replace("[", "[s") for o in outs))
                bs, be = (T if i > 0 else 0), (F - T if i < n - 1 else F)
                parts.append(f"[sb{i}]trim=start_frame={bs}:end_frame={be},setpts=PTS-STARTPTS[b{i}]")
                if i > 0:
                    parts.append(f"[sh{i}]trim=end_frame={T},setpts=PTS-STARTPTS[h{i}]")
                if i < n - 1:
                    parts.append(f"[st{i}]trim=start_frame={F - T},setpts=PTS-STARTPTS[t{i}]")
            for k in range(1, n):
                parts.append(f"[t{k - 1}][h{k}]xfade=transition={trans[(k - 1) % len(trans)]}:"
                             f"duration={T / fps:.4f}:offset=0[x{k}]")
            for i in range(n):
                if i > 0:
                    seq.append(f"[x{i}]")
                seq.append(f"[b{i}]")
            parts.append("".join(seq) + f"concat=n={len(seq)}:v=1:a=0[cat]")
            chain, last = ";".join(parts) + ";", "[cat]"
        fade_out = max(0.0, total - 0.6)
        fc = f"{chain}{last}fade=in:st=0:d=0.4,fade=out:st={fade_out:.3f}:d=0.6,format=yuv420p[v]"

        # bahut saari images ho to filter graph file mein likho (command line limit se bachne ke liye)
        script = Path(tmp) / "graph.txt"
        script.write_text(fc, encoding="utf-8")
        subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-stats", "-y", *inputs,
                        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                        "-/filter_complex", str(script), "-map", "[v]", "-map", f"{n}:a",
                        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-profile:v", "high",
                        "-pix_fmt", "yuv420p", "-r", str(fps), "-c:a", "aac", "-b:a", "128k",
                        "-t", f"{total:.3f}", "-movflags", "+faststart", str(out)], check=True)
    return total


def main():
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    ap = argparse.ArgumentParser(description="Images se Instagram Reel banao (bina music)")
    ap.add_argument("inputs", nargs="*", help="Images ya folder. Khaali = input-images\\")
    ap.add_argument("--length", type=float, default=cfg["target_length_sec"])
    ap.add_argument("--out", help="Output file ka naam")
    args = ap.parse_args()

    images = collect(args.inputs or [IMAGES_DIR])
    if not images:
        sys.exit(f"Koi image nahi mili. Images yahan rakhein: {IMAGES_DIR}")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out = Path(args.out) if args.out else OUTPUT_DIR / f"image_reel_{datetime.now():%Y%m%d_%H%M%S}.mp4"
    print(f"\n=== Image Reel: {len(images)} images ===")
    total = build(images, args.length, cfg, out)
    print(f"\nDone! ({total:.1f}s) -> {out}")


if __name__ == "__main__":
    main()
