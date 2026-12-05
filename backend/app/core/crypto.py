"""Шифрование чувствительных полей на уровне приложения (Fernet = AES-128-CBC + HMAC-SHA256).

Шифруются: телефоны родственников, заметки о пожилом, исходный текст черновика,
секретный токен экрана (для показа ссылки в кабинете; поиск — по SHA-256).
FIELD_ENCRYPTION_KEYS — список ключей через запятую: первым шифруем, всеми расшифровываем
(ротация: добавить новый ключ первым, перешифровать, убрать старый — см. docs/runbook.md).
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken, MultiFernet


class FieldCipher:
    def __init__(self, keys: list[str]) -> None:
        if not keys:
            raise ValueError("no encryption keys")
        self._f = MultiFernet([Fernet(k.encode()) for k in keys])

    def encrypt(self, value: str) -> str:
        return self._f.encrypt(value.encode()).decode()

    def decrypt(self, token: str) -> str:
        try:
            return self._f.decrypt(token.encode()).decode()
        except InvalidToken as exc:
            raise ValueError("cannot decrypt field") from exc

    def rotate(self, token: str) -> str:
        return self._f.rotate(token.encode()).decode()


_cipher: FieldCipher | None = None


def configure_cipher(keys: list[str]) -> None:
    global _cipher
    _cipher = FieldCipher(keys)


def cipher() -> FieldCipher:
    if _cipher is None:
        raise RuntimeError("cipher is not configured")
    return _cipher


def generate_key() -> str:
    return Fernet.generate_key().decode()


if __name__ == "__main__":  # python -m app.core.crypto — новый ключ для FIELD_ENCRYPTION_KEYS
    print(generate_key())
