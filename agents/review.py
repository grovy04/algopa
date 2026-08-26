"""생성된 강의자료의 발행 가능 여부를 검토한다."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING, Literal, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from agents.lesson import LessonResult
from youtube import YoutubeTextResult

if TYPE_CHECKING:
    from main_back import LectureRequest


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROMPT_PATH = PROJECT_ROOT / "prompts" / "review.md"
DEFAULT_REVIEW_MODEL = "gpt-5.4-mini"


class ReviewIssue(TypedDict):
    """강의자료에서 발견한 개별 문제."""

    category: Literal["structure", "request", "grounding", "quality"]
    message: str
    suggestion: str


class ReviewResult(TypedDict):
    """강의자료의 최종 검토 결과."""

    status: Literal["pass", "warning", "fail"]
    score: int
    summary: str
    issues: list[ReviewIssue]


class ReviewGenerationError(RuntimeError):
    """강의자료 검토를 완료하지 못했을 때 발생하는 오류."""


def load_review_prompt() -> str:
    """강의자료 검토 규칙이 담긴 프롬프트를 읽는다."""

    try:
        prompt = PROMPT_PATH.read_text(encoding="utf-8").strip()
    except OSError as error:
        raise ReviewGenerationError("검토 프롬프트를 읽지 못했습니다.") from error
    if not prompt:
        raise ReviewGenerationError("검토 프롬프트가 비어 있습니다.")
    return prompt


def add_issue(
    issues: list[ReviewIssue],
    category: Literal["structure", "request", "grounding", "quality"],
    message: str,
    suggestion: str,
) -> None:
    """중복되지 않은 규칙 검사 문제를 목록에 추가한다."""

    issue: ReviewIssue = {
        "category": category,
        "message": message,
        "suggestion": suggestion,
    }
    if issue not in issues:
        issues.append(issue)


def extract_section(markdown: str, heading: str) -> str:
    """Markdown의 특정 2단계 제목 아래 내용을 가져온다."""

    pattern = rf"^##\s+(?:\d+\.\s*)?{re.escape(heading)}\s*$"
    match = re.search(pattern, markdown, flags=re.MULTILINE | re.IGNORECASE)
    if match is None:
        return ""
    section_start = match.end()
    next_heading = re.search(r"^##\s+", markdown[section_start:], re.MULTILINE)
    section_end = (
        section_start + next_heading.start()
        if next_heading
        else len(markdown)
    )
    return markdown[section_start:section_end].strip()


def run_rule_checks(
    lecture_request: dict[str, object],
    lesson_result: LessonResult,
) -> list[ReviewIssue]:
    """형식과 요청 수량처럼 코드로 확인 가능한 항목을 검사한다."""

    markdown = lesson_result.get("markdown", "").strip()
    issues: list[ReviewIssue] = []
    if not markdown:
        add_issue(
            issues,
            "structure",
            "강의자료가 비어 있습니다.",
            "강의자료를 다시 생성하세요.",
        )
        return issues
    if not re.search(r"^#\s+.+$", markdown, flags=re.MULTILINE):
        add_issue(
            issues,
            "structure",
            "강의 제목이 없습니다.",
            "첫 줄에 강의 제목을 추가하세요.",
        )

    required_sections = [
        ("학습 목표", "Learning objectives"),
        ("핵심 개념", "Key concepts"),
        ("강의 진행안", "Lesson plan"),
        ("핵심 요약", "Key summary"),
        ("출처", "Sources"),
    ]
    for korean_heading, english_heading in required_sections:
        has_section = extract_section(markdown, korean_heading) or extract_section(
            markdown, english_heading
        )
        if not has_section:
            add_issue(
                issues,
                "structure",
                f"필수 섹션 '{korean_heading}'이 없거나 비어 있습니다.",
                f"'{korean_heading}' 섹션을 작성하세요.",
            )

    requested_quiz_count = lecture_request.get("quiz_count")
    if isinstance(requested_quiz_count, int):
        quiz_pattern = r"^###\s+(?:문제|퀴즈|Question|Quiz)\s*\d+"
        actual_quiz_count = len(
            re.findall(quiz_pattern, markdown, flags=re.MULTILINE | re.IGNORECASE)
        )
        if actual_quiz_count != requested_quiz_count:
            add_issue(
                issues,
                "request",
                f"요청한 퀴즈는 {requested_quiz_count}개지만 {actual_quiz_count}개가 있습니다.",
                "요청한 수에 맞게 퀴즈와 해설을 작성하세요.",
            )

    if lecture_request.get("include_practice") is True:
        practice = extract_section(markdown, "실습 과제") or extract_section(
            markdown, "Practice assignment"
        )
        has_no_practice = (
            not practice
            or "포함하지 않음" in practice
            or "not included" in practice.lower()
        )
        if has_no_practice:
            add_issue(
                issues,
                "request",
                "요청한 실습 과제가 포함되지 않았습니다.",
                "학습 목표와 연결되는 실습 과제를 추가하세요.",
            )

    return issues


def build_review_input(
    lecture_request: dict[str, object],
    youtube_result: YoutubeTextResult,
    lesson_result: LessonResult,
) -> str:
    """사용자 요청, 영상 텍스트와 강의자료를 LLM 검토 입력으로 조합한다."""

    request_json = json.dumps(lecture_request, ensure_ascii=False, indent=2)
    return f"""다음 자료를 비교하여 강의자료를 검토하세요.

