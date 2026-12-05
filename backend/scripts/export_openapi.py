"""Снимок OpenAPI в docs/openapi.json (коммитится: изменения контракта видны в diff PR).

    uv run python -m scripts.export_openapi          # записать
    uv run python -m scripts.export_openapi --check  # CI: снимок совпадает с кодом
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from app.core.config import Environment, Settings
from app.main import create_app

TARGET = Path(__file__).resolve().parents[2] / "docs" / "openapi.json"


def render() -> str:
    settings = Settings(_env_file=None, env=Environment.development, enable_docs=True,  # type: ignore[call-arg]
                        frontend_dist_dir="/nonexistent", app_version="contract")
    spec = create_app(settings).openapi()
    return json.dumps(spec, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        if not TARGET.exists() or TARGET.read_text(encoding="utf-8") != text:
            print("docs/openapi.json устарел: uv run python -m scripts.export_openapi")
            return 1
        return 0
    TARGET.write_text(text, encoding="utf-8")
    print(f"written {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
