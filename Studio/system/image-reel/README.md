# Image Reel Maker (bina music)

1 se 100+ photos se Instagram Reel (1080x1920) banata hai.

## Kaise chalayein
1. Photos `Studio\1-INPUT\images\` mein daalein (jpg, png, webp, heic...). Ye folder sirf photos store karne ke liye hai.
   Order = file ka naam (1.jpg, 2.jpg, ... 10.jpg sahi order mein aata hai).
2. `Make-Image-Reel.bat` par double-click karein.
   Ya photos / photo-folder ko us `.bat` file par drag-and-drop karein.
3. Reel milegi: `Studio\2-OUTPUT\image-reels\image_reel_<date_time>.mp4`

## Images ki ginti ke hisaab se timing
| Images | Har photo | Transition | Video |
|---|---|---|---|
| 1 | 30s (slow cinematic zoom + pan) | - | 30s |
| 5 | ~6.6s | 0.8s | 30s |
| 10 | ~3.7s | 0.75s | 30s |
| 30 | ~1.2s | 0.25s | 30s |
| 40 | ~0.9s | 0.2s | 30s |
| 100 | 0.7s (min) | 0.2s | ~50s (60 se zyada photos par video lambi ho jaati hai, taaki har photo dikhe) |

## Effects
- Ken Burns: zoom in, zoom out, pan left/right/up/down, diagonal (har photo alag)
- 12 transitions: fade, smooth slide, circle open/close, zoom, blur, dissolve, radial, fade-black...
- Koi bhi size ki photo: peeche blurred background, photo kati nahi jaati
- Halka color grade + vignette, shuru mein fade-in, aakhir mein fade-out
- Silent audio track (Instagram par upload ke liye)

## Settings (`config.json`)
- `target_length_sec` — video ki length (default 30)
- `min_sec_per_image` — ek photo kam se kam kitni der dikhe (default 0.5)
- `zoom_amount` — zoom kitna (0.15 = 15%)
- `transitions` — kaunse transitions, kis order mein
- `color_grade`, `vignette` — true / false

Length badalni ho (`Studio\system` folder se): `python image-reel\make_image_reel.py --length 15`
