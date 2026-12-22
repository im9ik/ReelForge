AI VIDEO STUDIO
===============

D:\Ai-Video\ mein sirf 4 bat files hain - unhe double-click karein:

  Split-6-Parts.bat         lambi video -> 6 parts (har part par logo + aakhir mein ending video)
  Hindi-Dub.bat             parts ko Hindi mein dub (logo + ending video ke saath)
  Make-Instagram-Reels.bat  video ke best hisson se Instagram Reels (auto BGM)
  Make-Image-Reel.bat       photos se 30 sec ki Reel (bina music)

INPUT (yahan cheezein daalein)
  Studio\1-INPUT\videos\   lambi videos
  Studio\1-INPUT\images\   image-reel ki photos (1 se 100+)
  Studio\1-INPUT\logo\     logo image (png) + ending videos (ek vertical, ek landscape)

OUTPUT (yahan bani hui cheezein milengi)
  Studio\2-OUTPUT\parts\            6 parts
  Studio\2-OUTPUT\hindi-dub\        Hindi dubbed parts (+ .srt Hindi subtitles)
  Studio\2-OUTPUT\instagram-reels\  Reels + cover + caption
  Studio\2-OUTPUT\image-reels\      photo reels

SYSTEM (chhedne ki zaroorat nahi)
  Studio\system\   scripts, ffmpeg, AI tools, cache
  Settings: system\instagram\config.json, system\image-reel\config.json, system\dub\voices.json
  Hindi script sudharna ho: system\dub\work\<part>\hindi.json edit karke Hindi-Dub.bat dobara chalayein.
