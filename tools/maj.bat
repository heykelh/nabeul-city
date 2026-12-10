@echo off
REM Nabeul City : mise a jour rapide, SANS reinstaller ni retelecharger les donnees.
REM Usage : tools\maj.bat [zone]     (zone par defaut : nabeul_city ; plus rapide : nabeul ou hammamet)
cd /d "%~dp0.."
set ZONE=%1
if "%ZONE%"=="" set ZONE=nabeul_city
python tools\make_facades.py || goto :err
python tools\make_monuments.py || goto :err
python tools\make_props.py || goto :err
python pipeline\build.py --zone %ZONE% || goto :err
python tools\serve.py
goto :eof
:err
echo Une etape a echoue : copie le message ci-dessus a Claude.
pause
