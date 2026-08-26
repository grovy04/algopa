"""강의자료 생성 API의 최소 백엔드.

현재 단계에서는 프런트엔드가 보낸 입력값을 검증하고 강의자료 생성 처리가
끝난 뒤, 그 결과를 같은 HTTP 요청의 응답으로 반환한다.
"""

from datetime import datetime
from pathlib import Path
import re
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field, HttpUrl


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
    """강의자료를 생성하고 완료된 처리 결과를 반환한다.

    현재는 프런트엔드-백엔드 간 완료 결과 전달을 확인하기 위한 임시
    결과를 만든다. 다음 단계에서 이 함수 내부를 LangGraph 워크플로
    호출로 교체하면 API와 프런트엔드 코드는 그대로 유지할 수 있다.
    """

    lesson_type_names = {
        "theory": "이론",
        "practice": "실습",
        "mixed": "이론 + 실습",
    }
    language_names = {"ko": "한국어", "en": "영어"}

    return {
        "title": request.title or "자동 생성 강의자료",
        "youtube_url": str(request.youtube_url),
        "audience": request.audience,
        "duration_minutes": request.duration_minutes,
        "output_language": language_names[request.output_language],
        "lesson_type": lesson_type_names[request.lesson_type],
        "quiz_count": request.quiz_count or 0,
        "include_practice": bool(request.include_practice),
        "summary": "강의자료 생성 기능을 연결할 준비가 완료되었습니다.",
    }


def _safe_filename_part(value: str) -> str:
    """강의 제목을 Windows에서도 안전한 파일명 조각으로 변환한다."""

    safe_value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value)
    safe_value = re.sub(r"\s+", " ", safe_value).strip(" .")
    return safe_value[:80] or "자동 생성 강의자료"


def save_lecture_material(lecture_material: dict[str, object]) -> str:
    """생성된 강의자료를 notion_output 폴더에 Markdown으로 저장한다."""

    output_directory = Path(__file__).resolve().parent / "notion_output"
    output_directory.mkdir(parents=True, exist_ok=True)

    now = datetime.now()
    date_part = now.strftime("%Y%m%d")
    time_part = f"{now:%H%M%S}{now.microsecond // 1000:03d}"
    title = str(lecture_material["title"])
    filename = f"{date_part}_{_safe_filename_part(title)}_{time_part}.md"
    output_path = output_directory / filename

    markdown = "\n".join(
        [
            f"# {title}",
            "",
            f"- YouTube URL: {lecture_material['youtube_url']}",
            f"- 학습 대상: {lecture_material['audience']}",
            f"- 수업 시간: {lecture_material['duration_minutes']}분",
            f"- 결과 언어: {lecture_material['output_language']}",
            f"- 강의 유형: {lecture_material['lesson_type']}",
            f"- 퀴즈 수: {lecture_material['quiz_count']}",
            f"- 실습 과제 포함: {lecture_material['include_practice']}",
            "",
            "## 처리 결과",
            "",
            str(lecture_material["summary"]),
            "",
        ]
    )
    output_path.write_text(markdown, encoding="utf-8")

    return f"notion_output/{filename}"


@app.post("/lecture", response_model=LectureResult)
def create_lecture(request: LectureRequest) -> LectureResult:
    """강의자료 생성을 완료한 후 결과를 HTTP 응답으로 반환한다."""

    lecture_material = generate_lecture_material(request)
    lecture_material["output_file"] = save_lecture_material(lecture_material)
    return LectureResult(
        status="completed",
        message="강의자료 생성 및 Markdown 파일 저장이 완료되었습니다.",
        lecture_material=lecture_material,
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main_back:app", host="0.0.0.0", port=8000, reload=True)
