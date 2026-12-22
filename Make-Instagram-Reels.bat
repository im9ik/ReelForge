@echo off
REM Studio\1-INPUT\videos ki videos se Instagram Reels banata hai (best highlights + auto BGM).
REM Video ko is file par drag-and-drop bhi kar sakte hain.
REM Reels: Studio\2-OUTPUT\instagram-reels\
cd /d "%~dp0Studio\system"
python instagram\make_reels.py %*
pause
