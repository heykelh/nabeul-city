@echo off
REM Nabeul City : tout dun coup. Usage : tools\run_all.bat [zone]   (zone par defaut : nabeul_city)
cd /d "%~dp0.."
set ZONE=%1
if "%ZONE%"=="" set ZONE=nabeul_city
python -m pip install -q -r requirements.txt || goto :err
python pipeline\collect.py --zone %ZONE% || goto :err
where npm >nul 2>nul && if not exist node_modules\.bin\gltfpack.cmd call npm install --no-audit --no-fund --silent
python tools\make_facades.py || goto :err
python tools\make_monuments.py || goto :err
python tools\make_props.py || goto :err
python pipeline\build.py --zone %ZONE% || goto :err
python tools\serve.py
goto :eof
:err
echo Une etape a echoue : copie le message ci-dessus a Claude.
pause
