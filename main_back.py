from typing import Annotated, Literal, NotRequired, TypedDict

from fastapi import FastAPI, HTTPException, Query

from agents.lesson import LessonGenerationError, LessonResult, create_lesson
from notion import NotionPageResult, NotionPublishError, publish_lesson_to_notion
from youtube import YoutubeProcessingError, YoutubeTextResult, get_youtube_text


class LectureRequest(TypedDict):
    """강의자료 생성 요청에 사용되는 입력 데이터."""

    # 필수 입력값
    youtube_url: str
    audience: str
    duration_minutes: int
    output_language: Literal["ko", "en"]
    lesson_type: Literal["theory", "practice", "mixed"]

    # 선택 입력값
    title: NotRequired[str]
    quiz_count: NotRequired[int]
    include_practice: NotRequired[bool]
    notion_parent_page_id: NotRequired[str]


class LectureResponse(TypedDict):
    """강의자료 생성과 Notion 발행 결과를 담는 응답 데이터."""

    lecture_request: LectureRequest
    youtube: YoutubeTextResult
    lesson: LessonResult
    notion: NotionPageResult


app = FastAPI(title="강의자료 생성 API")


@app.get("/lecture")
def receive_lecture_request(
    youtube_url: Annotated[str, Query(description="YouTube 영상 URL")],
    audience: Annotated[str, Query(description="학습 대상")],
    duration_minutes: Annotated[
        int, Query(ge=30, le=480, description="수업 시간(분)")
    ],
    output_language: Annotated[
        Literal["ko", "en"], Query(description="결과 언어")
    ],
    lesson_type: Annotated[
        Literal["theory", "practice", "mixed"], Query(description="강의 유형")
    ],
    title: Annotated[str | None, Query(description="강의 제목")] = None,
    quiz_count: Annotated[
        int | None, Query(ge=0, le=20, description="퀴즈 수")
    ] = None,
    include_practice: Annotated[
        bool | None, Query(description="실습 과제 포함 여부")
    ] = None,
    notion_parent_page_id: Annotated[
        str | None, Query(description="Notion 상위 페이지 ID")
    ] = None,
) -> LectureResponse:
    """입력값을 받은 뒤 YouTube 영상의 텍스트를 가져온다."""

    lecture_request: LectureRequest = {
        "youtube_url": youtube_url,
        "audience": audience,
        "duration_minutes": duration_minutes,
        "output_language": output_language,
        "lesson_type": lesson_type,
    }

    # 전달된 선택값만 딕셔너리에 포함한다.
    if title is not None:
        lecture_request["title"] = title
    if quiz_count is not None:
        lecture_request["quiz_count"] = quiz_count
    if include_practice is not None:
        lecture_request["include_practice"] = include_practice
    if notion_parent_page_id is not None:
        lecture_request["notion_parent_page_id"] = notion_parent_page_id

    try:
        youtube_result = get_youtube_text(youtube_url)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except YoutubeProcessingError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    print("Lecture request received:", lecture_request)

    try:
        lesson_result = create_lesson(lecture_request, youtube_result)
    except LessonGenerationError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    print("\n=== Generated lesson ===")
    print(lesson_result["markdown"])

    try:
        notion_result = publish_lesson_to_notion(
            lesson_result,
            lecture_request.get("notion_parent_page_id"),
        )
    except NotionPublishError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    print("\n=== Notion page ===")
    print(notion_result["page_url"])

    return {
        "lecture_request": lecture_request,
        "youtube": youtube_result,
        "lesson": lesson_result,
        "notion": notion_result,
    }
