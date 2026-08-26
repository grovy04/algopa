from threading import Lock
from typing import Annotated, Literal, NotRequired, TypedDict
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query

from agents.lesson import LessonGenerationError, LessonResult, create_lesson
from agents.review import ReviewGenerationError, ReviewResult, review_lesson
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
    review: ReviewResult
    notion: NotRequired[NotionPageResult]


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
        review_result = review_lesson(
            lecture_request,
            youtube_result,
            lesson_result,
        )
    except ReviewGenerationError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    print("\n=== Lesson review ===")
    print(review_result)

    if review_result["status"] == "fail":
        return {
            "lecture_request": lecture_request,
            "youtube": youtube_result,
            "lesson": lesson_result,
            "review": review_result,
        }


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
        "review": review_result,
        "notion": notion_result,
    }


class LectureJobCreated(TypedDict):
    """접수된 비동기 강의자료 작업 정보."""

    job_id: str
    status: Literal["queued"]


class LectureJobStatus(TypedDict):
    """메모리에 저장하는 강의자료 작업 진행 상태."""

    job_id: str
    status: Literal["queued", "processing", "completed", "failed"]
    step: str
    progress: int
    message: str
    result: NotRequired[LectureResponse]
    error: NotRequired[str]


MAX_JOBS = 100
lecture_jobs: dict[str, LectureJobStatus] = {}
lecture_jobs_lock = Lock()


def update_lecture_job(job_id: str, **changes: object) -> None:
    """여러 작업이 동시에 실행돼도 안전하게 진행 상태를 갱신한다."""

    with lecture_jobs_lock:
        job = lecture_jobs.get(job_id)
        if job is not None:
            job.update(changes)  # type: ignore[typeddict-item]


def get_lecture_job(job_id: str) -> LectureJobStatus:
    """외부 변경을 막기 위해 작업 상태의 복사본을 반환한다."""

    with lecture_jobs_lock:
        job = lecture_jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="작업을 찾을 수 없습니다.")
        return dict(job)  # type: ignore[return-value]


def remove_old_jobs() -> None:
    """메모리 사용이 계속 늘지 않도록 완료된 오래된 작업을 제거한다."""

    with lecture_jobs_lock:
        while len(lecture_jobs) >= MAX_JOBS:
            completed_job_id = next(
                (
                    job_id
                    for job_id, job in lecture_jobs.items()
                    if job["status"] in {"completed", "failed"}
                ),
                None,
            )
            if completed_job_id is None:
                break
            lecture_jobs.pop(completed_job_id)


def run_lecture_job(job_id: str, lecture_request: LectureRequest) -> None:
    """강의자료 생성 전체 흐름을 실행하며 실제 단계별 상태를 기록한다."""

    try:
        update_lecture_job(
            job_id,
            status="processing",
            step="youtube",
            progress=10,
            message="YouTube 텍스트를 가져오고 있습니다.",
        )
        youtube_result = get_youtube_text(lecture_request["youtube_url"])
        update_lecture_job(
            job_id,
            step="lesson",
            progress=30,
            message="강의자료를 생성하고 있습니다.",
        )
        lesson_result = create_lesson(lecture_request, youtube_result)
        update_lecture_job(
            job_id,
            step="review",
            progress=70,
            message="강의자료의 품질을 검토하고 있습니다.",
        )
        review_result = review_lesson(
            lecture_request,
            youtube_result,
            lesson_result,
        )

        result: LectureResponse = {
            "lecture_request": lecture_request,
            "youtube": youtube_result,
            "lesson": lesson_result,
            "review": review_result,
        }
        if review_result["status"] == "fail":
            update_lecture_job(
                job_id,
                status="completed",
                step="completed",
                progress=100,
                message="검토를 통과하지 못해 Notion 발행을 중단했습니다.",
                result=result,
            )
            return

        update_lecture_job(
            job_id,
            step="notion",
            progress=90,
            message="강의자료를 Notion에 저장하고 있습니다.",
        )
        notion_result = publish_lesson_to_notion(
            lesson_result,
            lecture_request.get("notion_parent_page_id"),
        )
        result["notion"] = notion_result
        update_lecture_job(
            job_id,
            status="completed",
            step="completed",
            progress=100,
            message="강의자료 생성과 Notion 저장을 완료했습니다.",
            result=result,
        )
    except (
        ValueError,
        YoutubeProcessingError,
        LessonGenerationError,
        ReviewGenerationError,
        NotionPublishError,
    ) as error:
        update_lecture_job(
            job_id,
            status="failed",
            step="failed",
            message="강의자료 생성 작업이 실패했습니다.",
            error=str(error),
        )
    except Exception:
        # 백그라운드 작업의 예상하지 못한 예외도 종료 상태로 남겨 무한 대기를 막는다.
        update_lecture_job(
            job_id,
            status="failed",
            step="failed",
            message="예상하지 못한 오류로 작업이 중단되었습니다.",
            error="서버 로그를 확인해 주세요.",
        )


@app.post("/lecture", response_model=LectureJobCreated, status_code=202)
def create_lecture_job(
    background_tasks: BackgroundTasks,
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
) -> LectureJobCreated:
    """강의자료 생성 작업을 접수하고 즉시 작업 ID를 반환한다."""

    lecture_request: LectureRequest = {
        "youtube_url": youtube_url,
        "audience": audience,
        "duration_minutes": duration_minutes,
        "output_language": output_language,
        "lesson_type": lesson_type,
    }
    if title is not None:
        lecture_request["title"] = title
    if quiz_count is not None:
        lecture_request["quiz_count"] = quiz_count
    if include_practice is not None:
        lecture_request["include_practice"] = include_practice
    if notion_parent_page_id is not None:
        lecture_request["notion_parent_page_id"] = notion_parent_page_id

    remove_old_jobs()
    job_id = uuid4().hex
    with lecture_jobs_lock:
        lecture_jobs[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "step": "queued",
            "progress": 5,
            "message": "강의자료 생성 요청을 접수했습니다.",
        }
    background_tasks.add_task(run_lecture_job, job_id, lecture_request)
    return {"job_id": job_id, "status": "queued"}


@app.get("/lecture/{job_id}/status", response_model=LectureJobStatus)
def read_lecture_job_status(job_id: str) -> LectureJobStatus:
    """강의자료 작업의 현재 단계와 진행률을 반환한다."""

    job = get_lecture_job(job_id)
    job.pop("result", None)
    return job


@app.get("/lecture/{job_id}/result", response_model=LectureResponse)
def read_lecture_job_result(job_id: str) -> LectureResponse:
    """완료된 강의자료 작업의 최종 결과를 반환한다."""

    job = get_lecture_job(job_id)
    if job["status"] == "failed":
        raise HTTPException(status_code=500, detail=job.get("error", job["message"]))
    if job["status"] != "completed":
        raise HTTPException(status_code=202, detail="작업이 아직 진행 중입니다.")
    result = job.get("result")
    if result is None:
        raise HTTPException(status_code=500, detail="완료된 작업 결과가 없습니다.")
    return result
