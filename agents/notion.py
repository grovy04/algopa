"""Markdown 강의교안을 Notion 하위 페이지로 발행한다."""

from __future__ import annotations

import os
from typing import TypedDict

import requests
from dotenv import load_dotenv


NOTION_API_URL = "https://api.notion.com/v1/pages"
NOTION_API_VERSION = "2026-03-11"
NOTION_REQUEST_TIMEOUT_SECONDS = 30


class NotionPublishResult(TypedDict):
    """Notion 페이지 발행이 완료된 후 반환하는 정보."""

    page_id: str
    page_url: str
    parent_page_id: str


class NotionPublishError(RuntimeError):
    """Notion 페이지를 발행하지 못했을 때 발생하는 오류."""


def get_notion_error_message(response: requests.Response) -> str:
    """Notion 오류 응답에서 사용자에게 보여 줄 메시지를 가져온다."""

    try:
        response_data = response.json()
    except ValueError:
        return f"HTTP {response.status_code}"

    message = response_data.get("message")
    if isinstance(message, str) and message.strip():
        return message.strip()
    return f"HTTP {response.status_code}"


def publish_markdown_page(
    markdown: str,
    notion_parent_page_id: str,
    title: str,
) -> NotionPublishResult:
    """Markdown 강의교안을 지정한 Notion 페이지 아래에 발행한다."""

    load_dotenv()
    notion_token = os.getenv("NOTION_TOKEN", "").strip()
    parent_page_id = notion_parent_page_id.strip()
    page_title = title.strip()
    page_markdown = markdown.strip()

    if not notion_token:
        raise NotionPublishError("NOTION_TOKEN 환경변수가 설정되지 않았습니다.")
    if not parent_page_id:
        raise NotionPublishError("Notion 상위 페이지 ID를 입력해 주세요.")
    if not page_title:
        raise NotionPublishError("Notion 페이지 제목이 비어 있습니다.")
    if not page_markdown:
        raise NotionPublishError("Notion에 발행할 Markdown 강의교안이 비어 있습니다.")
    headers = {
        "Authorization": f"Bearer {notion_token}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_API_VERSION,
    }
    payload = {
        "parent": {
            "type": "page_id",
            "page_id": parent_page_id,
        },
        "properties": {
            "title": {
                "type": "title",
                "title": [
                    {
                        "type": "text",
                        "text": {"content": page_title[:2_000]},
                    }
                ],
            }
        },
        "markdown": page_markdown,
    }

    try:
        response = requests.post(
            NOTION_API_URL,
            headers=headers,
            json=payload,
            timeout=NOTION_REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except requests.Timeout as error:
        raise NotionPublishError("Notion API 응답 시간이 초과되었습니다.") from error
    except requests.ConnectionError as error:
        raise NotionPublishError("Notion API에 연결할 수 없습니다.") from error
    except requests.HTTPError as error:
        error_response = error.response or response
        detail = get_notion_error_message(error_response)
        raise NotionPublishError(f"Notion 페이지 발행에 실패했습니다: {detail}") from error
    except requests.RequestException as error:
        raise NotionPublishError("Notion API 요청 중 오류가 발생했습니다.") from error

    try:
        response_data = response.json()
    except ValueError as error:
        raise NotionPublishError("Notion API가 올바르지 않은 응답을 반환했습니다.") from error

    page_id = response_data.get("id")
    page_url = response_data.get("url")
    if not isinstance(page_id, str) or not isinstance(page_url, str):
        raise NotionPublishError("Notion API 응답에 페이지 정보가 없습니다.")

    return {
        "page_id": page_id,
        "page_url": page_url,
        "parent_page_id": parent_page_id,
    }
