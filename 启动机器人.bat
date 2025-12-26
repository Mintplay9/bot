@echo off
chcp 65001 >nul
echo 正在启动多功能机器人...
cd /d "%~dp0"
python bot.py
pause
