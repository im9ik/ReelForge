r"""
Dub Step 1.5: transcript.json -> hindi.json (offline, Argos Translate).
Sirf un parts ke liye jinka hindi.json abhi nahi hai - haath se likha / sudhara hua hindi.json kabhi overwrite nahi hota.
Awaaz ka type pitch se: male / female / child. Behtar natije ke liye hindi.json ko baad mein edit kar sakte hain
(har line mein "hi" = Hindi text, "speaker" ya "type" = awaaz; voices.json dekhein).

Usage: dub\.venv\Scripts\python.exe dub\auto_translate.py "output\*\*_part*.mp4"
"""
import glob
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"


def regroup(lines):
    """Bina punctuation ke tukdon ko jod kar poore vakya banao (translation behtar hota hai)."""
    out = []
    for ln in lines:
        if out:
            prev = out[-1]
            open_end = not prev["en"].rstrip().endswith((".", "?", "!", ","))
            gap = ln["start"] - prev["end"]
            if open_end and gap < 0.6 and len((prev["en"] + " " + ln["en"]).split()) <= 20:
                prev["en"] = prev["en"].rstrip() + " " + ln["en"].lstrip()
                prev["end"] = ln["end"]
                prev["pitches"].append(ln.get("pitch", 0))
                continue
        out.append({"start": ln["start"], "end": ln["end"], "en": ln["en"].strip(),
                    "pitches": [ln.get("pitch", 0)]})
    return out


def voice_type(pitches, last):
    p = [x for x in pitches if x > 0]
    if not p:
        return last
    f0 = sorted(p)[len(p) // 2]
    if f0 < 165:
        return "male"
    if f0 < 300:
        return "female"
    return "child"


def main():
    import argostranslate.translate as tr
    files = sorted(Path(p) for a in sys.argv[1:] for p in glob.glob(a))
    for f in files:
        d = WORK / f.stem
        tj, hj = d / "transcript.json", d / "hindi.json"
        if not tj.exists() or hj.exists():
            continue
        lines = regroup(json.loads(tj.read_text(encoding="utf-8")))
        print(f"{f.stem}: {len(lines)} lines translate kar raha hoon (offline)...", flush=True)
        out, last = [], "male"
        for ln in lines:
            text = ln["en"]
            if text and text[0].islower():
                text = text[0].upper() + text[1:]
            hi = tr.translate(text, "en", "hi").strip()
            last = voice_type(ln["pitches"], last)
            out.append({"start": ln["start"], "end": ln["end"], "type": last, "en": ln["en"], "hi": hi,
                        "auto": True})
        hj.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"{f.stem}: hindi.json ready", flush=True)


if __name__ == "__main__":
    main()
