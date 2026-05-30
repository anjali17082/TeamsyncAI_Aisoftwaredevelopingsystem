@echo off
echo Starting Django Channels Project via WSL...
echo.
echo ========================================================
echo PLEASE NOTE: You may be asked to enter your WSL (Ubuntu)
echo password to start the Redis server in the background.
echo ========================================================
echo.

wsl -e bash -c "cd \"$(wslpath -u '%cd%')\" && sudo service redis-server start && source venv/bin/activate && python manage.py runserver"

pause
