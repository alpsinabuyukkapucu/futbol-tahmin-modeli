"""Takım logolarını SQLite (`team_logos`) ve yerel disk (`data/logos/`) üzerinden sunan yardımcı modül."""

from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

from src.config import DATA_DIR, DB_PATH
from src.database import get_connection

LOGOS_DIR = DATA_DIR / "logos"


def init_logos_table(db_path: Path = DB_PATH) -> None:
    """`team_logos` tablosunu oluşturur."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS team_logos (
                team_name TEXT PRIMARY KEY,
                logo_url TEXT,
                local_path TEXT,
                source TEXT NOT NULL,
                matched_name TEXT,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.commit()


def load_logo_map(db_path: Path = DB_PATH) -> dict[str, dict[str, str]]:
    """Tüm takım logo kayıtlarını `{team_name: {logo_url, local_path, source, matched_name}}` olarak döndürür."""
    if not db_path.exists():
        return {}
    with get_connection(db_path) as conn:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='team_logos'"
        ).fetchone()
        if not exists:
            return {}
        rows = conn.execute(
            "SELECT team_name, logo_url, local_path, source, matched_name FROM team_logos"
        ).fetchall()
    return {
        str(r[0]): {
            "logo_url": str(r[1] or ""),
            "local_path": str(r[2] or ""),
            "source": str(r[3] or ""),
            "matched_name": str(r[4] or ""),
        }
        for r in rows
    }


@lru_cache(maxsize=1024)
def _file_to_data_uri(abs_path_str: str) -> str:
    p = Path(abs_path_str)
    if not p.exists() or not p.is_file():
        return ""
    data = p.read_bytes()
    if len(data) < 64:
        return ""
    ext = p.suffix.lower().lstrip(".")
    if ext == "svg":
        mime = "image/svg+xml"
    elif ext in ("jpg", "jpeg"):
        mime = "image/jpeg"
    elif ext == "webp":
        mime = "image/webp"
    else:
        mime = "image/png"
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:{mime};base64,{b64}"


def get_team_logo_src(team_name: str, logo_map: dict[str, dict[str, str]] | None = None) -> str:
    """Bir takım için çevrimdışı çalışan `data:image/...;base64,...` URI (yoksa uzak URL veya boş string) döndürür."""
    if logo_map is None:
        logo_map = load_logo_map()
    rec = logo_map.get(team_name)
    if not rec:
        return ""
    local_rel = rec.get("local_path", "")
    if local_rel:
        p = Path(local_rel)
        if not p.is_absolute():
            p = DATA_DIR.parent / local_rel
        uri = _file_to_data_uri(str(p.resolve()))
        if uri:
            return uri
    return rec.get("logo_url", "")


def get_logo_coverage(db_path: Path = DB_PATH) -> tuple[int, int]:
    """(logolu_takım_sayısı, toplam_takım_sayısı) çiftini döndürür."""
    if not db_path.exists():
        return 0, 0
    with get_connection(db_path) as conn:
        total = conn.execute(
            """
            SELECT COUNT(DISTINCT team) FROM (
                SELECT home_team AS team FROM matches
                UNION SELECT away_team AS team FROM matches
            )
            """
        ).fetchone()[0]
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='team_logos'"
        ).fetchone()
        if not exists:
            return 0, int(total)
        with_logo = conn.execute(
            "SELECT COUNT(*) FROM team_logos WHERE COALESCE(local_path, '') != '' OR COALESCE(logo_url, '') != ''"
        ).fetchone()[0]
    return int(with_logo), int(total)
