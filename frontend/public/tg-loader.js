// Скрипт Telegram Mini App нужен только кабинету родственника.
// Экран близкого (/e/...) его не грузит: если telegram.org недоступен, экран не должен зависнуть.
if (!location.pathname.startsWith('/e/')) {
  document.write('<script src="https://telegram.org/js/telegram-web-app.js?65"><\/script>')
}
