@echo off
REM Studio\1-INPUT\images ki saari photos se 30 sec ki Reel banata hai (bina music).
REM Photos ya photo-folder ko is file par drag-and-drop bhi kar sakte hain.
REM Reel: Studio\2-OUTPUT\image-reels\
cd /d "%~dp0Studio\system"
python image-reel\make_image_reel.py %*
pause
