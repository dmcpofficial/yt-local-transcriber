@echo off
title LankaScribe — Local Sinhala AI Transcriber
cd /d "%~dp0"

powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8010/api/status' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"
if %errorlevel%==0 (
    start "" "http://127.0.0.1:8010"
    exit /b 0
)

start "yt-local-transcriber Server" /D "%~dp0" cmd /k ".\.venv\Scripts\yt-transcribe-web.exe"

powershell -NoProfile -Command "for ($i=0; $i -lt 30; $i++) { try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8010/api/status' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { break } } catch {}; Start-Sleep -Milliseconds 600 }"

start "" "http://127.0.0.1:8010"
exit /b 0
