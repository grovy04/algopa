"""강의자료 생성 API의 최소 백엔드.

현재 단계에서는 프런트엔드가 보낸 입력값을 검증하고 강의자료 생성 처리가
끝난 뒤, 그 결과를 같은 HTTP 요청의 응답으로 반환한다.
"""

from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from agents.lesson import LessonGenerationError, create_lesson
from agents.notion import NotionPublishError, publish_markdown_page


PROJECT_ROOT = Path(__file__).resolve().parent
DEVELOPMENT_TRANSCRIPT_PATH = PROJECT_ROOT / "tests" / "GitHub_info.txt"


class LectureRequest(BaseModel):
    """강의자료 생성 요청 데이터."""

    model_config = ConfigDict(extra="forbid")

    youtube_url: HttpUrl
    audience: str = Field(min_length=1)
    duration_minutes: int = Field(ge=30, le=480)
    output_language: Literal["ko", "en"]
    lesson_type: Literal["theory", "practice", "mixed"]
    title: str | None = Field(default=None, min_length=1)
    quiz_count: int | None = Field(default=None, ge=0, le=20)
    include_practice: bool | None = None
    notion_parent_page_id: str | None = Field(default=None, min_length=1)


class LectureResult(BaseModel):
    """강의자료 생성이 완료된 후 프런트엔드에 전달하는 결과."""

    status: Literal["completed"]
    message: str
    lecture_material: dict[str, object]


app = FastAPI(
    title="YouTube 강의자동화 API",
    description="YouTube 강의자료 생성 요청을 접수하는 백엔드 API",
    version="0.1.0",
)


@app.get("/health")
def health_check() -> dict[str, str]:
    """프런트엔드에서 백엔드 실행 여부를 확인할 때 사용한다."""

    return {"status": "ok"}


def generate_lecture_material(request: LectureRequest) -> dict[str, object]:
    """개발용 스크립트 자료를 바탕으로 실제 Markdown 강의교안을 만든다.

    YouTube 스크립트 추출 기능이 연결되기 전까지는 사용자가 입력한 URL의
    내용 대신 ``tests/GitHub_info.txt``를 원본 자료로 사용한다.
    """

    lesson_type_names = {
        "theory": "이론",
        "practice": "실습",
        "mixed": "이론 + 실습",
    }
    language_names = {"ko": "한국어", "en": "영어"}

    try:
        transcript = DEVELOPMENT_TRANSCRIPT_PATH.read_text(encoding="utf-8")
    except OSError as error:
        raise RuntimeError(
            f"개발용 스크립트 파일을 읽지 못했습니다: {DEVELOPMENT_TRANSCRIPT_PATH}"
        ) from error

    if not transcript.strip():
        raise RuntimeError("개발용 스크립트 파일이 비어 있습니다.")

    title = request.title or "GitHub 완전 정복"
    output_language = language_names[request.output_language]
    lesson_type = lesson_type_names[request.lesson_type]
    include_practice = bool(request.include_practice)
    lecture_request = request.model_dump(mode="json")
    lecture_request.update(
        {
            "title": title,
            "output_language": output_language,
            "lesson_type": lesson_type,
            "quiz_count": request.quiz_count if request.quiz_count is not None else 3,
            "include_practice": include_practice,
        }
    )
    lesson_result = create_lesson(
        lecture_request,
        {
            "transcript": transcript,
            "source_url": "tests/GitHub_info.txt",
            "language": "ko",
            "source_type": "development_test_file",
        },
        allow_offline_fallback=False,
    )

    return {
        "title": title,
        "youtube_url": str(request.youtube_url),
        "audience": request.audience,
        "duration_minutes": request.duration_minutes,
        "output_language": output_language,
        "lesson_type": lesson_type,
        "quiz_count": request.quiz_count if request.quiz_count is not None else 3,
        "include_practice": include_practice,
        "source_file": "tests/GitHub_info.txt",
        "summary": "GitHub 테스트 스크립트 전체를 LLM이 분석해 강의교안을 생성했습니다.",
        "model": lesson_result["model"],
        "markdown": lesson_result["markdown"],
    }


@app.post("/lecture", response_model=LectureResult)
def create_lecture(request: LectureRequest) -> LectureResult:
    """강의자료 생성을 완료한 후 결과를 HTTP 응답으로 반환한다."""

    try:
        lecture_material = generate_lecture_material(request)
    except LessonGenerationError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    if request.notion_parent_page_id:
        try:
            lecture_material["notion"] = publish_markdown_page(
                str(lecture_material["markdown"]),
                request.notion_parent_page_id,
                str(lecture_material["title"]),
            )
        except NotionPublishError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error

        message = "강의자료 생성 및 Notion 발행이 완료되었습니다."
    else:
        message = "강의자료 생성이 완료되었습니다."

    lecture_material.pop("markdown", None)
    return LectureResult(
        status="completed",
        message=message,
        lecture_material=lecture_material,
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main_back:app", host="0.0.0.0", port=8000, reload=True)
