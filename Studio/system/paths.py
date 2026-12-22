"""Saare folders ek jagah. Folder ka naam badalna ho to sirf yahan badlein."""
from pathlib import Path

SYSTEM = Path(__file__).resolve().parent          # Studio\system
STUDIO = SYSTEM.parent                            # Studio

IN_VIDEOS = STUDIO / "1-INPUT" / "videos"         # lambi videos
IN_IMAGES = STUDIO / "1-INPUT" / "images"         # image-reel ki photos
IN_LOGO = STUDIO / "1-INPUT" / "logo"             # logo image + ending video

OUT_PARTS = STUDIO / "2-OUTPUT" / "parts"
OUT_REELS = STUDIO / "2-OUTPUT" / "instagram-reels"
OUT_IMAGE_REELS = STUDIO / "2-OUTPUT" / "image-reels"
OUT_DUB = STUDIO / "2-OUTPUT" / "hindi-dub"

TOOLS = SYSTEM / "tools"
FFMPEG_DIR = TOOLS / "ffmpeg"