## 사용자 요청

{request_json}

## YouTube 텍스트

<youtube_transcript>
{youtube_result['transcript']}
</youtube_transcript>

## 생성된 강의자료

<lesson_markdown>
{lesson_result['markdown']}
</lesson_markdown>
"""


def call_review_llm(instructions: str, review_input: str, model: str) -> ReviewResult:
    """LangChain 구조화 출력으로 강의자료의 의미와 품질을 검토한다."""

    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ReviewGenerationError("OPENAI_API_KEY 환경변수가 설정되지 않았습니다.")

    chat_model = ChatOpenAI(
        model=model,
        api_key=api_key,
        max_tokens=2_000,
        max_retries=1,
        use_responses_api=True,
    )
    reviewer = chat_model.with_structured_output(ReviewResult, method="json_schema")
    try:
        result = reviewer.invoke(
            [
                SystemMessage(content=instructions),
                HumanMessage(content=review_input),
            ]
        )
    except Exception as error:
        raise ReviewGenerationError("LLM 강의자료 검토 요청에 실패했습니다.") from error

    if not isinstance(result, dict):
        raise ReviewGenerationError("LLM이 올바른 검토 결과를 반환하지 않았습니다.")
    return result


def normalize_llm_result(result: ReviewResult) -> ReviewResult:
    """LLM 검토 결과의 필수 값과 범위를 확인한다."""

    status = result.get("status")
    if status not in {"pass", "warning", "fail"}:
        raise ReviewGenerationError("LLM 검토 상태가 올바르지 않습니다.")
    try:
        score = max(0, min(100, int(result.get("score", 0))))
    except (TypeError, ValueError) as error:
        raise ReviewGenerationError("LLM 검토 점수가 올바르지 않습니다.") from error

    issues = result.get("issues", [])
    if not isinstance(issues, list):
        raise ReviewGenerationError("LLM 검토 문제 목록이 올바르지 않습니다.")
    return {
        "status": status,
        "score": score,
        "summary": str(result.get("summary", "검토를 완료했습니다.")),
        "issues": issues,
    }


def review_lesson(
    lecture_request: LectureRequest,
    youtube_result: YoutubeTextResult,
    lesson_result: LessonResult,
) -> ReviewResult:
    """규칙 검사와 LLM 검토를 합쳐 최종 발행 가능 여부를 판정한다."""

    request_data = dict(lecture_request)
    rule_issues = run_rule_checks(request_data, lesson_result)
    model = os.getenv("OPENAI_REVIEW_MODEL", DEFAULT_REVIEW_MODEL)
    llm_result = normalize_llm_result(
        call_review_llm(
            load_review_prompt(),
            build_review_input(request_data, youtube_result, lesson_result),
            model,
        )
    )

    issues = rule_issues + [issue for issue in llm_result["issues"] if issue not in rule_issues]
    if rule_issues or llm_result["status"] == "fail":
        status: Literal["pass", "warning", "fail"] = "fail"
    elif llm_result["status"] == "warning" or issues:
        status = "warning"
    else:
        status = "pass"

    rule_score = max(0, 100 - len(rule_issues) * 15)
    return {
        "status": status,
        "score": min(rule_score, llm_result["score"]),
        "summary": llm_result["summary"],
        "issues": issues,
    }
