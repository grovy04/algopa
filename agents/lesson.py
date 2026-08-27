from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph

from research import ResearchResult
from youtube import YoutubeTextResult

if TYPE_CHECKING:
    from main_back import LectureRequest


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROMPT_PATH = PROJECT_ROOT / "prompts" / "lesson.md"
TEMPLATE_PATH = PROJECT_ROOT / "templates" / "lesson.md"
DEFAULT_LESSON_MODEL = "gpt-5.6-sol"
# DEFAULT_LESSON_MODEL = "gpt-5.4-mini"


class LessonResult(TypedDict):
    """LLM이 생성한 강의자료 결과."""

    title: str
    markdown: str
    source_url: str
    model: str


class LessonState(TypedDict, total=False):
    """LangGraph 강의자료 생성 과정에서 공유하는 상태."""

    lecture_request: dict[str, object]
    youtube_result: YoutubeTextResult
    research_result: ResearchResult
    prompt: str
    template: str
    llm_input: str
    model: str
    lesson_markdown: str
    lesson_result: LessonResult


class LessonGenerationError(RuntimeError):
    """강의자료를 생성하지 못했을 때 발생하는 오류."""


def read_text_file(file_path: Path) -> str:
    """UTF-8 Markdown 파일을 읽고 비어 있지 않은지 확인한다."""

    try:
        content = file_path.read_text(encoding="utf-8").strip()
    except OSError as error:
        raise LessonGenerationError(
            f"강의자료 설정 파일을 읽지 못했습니다: {file_path.name}"
        ) from error

    if not content:
        raise LessonGenerationError(
            f"강의자료 설정 파일이 비어 있습니다: {file_path.name}"
        )

    return content


def load_prompt() -> str:
    """강의자료 생성 규칙이 담긴 프롬프트를 읽는다."""

    return read_text_file(PROMPT_PATH)


def load_template() -> str:
    """강의자료 Markdown 출력 템플릿을 읽는다."""

    return read_text_file(TEMPLATE_PATH)


def build_llm_input(
    template: str,
    lecture_request: dict[str, object],
    youtube_result: YoutubeTextResult,
    research_result: ResearchResult,
) -> str:
    """템플릿, 사용자 입력, YouTube와 웹 자료를 LLM 입력으로 조합한다."""

    request_json = json.dumps(
        lecture_request,
        ensure_ascii=False,
        indent=2,
    )

    web_sources = json.dumps(
        research_result.get("sources", []),
        ensure_ascii=False,
        indent=2,
    )

    return f"""아래 조건과 자료를 사용해 강의자료를 작성하세요.

## 강의자료 템플릿

{template}

## 사용자 입력

{request_json}

## YouTube 출처

- URL: {youtube_result['source_url']}
- 언어: {youtube_result['language']}
- 수집 방식: {youtube_result['source_type']}

## YouTube 텍스트

<youtube_transcript>
{youtube_result['transcript']}
</youtube_transcript>

## 웹 보완 자료

<web_sources>
{web_sources}
</web_sources>
"""


def call_llm(instructions: str, llm_input: str, model: str) -> str:
    """LangChain ChatOpenAI로 Markdown 강의자료를 생성한다."""

    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise LessonGenerationError("OPENAI_API_KEY 환경변수가 설정되지 않았습니다.")

    chat_model = ChatOpenAI(
        model=model,
        api_key=api_key,
        max_tokens=8_000,
        max_retries=1,
        use_responses_api=True,
    )

    try:
        response = chat_model.invoke(
            [
                SystemMessage(content=instructions),
                HumanMessage(content=llm_input),
            ]
        )
    except Exception as error:
        raise LessonGenerationError("LLM 강의자료 생성 요청에 실패했습니다.") from error

    markdown = response.text.strip()
    if not markdown:
        raise LessonGenerationError("LLM이 빈 강의자료를 반환했습니다.")

    return markdown


def extract_lesson_title(markdown: str, requested_title: object | None) -> str:
    """생성된 Markdown의 첫 번째 제목을 강의 제목으로 가져온다."""

    if isinstance(requested_title, str) and requested_title.strip():
        return requested_title.strip()

    heading_match = re.search(r"^#\s+(.+)$", markdown, flags=re.MULTILINE)
    if heading_match:
        return heading_match.group(1).strip()

    return "강의자료"


def prepare_input_node(state: LessonState) -> LessonState:
    """프롬프트와 템플릿을 읽어 LLM 입력을 준비한다."""

    lecture_request = state["lecture_request"]
    youtube_result = state["youtube_result"]
    research_result = state["research_result"]
    prompt = load_prompt()
    template = load_template()

    return {
        "prompt": prompt,
        "template": template,
        "llm_input": build_llm_input(
            template=template,
            lecture_request=lecture_request,
            youtube_result=youtube_result,
            research_result=research_result,
        ),
    }


def generate_lesson_node(state: LessonState) -> LessonState:
    """준비된 입력을 LangChain 모델에 전달해 강의자료를 생성한다."""

    markdown = call_llm(
        instructions=state["prompt"],
        llm_input=state["llm_input"],
        model=state["model"],
    )
    return {"lesson_markdown": markdown}


def validate_output_node(state: LessonState) -> LessonState:
    """생성 결과를 확인하고 최종 LessonResult를 만든다."""

    markdown = state.get("lesson_markdown", "").strip()
    if not markdown:
        raise LessonGenerationError("생성된 강의자료가 비어 있습니다.")
    if not re.search(r"^#\s+.+$", markdown, flags=re.MULTILINE):
        raise LessonGenerationError("생성된 강의자료에 제목이 없습니다.")

    lecture_request = state["lecture_request"]
    youtube_result = state["youtube_result"]
    lesson_result: LessonResult = {
        "title": extract_lesson_title(
            markdown,
            lecture_request.get("title"),
        ),
        "markdown": markdown,
        "source_url": youtube_result["source_url"],
        "model": state["model"],
    }

    return {"lesson_result": lesson_result}


def build_lesson_graph():
    """세 단계로 구성된 LangGraph 강의자료 생성 그래프를 만든다."""

    graph_builder = StateGraph(LessonState)
    graph_builder.add_node("prepare_input", prepare_input_node)
    graph_builder.add_node("generate_lesson", generate_lesson_node)
    graph_builder.add_node("validate_output", validate_output_node)

    graph_builder.add_edge(START, "prepare_input")
    graph_builder.add_edge("prepare_input", "generate_lesson")
    graph_builder.add_edge("generate_lesson", "validate_output")
    graph_builder.add_edge("validate_output", END)

    return graph_builder.compile()


lesson_graph = build_lesson_graph()


def create_lesson(
    lecture_request: LectureRequest,
    youtube_result: YoutubeTextResult,
    research_result: ResearchResult | None = None,
) -> LessonResult:
    """LangGraph를 실행해 최종 강의자료를 생성한다."""

    model = os.getenv("OPENAI_LESSON_MODEL", DEFAULT_LESSON_MODEL)
    final_state = lesson_graph.invoke(
        {
            "lecture_request": dict(lecture_request),
            "youtube_result": youtube_result,
            "research_result": research_result or {"query": "", "sources": []},
            "model": model,
        }
    )
    lesson_result = final_state.get("lesson_result")
    if lesson_result is None:
        raise LessonGenerationError("LangGraph가 강의자료 결과를 반환하지 않았습니다.")

    return lesson_result
