@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo === Umutpa: установка и запуск ===

rem 1. Node.js 22+ (Vite 8 не работает на Node 20.18 и старше)
set NODE_OK=0
for /f "tokens=1 delims=." %%v in ('node -v 2^>nul') do set NODE_MAJOR=%%v
if defined NODE_MAJOR (
  set NODE_MAJOR=%NODE_MAJOR:v=%
)
if defined NODE_MAJOR if %NODE_MAJOR% GEQ 22 set NODE_OK=1

if "%NODE_OK%"=="0" (
  echo Node.js 22 не найден. Ставлю Node.js LTS через winget...
  winget install -e --id OpenJS.NodeJS.LTS --accept-package-agreements --accept-source-agreements
  if errorlevel 1 (
    echo Не получилось через winget. Скачайте Node.js 22 LTS с https://nodejs.org и запустите этот файл снова.
    pause
    exit /b 1
  )
  echo.
  echo Node.js установлен. ЗАКРОЙТЕ это окно и запустите setup-windows.bat ещё раз,
  echo чтобы Windows увидела новую версию.
  pause
  exit /b 0
)

echo Node.js:
node -v

rem 2. Чистая установка зависимостей фронтенда
if exist frontend\node_modules (
  echo Удаляю старые frontend\node_modules...
  rmdir /s /q frontend\node_modules
)
call npm --prefix frontend install
if errorlevel 1 (
  echo Установка не удалась. Пришлите текст ошибки выше.
  pause
  exit /b 1
)

rem 3. Запуск
echo.
echo Сайт: http://localhost:5173   код семьи: 7K2Q9M
echo Экран пожилого: http://localhost:5173/e/demo-elder-7K2Q9M-c2VjcmV0LXRva2Vu
echo Остановить: Ctrl+C
call npm --prefix frontend run dev
