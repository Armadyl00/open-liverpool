"""Notices shared by the static release and the standalone offline copy."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def licences():
    parts = ["LICENSE", "DATA-LICENCES.md", "site/vendor/leaflet-LICENSE.txt", "site/vendor/cabin-OFL.txt"]
    return "\n\n".join(f"{p}\n\n{(ROOT / p).read_text(encoding='utf-8').strip()}" for p in parts) + "\n"
