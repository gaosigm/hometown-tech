@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动表情包页面（8090 端口，代理到 8080 的模型）...
start "" python "%~dp0serve.py"
timeout /t 2 >nul
start "" "http://127.0.0.1:8090/"
