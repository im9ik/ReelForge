# Instagram Reel Maker

Lambi video se apne aap Instagram Reels banata hai.

## Kaise chalayein
1. Video `Studio\1-INPUT\videos\` mein rakhein.
2. `Make-Instagram-Reels.bat` par double-click karein (ya video ko us par drag-drop karein).
3. Reels milenge: `Studio\2-OUTPUT\instagram-reels\<video-name>\`
   - `reel_01.mp4` — 1080x1920, 30fps, Instagram-ready
   - `reel_01_cover.jpg` — cover/thumbnail (sabse dhamakedar moment)
   - `reel_01_caption.txt` — caption + hashtags + music credit (credit zaroor paste karein)
   - `report.json` — kaunsa hissa, mood, BGM

## Ye kya karta hai
- **Analysis:** har scene change aur har 0.25 sec ki audio energy nikalta hai, phir har 60s window ko score karta hai
  (fast cuts, loud/dramatic moments, strong opening hook). Sabse best, alag-alag hisse chunta hai.
- **Smart cut:** start/end hamesha scene change par, aur end wahan jahan dialogue khatam ho chuka ho.
- **Mood → BGM:** har reel ka mood (action / mystery / emotional) dekh kar incompetech.com ke 1400+
  royalty-free gaano mein se best match chun kar download karta hai (Kevin MacLeod, CC-BY 4.0).
  BGM ka shaant intro skip hota hai, aur dialogue aate hi BGM apne aap dheemi ho jati hai (ducking).
- **Finish:** HD upscale + sharpen, title (pehle 4 sec), "Follow for the next part" (aakhri 3 sec), fade in/out,
  loudness -14 LUFS (Instagram standard).

## Settings (`config.json`)
| Setting | Matlab |
|---|---|
| `reel_count` | kitne reels (default 6) |
| `reel_length_sec` | har reel kitni lambi (default 60) |
| `title` | khaali = file ke naam se |
| `end_text` | aakhri text |
| `bgm_volume_db` | BGM volume (-14; zyada tez chahiye to -10) |
| `bgm_source` | `auto` = web se, `custom` = `music\custom\*.mp3` se apna gaana |
| `moods` | har mood ke liye kaunse type ka music |
| `hashtags` | caption ke hashtags |

Commands (`Studio\system` folder se):
```
python instagram\make_reels.py --analyze-only     # sirf highlights dekho
python instagram\make_reels.py --count 3 --length 45
python instagram\make_reels.py --no-bgm
```
Analysis `cache\` mein save hota hai, isliye dobara chalane par turant hota hai.
