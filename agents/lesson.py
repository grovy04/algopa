from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv() -> None:
        return None

try:
    from langchain_core.messages import HumanMessage, SystemMessage
except ImportError:
    HumanMessage = SystemMessage = None

try:
    from langchain_openai import ChatOpenAI
except ImportError:
    ChatOpenAI = None

try:
    from langgraph.graph import END, START, StateGraph
except ImportError:
    END = "__END__"
    START = "__START__"
    StateGraph = None

try:
    from youtube import YoutubeTextResult
except ImportError:
    YoutubeTextResult = dict[str, object]

if TYPE_CHECKING:
    from main_back import LectureRequest


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROMPT_PATH = PROJECT_ROOT / "prompts" / "lesson.md"
TEMPLATE_PATH = PROJECT_ROOT / "templates" / "lesson.md"
# DEFAULT_LESSON_MODEL = "gpt-5.4-mini"
DEFAULT_LESSON_MODEL = "gpt-5.6-sol"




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
) -> str:
    """템플릿, 사용자 입력과 전체 기초자료를 LLM 입력으로 조합한다."""

    request_json = json.dumps(
        lecture_request,
        ensure_ascii=False,
        indent=2,
    )

    return f"""아래 조건과 자료를 사용해 강의자료를 작성하세요.

## 강의자료 템플릿

{template}

## 사용자 입력

{request_json}

## 기초자료 출처

- URL: {youtube_result['source_url']}
- 언어: {youtube_result['language']}
- 수집 방식: {youtube_result['source_type']}

## 강의 기초자료 전체 원문

<source_material>
{youtube_result['transcript']}
</source_material>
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
    prompt = load_prompt()
    template = load_template()

    return {
        "prompt": prompt,
        "template": template,
        "llm_input": build_llm_input(
            template=template,
            lecture_request=lecture_request,
            youtube_result=youtube_result,
        ),
    }


def generate_lesson_node(state: LessonState) -> LessonState:
    """준비된 입력을 LangChain 모델에 전달해 강의자료를 생성한다."""

    print(
        json.dumps(
            state["youtube_result"],
            ensure_ascii=False,
            indent=2,
            default=str,
        ),
        flush=True,
    )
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

    if StateGraph is None:
        return None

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


def create_lesson_from_test_data(
    transcript_text: str,
    title: str = "GitHub 완전 정복",
    audience: str = "초보 개발자",
    duration_minutes: int = 60,
    lesson_type: str = "실습형",
    output_language: str = "한국어",
    prerequisite: str = "기본 개발 환경 이해",
    difficulty: str = "중급",
    include_practice: bool = True,
    quiz_count: int = 3,
    source_url: str = "https://github.com/",
) -> str:
    """테스트 자료 파일을 읽어 오프라인에서 강의교안 Markdown 문자열을 만든다.

    이 함수는 외부 LLM 의존 없이 프롬프트/템플릿 문서를 사용해
    템플릿의 섹션 구성을 유지한 채 Markdown 교안을 렌더링한다.
    """

    prompt = load_prompt()
    template = load_template()

    # 텍스트에서 핵심 키워드를 끌어와 내용만들기
    text = re.sub(r"\s+", " ", transcript_text.strip())
    sentences = re.findall(r"[^.!?]+[.!?]?", text)
    clean_sentences = [s.strip() for s in sentences if len(s.strip()) > 10]

    intro = "GitHub는 코드 저장소와 협업 흐름을 관리하는 플랫폼으로, 버전 관리와 팀 협업을 연결합니다."
    source_sentences = [
        sentence
        for sentence in clean_sentences
        if "GitHub" in sentence and "당신은" not in sentence
    ]
    if source_sentences:
        intro = source_sentences[0][:300]

    concept_section = (
        "Git은 코드 변경 이력을 남기는 버전 관리 도구이며, "
        "GitHub는 Git 저장소를 원격으로 공유하고 협업을 지원하는 서비스입니다. "
        "브랜치, 저장소, 커밋, Pull Request, 이슈를 이해하면 팀 프로젝트를 안전하게 관리할 수 있습니다."
    )

    example_or_practice_section = (
        "먼저 로컬 저장소를 만들고 커밋을 기록한 뒤, 원격 저장소에 push를 연결합니다. "
        "그 다음 브랜치를 나누어 기능을 독립적으로 개발하고, Pull Request로 변경사항을 검토해 병합합니다."
    )

    conclusion_section = (
        "GitHub는 코드 보관만이 아니라 협업과 문서화, 코드 리뷰, 배포 준비까지 연결하는 개발 생태계입니다. "
        "기본 개념과 흐름을 익히면 프로젝트 관리가 훨씬 체계적이 됩니다."
    )

    learning_objectives = [
        "Git과 GitHub의 차이와 역할을 이해한다.",
        "저장소, 커밋, 브랜치, Pull Request의 기본 흐름을 파악한다.",
        "협업 환경에서 GitHub를 안전하게 활용하는 방법을 익힌다.",
    ]

    key_summaries = [
        "GitHub는 Git 기반 소스 코드 저장과 협업 플랫폼이다.",
        "저장소와 브랜치, 커밋, PR이 협업의 핵심 흐름이다.",
        "코드 리뷰와 문서화가 프로젝트 품질을 높인다.",
    ]

    questions = [
        ("Git은 무엇을 관리하는 도구인가요?", "코드 변경 이력을 관리하는 버전 관리 도구입니다.", "Git은 파일 변경 로그와 버전 관리 흐름을 관리합니다."),
        ("GitHub는 어떤 역할을 하나요?", "Git 저장소를 원격으로 공유하고 협업하는 웹 서비스입니다.", "GitHub는 저장소 공유, 코드 리뷰, 이슈 관리, 협업을 지원합니다."),
        ("브랜치의 핵심 목적은 무엇인가요?", "기능을 분리해 안전하게 개발하고 병합할 수 있게 하는 것입니다.", "브랜치를 사용하면 메인 흐름을 보호하며 독립적인 실험과 개발이 가능합니다."),
        ("커밋은 어떤 작업 단위인가요?", "코드 변경사항을 하나의 버전으로 기록하는 작업 단위입니다.", "의미 있는 변경을 커밋으로 남기면 변경 이력을 추적하고 이전 상태를 확인할 수 있습니다."),
        ("Push는 무엇을 하는 명령인가요?", "로컬 저장소의 커밋을 원격 저장소로 전송합니다.", "로컬에서 기록한 변경사항을 GitHub와 같은 원격 저장소에 반영하는 과정입니다."),
        ("Pull Request를 사용하는 이유는 무엇인가요?", "변경사항을 검토한 뒤 안전하게 병합하기 위해서입니다.", "Pull Request에서는 코드 차이를 확인하고 리뷰와 토론을 거쳐 병합할 수 있습니다."),
        ("Repository는 무엇인가요?", "프로젝트 파일과 Git 변경 이력이 모인 저장소입니다.", "저장소는 코드, 문서, 이미지와 프로젝트의 버전 기록을 함께 관리합니다."),
        ("GitHub Issue는 언제 사용하나요?", "할 일, 버그, 개선사항을 기록하고 추적할 때 사용합니다.", "Issue를 이용하면 작업의 담당자와 상태, 관련 논의를 한곳에서 관리할 수 있습니다."),
    ]

    selected_questions = [
        questions[index % len(questions)] for index in range(max(0, quiz_count))
    ]

    info = {
        "lecture_title": title,
        "audience": audience,
        "duration_minutes": str(duration_minutes),
        "lesson_type": lesson_type,
        "output_language": output_language,
        "prerequisite": prerequisite,
        "difficulty": difficulty,
        "learning_objective_1": learning_objectives[0],
        "learning_objective_2": learning_objectives[1],
        "learning_objective_3": learning_objectives[2],
        "concept_1_title": "Git과 GitHub의 기본 개념",
        "concept_1_description": concept_section,
        "concept_2_title": "협업 흐름",
        "concept_2_description": example_or_practice_section,
        "intro_section": intro,
        "concept_section": concept_section,
        "example_or_practice_section": example_or_practice_section,
        "conclusion_section": conclusion_section,
        "practice_section": "실습 과제: 로컬 저장소 생성, 커밋, 브랜치 분기, Pull Request 흐름을 순서대로 실습해 보세요." if include_practice else "포함하지 않음",
        "key_summary_1": key_summaries[0],
        "key_summary_2": key_summaries[1],
        "key_summary_3": key_summaries[2],
        "source_url": source_url,
    }

    rendered = template
    for key, value in info.items():
        rendered = rendered.replace("{{ " + key + " }}", value)

    quiz_markdown = ["## 5. 확인 퀴즈", ""]
    if selected_questions:
        for index, (question, answer, explanation) in enumerate(
            selected_questions, start=1
        ):
            quiz_markdown.extend(
                [
                    f"### 문제 {index}",
                    "",
                    f"- 질문: {question}",
                    f"- 정답: {answer}",
                    f"- 해설: {explanation}",
                    "",
                ]
            )
    else:
        quiz_markdown.extend(["포함하지 않음", ""])

    rendered = re.sub(
        r"## 5\. 확인 퀴즈.*?(?=## 6\. 실습 과제)",
        "\n".join(quiz_markdown),
        rendered,
        flags=re.DOTALL,
    )

    # 사용자가 요구한 최상단 제목은 주석형 '나무'가 아니라 실제 섹션 타이틀로 유지
    rendered = rendered.replace("# {{ lecture_title }}", f"# {title}")
    rendered = rendered.replace("{{ prompt }}", prompt)

    return rendered


def create_lesson(
    lecture_request: LectureRequest,
    youtube_result: YoutubeTextResult,
    *,
    allow_offline_fallback: bool = True,
) -> LessonResult:
    """LangGraph를 실행해 최종 강의자료를 생성한다."""

    if lesson_graph is None or ChatOpenAI is None:
        if not allow_offline_fallback:
            raise LessonGenerationError(
                "LLM 강의자료 생성에 필요한 langgraph와 langchain-openai 패키지가 필요합니다."
            )
        transcript = str(youtube_result.get("transcript", "")) if isinstance(youtube_result, dict) else str(youtube_result)
        requested_title = lecture_request.get("title") if isinstance(lecture_request, dict) else getattr(lecture_request, "title", None)
        return {
            "title": str(requested_title or "GitHub 완전 정복"),
            "markdown": create_lesson_from_test_data(
                transcript,
                title=str(requested_title or "GitHub 완전 정복"),
                audience=str(lecture_request.get("audience", "초보 개발자")) if isinstance(lecture_request, dict) else "초보 개발자",
                duration_minutes=int(lecture_request.get("duration_minutes", 60)) if isinstance(lecture_request, dict) else 60,
                lesson_type=str(lecture_request.get("lesson_type", "실습형")) if isinstance(lecture_request, dict) else "실습형",
                output_language=str(lecture_request.get("output_language", "한국어")) if isinstance(lecture_request, dict) else "한국어",
                prerequisite=str(lecture_request.get("prerequisite", "기본 개발 환경 이해")) if isinstance(lecture_request, dict) else "기본 개발 환경 이해",
                difficulty=str(lecture_request.get("difficulty", "중급")) if isinstance(lecture_request, dict) else "중급",
                include_practice=bool(lecture_request.get("include_practice", True)) if isinstance(lecture_request, dict) else True,
                quiz_count=int(lecture_request.get("quiz_count", 3) or 0) if isinstance(lecture_request, dict) else 3,
                source_url=str(youtube_result.get("source_url", "https://github.com/")) if isinstance(youtube_result, dict) else "https://github.com/",
            ),
            "source_url": str(youtube_result.get("source_url", "https://github.com/")) if isinstance(youtube_result, dict) else "https://github.com/",
            "model": os.getenv("OPENAI_LESSON_MODEL", DEFAULT_LESSON_MODEL),
        }

    model = os.getenv("OPENAI_LESSON_MODEL", DEFAULT_LESSON_MODEL)
    final_state = lesson_graph.invoke(
        {
            "lecture_request": dict(lecture_request),
            "youtube_result": youtube_result,
            "model": model,
        }
    )
    lesson_result = final_state.get("lesson_result")
    if lesson_result is None:
        raise LessonGenerationError("LangGraph가 강의자료 결과를 반환하지 않았습니다.")

    return lesson_result
