"""SQLite를 사용해 반복되는 강의자료 생성 결과를 로컬에 캐시한다."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent
CACHE_DATABASE_PATH = PROJECT_ROOT / "data" / "algopa_cache.db"
CACHE_SCHEMA_VERSION = "2"
YOUTUBE_CACHE_TTL_SECONDS = 60 * 60 * 24 * 30
GENERATION_CACHE_TTL_SECONDS = 60 * 60 * 24 * 7


def is_cache_enabled() -> bool:
    """SQLite 캐시는 별도 설정 없이 항상 사용할 수 있음을 반환한다."""

    return True


def get_cache_connection() -> sqlite3.Connection:
    """캐시 폴더와 테이블을 준비한 뒤 SQLite 연결을 반환한다."""

    CACHE_DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(CACHE_DATABASE_PATH, timeout=5)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS cache_entries (
            cache_key TEXT PRIMARY KEY,
            cache_value TEXT NOT NULL,
            expires_at INTEGER NOT NULL
        )
        """
    )
    return connection


def get_cached_json(key: str) -> dict[str, Any] | None:
    """유효한 SQLite JSON 캐시를 읽고 오류나 만료 시 캐시 미스로 처리한다."""

    try:
        with get_cache_connection() as connection:
            row = connection.execute(
                "SELECT cache_value, expires_at FROM cache_entries WHERE cache_key = ?",
                (key,),
            ).fetchone()
            if row is None:
                return None
            if int(row[1]) <= int(time.time()):
                connection.execute(
                    "DELETE FROM cache_entries WHERE cache_key = ?", (key,)
                )
                return None
            parsed = json.loads(row[0])
    except (OSError, sqlite3.Error, ValueError, TypeError, json.JSONDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def set_cached_json(key: str, value: dict[str, Any], ttl_seconds: int) -> bool:
    """딕셔너리를 만료 시각과 함께 SQLite에 저장한다."""

    try:
        serialized = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        expires_at = int(time.time()) + ttl_seconds
        with get_cache_connection() as connection:
            connection.execute(
                "DELETE FROM cache_entries WHERE expires_at <= ?", (int(time.time()),)
            )
            connection.execute(
                """
                INSERT INTO cache_entries (cache_key, cache_value, expires_at)
                VALUES (?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    cache_value = excluded.cache_value,
                    expires_at = excluded.expires_at
                """,
                (key, serialized, expires_at),
            )
    except (OSError, sqlite3.Error, TypeError, ValueError):
        return False
    return True


def stable_hash(value: object) -> str:
    """JSON 직렬화 가능한 값을 순서에 영향받지 않는 SHA-256 해시로 만든다."""

    serialized = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def file_hash(path: Path) -> str:
    """프롬프트와 템플릿 변경을 캐시 키에 반영하기 위한 파일 해시를 만든다."""

    try:
        content = path.read_bytes()
    except OSError:
        return "missing"
    return hashlib.sha256(content).hexdigest()


def build_youtube_cache_key(video_id: str) -> str:
    """동일 영상의 자막·음성인식 결과를 찾는 캐시 키를 만든다."""

    return f"algopa:{CACHE_SCHEMA_VERSION}:youtube:{video_id}"


def build_generation_cache_key(
    lecture_request: dict[str, object],
    youtube_result: dict[str, object],
) -> str:
    """강의 조건과 콘텐츠 설정을 반영한 생성·검토 결과 캐시 키를 만든다."""

    content_request = {
        key: value
        for key, value in lecture_request.items()
        if key not in {"notion_parent_page_id", "output_format"}
    }
    key_material = {
        "request": content_request,
        "transcript_hash": stable_hash(youtube_result.get("transcript", "")),
        "lesson_model": os.getenv("OPENAI_LESSON_MODEL", "gpt-5.6-sol"),
        "review_model": os.getenv("OPENAI_REVIEW_MODEL", "gpt-5.4-mini"),
        "web_search_enabled": bool(os.getenv("TAVILY_API_KEY")),
        "lesson_prompt": file_hash(PROJECT_ROOT / "prompts" / "lesson.md"),
        "review_prompt": file_hash(PROJECT_ROOT / "prompts" / "review.md"),
        "lesson_template": file_hash(PROJECT_ROOT / "templates" / "lesson.md"),
    }
    return f"algopa:{CACHE_SCHEMA_VERSION}:generation:{stable_hash(key_material)}"