@echo off
REM Studio\1-INPUT\videos ki videos ko 6 parts mein todta hai: har part par logo + aakhir mein ending video.
REM Video ko is file par drag-and-drop bhi kar sakte hain.
REM Parts: Studio\2-OUTPUT\parts\
cd /d "%~dp0Studio\system"
python split_video.py %* --parts 6
pause
