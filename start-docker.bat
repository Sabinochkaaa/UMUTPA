@echo off
chcp 65001 >nul
cd /d "%~dp0"
docker version >/dev/null 2>&1 || (echo Docker Desktop не запущен. Установите: https://www.docker.com/products/docker-desktop/ и запустите его. & pause & exit /b 1)
echo Сборка и запуск... первый раз 2-4 минуты
docker compose up --build -d || (pause & exit /b 1)
echo.
echo Готово: http://localhost:5173   код семьи 7K2Q9M
start http://localhost:5173
pause
