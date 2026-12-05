# Создаёт backend/.env и frontend/.env. Ключи спрашивает и в git не кладёт.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Rand($n) { -join ((48..57 + 65..90 + 97..122) | Get-Random -Count $n | ForEach-Object { [char]$_ }) }

$be = 'backend\.env'
if ((Test-Path $be) -and ((Read-Host "$be уже есть. Перезаписать? (y/n)") -ne 'y')) { Write-Host 'Оставил как есть.' }
else {
  $openai = Read-Host 'OPENAI_API_KEY (sk-..., Enter — пропустить)'
  $bot    = Read-Host 'TELEGRAM_BOT_TOKEN (от @BotFather, Enter — пропустить)'
  $botName= Read-Host 'BOT_USERNAME (имя бота без @, Enter — пропустить)'
  $url    = Read-Host 'PUBLIC_BASE_URL (Enter — http://localhost:5173)'
  if (-not $url) { $url = 'http://localhost:5173' }
  @"
DATABASE_URL=postgresql+asyncpg://app:app@db:5432/app
OPENAI_API_KEY=$openai
TELEGRAM_BOT_TOKEN=$bot
TELEGRAM_WEBHOOK_SECRET=$(Rand 40)
BOT_USERNAME=$botName
MINIAPP_SHORT_NAME=app
PUBLIC_BASE_URL=$url
JWT_SECRET=$(Rand 48)
DEMO_MISS_SECONDS=20
MEDIA_DIR=media
OPENAI_TEXT_MODEL=gpt-6.1-terra
OPENAI_TTS_MODEL=gpt-4o-mini-tts
OPENAI_TTS_VOICE=marin
OPENAI_STT_MODEL=gpt-transcribe
"@ | ForEach-Object { [IO.File]::WriteAllText((Join-Path $PSScriptRoot $be), $_) }
  Write-Host "Готово: $be"
}

$fe = 'frontend\.env'
if (-not (Test-Path $fe)) { [IO.File]::WriteAllText((Join-Path $PSScriptRoot $fe), "VITE_API_MOCK=1`nVITE_BOT_USERNAME=$botName`n"); Write-Host "Готово: $fe" }
