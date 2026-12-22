# ReelForge

**Video cutter with Hindi dubbing and Instagram reels / story videos (1080x1920).**

Windows ke liye video studio: lambi video ko parts mein todo, Hindi mein dub karo, aur Instagram Reels banao. Sab kuch `.bat` file par double-click se.

| File | Kaam |
|---|---|
| `Split-6-Parts.bat` | Lambi video ke 6 parts, har part par logo aur aakhir mein ending video |
| `Hindi-Dub.bat` | Parts ka Hindi dub (male, female, child, bheed ki awaazein) + `.srt` subtitles |
| `Make-Instagram-Reels.bat` | Video ke best hisson se 1080x1920 Reels, mood ke hisaab se BGM |
| `Make-Image-Reel.bat` | 1 se 100+ photos se 30 sec ki Reel (bina music) |

**Download:** [ReelCut.zip](https://github.com/im9ik/ReelForge/raw/main/ReelCut.zip) (sirf project files). Unzip karke neeche wala setup karein.

## Folders

```
Studio\1-INPUT\videos   lambi videos
Studio\1-INPUT\images   image-reel ki photos
Studio\1-INPUT\logo     logo (png) + ending video (ek vertical, ek landscape)
Studio\2-OUTPUT\        bani hui videos
Studio\system\          scripts aur settings
```

Input, output, logo, ffmpeg aur AI tools GitHub par nahi hain (`.gitignore`).

## Naye PC par setup

Saari commands PowerShell mein, project ke main folder se chalayein.

**1. Python aur ffmpeg** (split aur reels ke liye itna kaafi hai)

- [Python](https://www.python.org/downloads/) install karein, "Add python.exe to PATH" par tick karke.
- [ffmpeg](https://ffmpeg.org/download.html) download karke `ffmpeg.exe` aur `ffprobe.exe` ko `Studio\system\tools\ffmpeg\` mein rakhein.

**2. Hindi dub ke tools** (Python 3.13 chahiye, ~1 GB)

```powershell
py -3.13 -m venv Studio\system\dub\.venv
Studio\system\dub\.venv\Scripts\python.exe -m pip install -r Studio\system\dub\requirements.txt
Studio\system\dub\.venv\Scripts\argospm.exe update
Studio\system\dub\.venv\Scripts\argospm.exe install translate-en_hi
```

Whisper aur Demucs ke AI models pehli baar chalane par apne aap download hote hain.

**3. Audio quality check** (optional)

```powershell
git clone https://github.com/m4bwav/sfxwright Studio\system\tools\sfxwright
```

## Dhyan rakhein

- Hindi dub CPU par dheema hai: pehli baar har ~13 min ke part par ~20 min ya zyada.
- Hindi awaaz (edge-tts), BGM aur Openverse ke liye internet chahiye.
- Automatic translation kamzor ho sakta hai. Sudharne ke liye `Studio\system\dub\work\<part>\hindi.json` edit karke `Hindi-Dub.bat` dobara chalayein.
- Sirf wahi videos use karein jinke rights aapke paas hain.

## Settings

`Studio\system\instagram\config.json`, `Studio\system\image-reel\config.json`, `Studio\system\dub\voices.json`

## Credits

- BGM: Kevin MacLeod, [incompetech.com](https://incompetech.com), CC-BY 4.0. Reel ke caption mein credit dena zaroori hai (`reel_XX_caption.txt` mein likha hota hai).
- Bheed ki awaazein: Freesound, CC0, Openverse ke zariye. Details `Studio\system\dub\sfx_library\` mein.
