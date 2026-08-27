from pathlib import Path
from threading import Lock
from typing import Annotated, Literal, NotRequired, TypedDict, cast
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse

from agents.lesson import LessonGenerationError, LessonResult, create_lesson
from agents.review import ReviewGenerationError, ReviewResult, review_lesson
from cache import (
    GENERATION_CACHE_TTL_SECONDS,
    YOUTUBE_CACHE_TTL_SECONDS,
    build_generation_cache_key,
    build_youtube_cache_key,
    get_cached_json,
    is_cache_enabled,
    set_cached_json,
)
from notion import NotionPageResult, NotionPublishError, publish_lesson_to_notion
from pptx import PptxGenerationError, PptxResult, create_lesson_pptx
from research import ResearchResult, search_with_fallback
from youtube import (
    YoutubeProcessingError,
    YoutubeTextResult,
    extract_video_id,
    get_youtube_text,
)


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
    output_format: NotRequired[Literal["notion", "pptx"]]


class LectureResponse(TypedDict):
    """강의자료 생성과 Notion 발행 결과를 담는 응답 데이터."""

    lecture_request: LectureRequest
    youtube: YoutubeTextResult
    research: ResearchResult
    lesson: LessonResult
    review: ReviewResult
    cache: NotRequired["CacheInfo"]
    notion: NotRequired[NotionPageResult]
    notion_warning: NotRequired[str]
    pptx: NotRequired[PptxResult]


class CacheInfo(TypedDict):
    """SQLite 캐시 사용 여부와 단계별 적중 결과."""

    enabled: bool
    youtube_hit: bool
    generation_hit: bool


def get_youtube_text_with_cache(youtube_url: str) -> tuple[YoutubeTextResult, bool]:
    """동일 영상의 텍스트를 SQLite에서 우선 조회하고 없으면 새로 수집한다."""

    video_id = extract_video_id(youtube_url)
    cache_key = build_youtube_cache_key(video_id)
    cached = get_cached_json(cache_key)
    if cached and isinstance(cached.get("transcript"), str):
        return cast(YoutubeTextResult, cached), True

    youtube_result = get_youtube_text(youtube_url)
    set_cached_json(cache_key, dict(youtube_result), YOUTUBE_CACHE_TTL_SECONDS)
    return youtube_result, False


