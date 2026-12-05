"""Первый администратор сайта /pro: логин admin.

Создаётся, только если в базе ещё нет ни одного админа. Пароль передан владельцу проекта лично;
в репозитории только его scrypt-хеш (20 случайных символов, перебор нереален). После первого входа
пароль меняется в кабинете (иконка ключа), и этот хеш перестаёт что-либо открывать.

Revision ID: 0014
Revises: 0013
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ADMIN_LOGIN = "admin"
ADMIN_HASH = "scrypt$16384$8$1$47560ada3ba059b546ce3df0acf82f3f$91e3103fc4aea612643b25325a439033e6e49c1f0efb755da1f58c316c223ab4"  # gitleaks:allow - scrypt-хеш, не пароль


def upgrade() -> None:
    op.get_bind().execute(
        sa.text(
            "INSERT INTO staff (role, status, name, specialty, login, password_hash, phone, district, about) "
            "SELECT 'admin', 'active', 'Администратор', '', CAST(:login AS varchar), CAST(:hash AS varchar), '', '', '' "
            "WHERE NOT EXISTS (SELECT 1 FROM staff WHERE role = 'admin') "
            "AND NOT EXISTS (SELECT 1 FROM staff WHERE login = CAST(:login AS varchar))"
        ),
        {"login": ADMIN_LOGIN, "hash": ADMIN_HASH},
    )


def downgrade() -> None:
    op.get_bind().execute(
        sa.text("DELETE FROM staff WHERE login = :login AND password_hash = :hash"),
        {"login": ADMIN_LOGIN, "hash": ADMIN_HASH},
    )
