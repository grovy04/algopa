"""Notion API를 사용해 강의자료를 페이지로 발행한다."""

from __future__ import annotations

import os
from typing import TypedDict

import requests
from dotenv import load_dotenv

from agents.lesson import LessonResult

NOTION_API_URL = "https://api.notion.com/v1/pages"
NOTION_API_VERSION = "2026-03-11"

class NotionPageResult(TypedDict):
    """Notion에 생성된 강의자료 페이지 정보."""
    page_id: str
    page_url: str

class NotionPublishError(RuntimeError):
    """강의자료를 Notion에 발행하지 못했을 때 발생하는 오류."""

def publish_lesson_to_notion(
    lesson_result: LessonResult,
    parent_page_id: str | None = None,
) -> NotionPageResult:
    """Markdown 강의자료를 지정한 Notion 상위 페이지 아래에 생성한다."""
    load_dotenv()
    notion_token = os.getenv("NOTION_TOKEN")
    resolved_parent_page_id = parent_page_id or os.getenv("NOTION_PAGE_ID")

    if not notion_token:
        raise NotionPublishError("NOTION_TOKEN 환경변수가 설정되지 않았습니다.")
    if not resolved_parent_page_id:
        raise NotionPublishError(
            "Notion 상위 페이지 ID가 요청 또는 NOTION_PAGE_ID에 없습니다."
        )

    headers = {
        "Authorization": f"Bearer {notion_token}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_API_VERSION,
    }
    payload = {
        "parent": {"type": "page_id", "page_id": resolved_parent_page_id},
        "properties": {
            "title": {
                "type": "title",
                "title": [{
                    "type": "text",
                    "text": {"content": lesson_result["title"]},
                }],
            }
        },
        "markdown": lesson_result["markdown"],
    }

    try:
        response = requests.post(
            NOTION_API_URL,
            headers=headers,
            json=payload,
            timeout=30,
        )
    except requests.RequestException as error:
        raise NotionPublishError("Notion API에 연결하지 못했습니다.") from error

    if not response.ok:
        if response.status_code in {401, 403, 404}:
            message = "Notion 토큰과 상위 페이지 연결 권한을 확인해 주세요."
        else:
            message = "Notion 페이지 생성에 실패했습니다."
        raise NotionPublishError(f"{message} (HTTP {response.status_code})")

    try:
        page = response.json()
        page_id = page["id"]
        page_url = page["url"]
    except (ValueError, KeyError, TypeError) as error:
        raise NotionPublishError(
            "Notion API 응답에 페이지 정보가 없습니다."
        ) from error

    return {"page_id": page_id, "page_url": page_url}