def get_generation_with_cache(
    lecture_request: LectureRequest,
    youtube_result: YoutubeTextResult,
) -> tuple[ResearchResult, LessonResult, ReviewResult, bool]:
    """동일 조건의 검색·강의자료·검토 결과를 SQLite에서 우선 조회한다."""

    cache_key = build_generation_cache_key(
        dict(lecture_request),
        dict(youtube_result),
    )
    cached = get_cached_json(cache_key)
    if cached and all(
        isinstance(cached.get(key), dict)
        for key in ("research", "lesson", "review")
    ):
        return (
            cast(ResearchResult, cached["research"]),
            cast(LessonResult, cached["lesson"]),
            cast(ReviewResult, cached["review"]),
            True,
        )

    research_result = search_with_fallback(lecture_request, youtube_result)
    lesson_result = create_lesson(lecture_request, youtube_result, research_result)
    review_result = review_lesson(
        lecture_request,
        youtube_result,
        lesson_result,
        research_result,
    )
    set_cached_json(
        cache_key,
        {
            "research": dict(research_result),
            "lesson": dict(lesson_result),
            "review": dict(review_result),
        },
        GENERATION_CACHE_TTL_SECONDS,
    )
    return research_result, lesson_result, review_result, False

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
    output_format: Annotated[
        Literal["notion", "pptx"], Query(description="출력 형식")
    ] = "notion",
) -> LectureResponse:
    """입력값을 받은 뒤 YouTube 영상의 텍스트를 가져온다."""

    lecture_request: LectureRequest = {
        "youtube_url": youtube_url,
        "audience": audience,
        "duration_minutes": duration_minutes,
        "output_language": output_language,
        "lesson_type": lesson_type,
        "output_format": output_format,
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
        youtube_result, youtube_cache_hit = get_youtube_text_with_cache(youtube_url)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except YoutubeProcessingError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    print("Lecture request received:", lecture_request)

    try:
        (
            research_result,
            lesson_result,
            review_result,
            generation_cache_hit,
        ) = get_generation_with_cache(lecture_request, youtube_result)
    except (LessonGenerationError, ReviewGenerationError) as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    cache_info: CacheInfo = {
        "enabled": is_cache_enabled(),
        "youtube_hit": youtube_cache_hit,
        "generation_hit": generation_cache_hit,
    }
    print("\n=== Generated lesson ===")
    print(lesson_result["markdown"])
    print("\n=== Lesson review ===")
    print(review_result)

    if review_result["status"] == "fail":
        return {
            "lecture_request": lecture_request,
            "youtube": youtube_result,
            "research": research_result,
            "lesson": lesson_result,
            "review": review_result,
            "cache": cache_info,
        }


    if output_format == "pptx":
        try:
            pptx_result, _ = create_lesson_pptx(
                lesson_result, lecture_request, uuid4().hex
            )
        except PptxGenerationError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error
        return {
            "lecture_request": lecture_request,
            "youtube": youtube_result,
            "research": research_result,
            "lesson": lesson_result,
            "review": review_result,
            "cache": cache_info,
            "pptx": pptx_result,
        }

    try:
        notion_result = publish_lesson_to_notion(
            lesson_result,
            lecture_request.get("notion_parent_page_id"),
        )
    except NotionPublishError as error:
        return {
            "lecture_request": lecture_request,
            "youtube": youtube_result,
            "research": research_result,
            "lesson": lesson_result,
            "review": review_result,
            "cache": cache_info,
            "notion_warning": str(error),
        }

    print("\n=== Notion page ===")
    print(notion_result["page_url"])

    return {
        "lecture_request": lecture_request,
        "youtube": youtube_result,
        "research": research_result,
        "lesson": lesson_result,
        "review": review_result,
        "cache": cache_info,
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
        youtube_result, youtube_cache_hit = get_youtube_text_with_cache(
            lecture_request["youtube_url"]
        )
        generation_key = build_generation_cache_key(
            dict(lecture_request),
            dict(youtube_result),
        )
        cached_generation = get_cached_json(generation_key)
        generation_cache_hit = bool(
            cached_generation
            and all(
                isinstance(cached_generation.get(key), dict)
                for key in ("research", "lesson", "review")
            )
        )

        if generation_cache_hit and cached_generation:
            research_result = cast(ResearchResult, cached_generation["research"])
            lesson_result = cast(LessonResult, cached_generation["lesson"])
            review_result = cast(ReviewResult, cached_generation["review"])
            update_lecture_job(
                job_id,
                step="review",
                progress=70,
                message="캐시된 강의자료와 검토 결과를 사용했습니다.",
            )
        else:
            update_lecture_job(
                job_id,
                step="research",
                progress=20,
                message=(
                    "캐시된 YouTube 텍스트를 사용해 웹 자료를 검색하고 있습니다."
                    if youtube_cache_hit
                    else "강의 내용을 보완할 웹 자료를 검색하고 있습니다."
                ),
            )
            research_result = search_with_fallback(
                lecture_request, youtube_result
            )
            update_lecture_job(
                job_id,
                step="lesson",
                progress=35,
                message="강의자료를 생성하고 있습니다.",
            )
            lesson_result = create_lesson(
                lecture_request, youtube_result, research_result
            )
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
                research_result,
            )
            set_cached_json(
                generation_key,
                {
                    "research": dict(research_result),
                    "lesson": dict(lesson_result),
                    "review": dict(review_result),
                },
                GENERATION_CACHE_TTL_SECONDS,
            )

        cache_info: CacheInfo = {
            "enabled": is_cache_enabled(),
            "youtube_hit": youtube_cache_hit,
            "generation_hit": generation_cache_hit,
        }

        result: LectureResponse = {
            "lecture_request": lecture_request,
            "youtube": youtube_result,
            "research": research_result,
            "lesson": lesson_result,
            "review": review_result,
            "cache": cache_info,
        }
        if review_result["status"] == "fail":
            update_lecture_job(
                job_id,
                status="completed",
                step="completed",
                progress=100,
                message=(
                    "검토를 통과하지 못해 출력 생성을 중단했습니다."
                ),
                result=result,
            )
            return

        if lecture_request.get("output_format", "notion") == "pptx":
            update_lecture_job(
                job_id,
                step="pptx",
                progress=90,
                message="강의자료를 PPTX 파일로 만들고 있습니다.",
            )
            pptx_result, _ = create_lesson_pptx(
                lesson_result, lecture_request, job_id
            )
            result["pptx"] = pptx_result
            update_lecture_job(
                job_id,
                status="completed",
                step="completed",
                progress=100,
                message="강의자료 생성과 PPTX 파일 생성을 완료했습니다.",
                result=result,
            )
            return

        update_lecture_job(
            job_id,
            step="notion",
            progress=90,
            message="강의자료를 Notion에 저장하고 있습니다.",
        )
        try:
            notion_result = publish_lesson_to_notion(
                lesson_result,
                lecture_request.get("notion_parent_page_id"),
            )
        except NotionPublishError as error:
            result["notion_warning"] = str(error)
            update_lecture_job(
                job_id,
                status="completed",
                step="completed",
                progress=100,
                message=(
                    "Notion 저장은 완료하지 못했지만 강의자료 생성을 완료했습니다."
                ),
                result=result,
            )
            return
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
        PptxGenerationError,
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
    output_format: Annotated[
        Literal["notion", "pptx"], Query(description="출력 형식")
    ] = "notion",
) -> LectureJobCreated:
    """강의자료 생성 작업을 접수하고 즉시 작업 ID를 반환한다."""

    lecture_request: LectureRequest = {
        "youtube_url": youtube_url,
        "audience": audience,
        "duration_minutes": duration_minutes,
        "output_language": output_language,
        "lesson_type": lesson_type,
        "output_format": output_format,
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

@app.get("/lecture/{job_id}/pptx", response_class=FileResponse)
def download_lecture_pptx(job_id: str) -> FileResponse:
    """완료된 작업에서 생성한 PPTX 파일을 다운로드한다."""

    job = get_lecture_job(job_id)
    result = job.get("result")
    pptx_result = result.get("pptx") if result else None
    if job["status"] != "completed" or not pptx_result:
        raise HTTPException(status_code=404, detail="생성된 PPTX 파일이 없습니다.")

    filename = Path(pptx_result["filename"]).name
    file_path = Path(__file__).resolve().parent / "generated" / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="PPTX 파일을 찾을 수 없습니다.")
    return FileResponse(
        file_path,
        filename=filename,
        media_type=(
            "application/vnd.openxmlformats-officedocument."
            "presentationml.presentation"
        ),
    )
