"""Tavily로 YouTube 강의 내용을 보완할 웹 자료를 검색한다."""

from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING, NotRequired, TypedDict

from dotenv import load_dotenv
from langchain_tavily import TavilySearch

from youtube import YoutubeTextResult

if TYPE_CHECKING:
    from main_back import LectureRequest


class ResearchSource(TypedDict):
    """강의자료 보완에 사용할 웹 검색 출처."""

    title: str
    url: str
    content: str


class ResearchResult(TypedDict):
    """웹 보완 검색 결과와 검색 실패 안내."""

    query: str
    sources: list[ResearchSource]
    warning: NotRequired[str]


class ResearchError(RuntimeError):
    """웹 보완 자료 검색을 수행하지 못했을 때 발생하는 오류."""


def build_search_query(
    lecture_request: LectureRequest,
    youtube_result: YoutubeTextResult,
) -> str:
    """강의 제목이나 YouTube 텍스트로 짧은 검색어를 만든다."""

    requested_title = lecture_request.get("title")
    if isinstance(requested_title, str) and requested_title.strip():
        topic = requested_title.strip()
    else:
        transcript = re.sub(r"\s+", " ", youtube_result["transcript"]).strip()
        topic = transcript[:180]

    language_hint = "한국어 교육 자료" if lecture_request["output_language"] == "ko" else "educational resource"
    return f"{topic} {language_hint} 핵심 개념 사례 공식 문서".strip()


def search_supplementary_material(
    lecture_request: LectureRequest,
    youtube_result: YoutubeTextResult,
) -> ResearchResult:
    """Tavily에서 최대 3개의 강의 보완 자료를 검색한다."""

    load_dotenv()
    if not os.getenv("TAVILY_API_KEY"):
        raise ResearchError("TAVILY_API_KEY 환경변수가 설정되지 않았습니다.")

    query = build_search_query(lecture_request, youtube_result)
    search = TavilySearch(
        max_results=3,
        topic="general",
        search_depth="basic",
        include_answer=False,
        include_raw_content=False,
        include_images=False,
        handle_tool_error=False,
    )
    try:
        response = search.invoke({"query": query})
    except Exception as error:
        raise ResearchError("웹 보완 자료 검색에 실패했습니다.") from error

    raw_results = response.get("results", []) if isinstance(response, dict) else []
    sources: list[ResearchSource] = []
    for item in raw_results[:3]:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url", "")).strip()
        content = str(item.get("content", "")).strip()
        if not url or not content:
            continue
        sources.append(
            {
                "title": str(item.get("title", url)).strip(),
                "url": url,
                "content": content[:1_500],
            }
        )

    if not sources:
        raise ResearchError("웹 검색에서 사용할 수 있는 보완 자료를 찾지 못했습니다.")
    return {"query": query, "sources": sources}


def search_with_fallback(
    lecture_request: LectureRequest,
    youtube_result: YoutubeTextResult,
) -> ResearchResult:
    """검색 실패 시 강의자료 생성을 계속할 수 있는 빈 결과를 반환한다."""

    try:
        return search_supplementary_material(lecture_request, youtube_result)
    except ResearchError as error:
        return {"query": "", "sources": [], "warning": str(error)}
