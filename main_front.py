"""강의자료 생성 API를 사용하는 Streamlit 입력 화면."""

from __future__ import annotations

import time
from typing import Any, Literal

import requests
import streamlit as st


BACKEND_LECTURE_URL = "http://127.0.0.1:8000/lecture"
JOB_TIMEOUT_SECONDS = 600
POLL_INTERVAL_SECONDS = 1

LANGUAGE_OPTIONS = {"한국어": "ko", "영어": "en"}
LESSON_TYPE_OPTIONS = {
    "이론 + 실습": "mixed",
    "이론": "theory",
    "실습": "practice",
}
OUTPUT_FORMAT_OPTIONS = {"Notion": "notion", "PPTX": "pptx"}


def request_backend(
    method: Literal["GET", "POST"],
    url: str,
    params: dict[str, object] | None = None,
) -> dict[str, Any]:
    """FastAPI 백엔드에 강의자료 생성을 요청한다."""

    try:
        response = requests.request(method, url, params=params, timeout=30)
    except requests.ConnectionError as error:
        raise RuntimeError(
            "백엔드에 연결할 수 없습니다. FastAPI 서버가 실행 중인지 확인해 주세요."
        ) from error
    except requests.Timeout as error:
        raise RuntimeError("백엔드 응답 시간이 초과되었습니다.") from error
    except requests.RequestException as error:
        raise RuntimeError("백엔드 요청 중 오류가 발생했습니다.") from error

    if not response.ok:
        try:
            detail = response.json().get("detail")
        except (ValueError, AttributeError):
            detail = None
        message = detail or f"백엔드 요청에 실패했습니다. (HTTP {response.status_code})"
        raise RuntimeError(str(message))

    try:
        return response.json()
    except ValueError as error:
        raise RuntimeError("백엔드가 올바른 JSON 응답을 반환하지 않았습니다.") from error


def create_lecture_job(params: dict[str, object]) -> str:
    """백엔드에 비동기 강의자료 작업을 생성하고 작업 ID를 반환한다."""

    response = request_backend("POST", BACKEND_LECTURE_URL, params)
    job_id = response.get("job_id")
    if not isinstance(job_id, str) or not job_id:
        raise RuntimeError("백엔드가 작업 ID를 반환하지 않았습니다.")
    return job_id


def get_lecture_job_status(job_id: str) -> dict[str, Any]:
    """작업의 현재 단계와 진행률을 조회한다."""

    return request_backend("GET", f"{BACKEND_LECTURE_URL}/{job_id}/status")


def get_lecture_job_result(job_id: str) -> dict[str, Any]:
    """완료된 작업의 강의자료 결과를 조회한다."""

    return request_backend("GET", f"{BACKEND_LECTURE_URL}/{job_id}/result")


def wait_for_lecture_job(
    job_id: str,
    progress_bar: Any,
    status_box: Any,
) -> dict[str, Any]:
    """완료 또는 실패할 때까지 작업 상태를 조회하고 화면을 갱신한다."""

    deadline = time.monotonic() + JOB_TIMEOUT_SECONDS
    last_message = ""
    while time.monotonic() < deadline:
        job = get_lecture_job_status(job_id)
        progress = max(0, min(100, int(job.get("progress", 0))))
        message = str(job.get("message", "작업 상태를 확인하고 있습니다."))
        progress_bar.progress(progress, text=f"진행률: {progress}%")
        status_box.update(label=message, state="running", expanded=True)
        if message != last_message:
            status_box.write(message)
            last_message = message

        if job.get("status") == "completed":
            status_box.update(label=message, state="complete", expanded=False)
            return get_lecture_job_result(job_id)
        if job.get("status") == "failed":
            error_message = str(job.get("error") or message)
            status_box.update(label=error_message, state="error", expanded=True)
            raise RuntimeError(error_message)
        time.sleep(POLL_INTERVAL_SECONDS)

    status_box.update(label="작업 시간이 초과되었습니다.", state="error")
    raise RuntimeError("강의자료 생성 시간이 초과되었습니다.")


def build_request_params(
    youtube_url: str,
    audience: str,
    duration_minutes: int,
    output_language: str,
    lesson_type: str,
    title: str,
    quiz_count: int,
    include_practice: bool,
    notion_parent_page_id: str,
    output_format: str,
) -> dict[str, object]:
    """화면 입력값을 FastAPI 쿼리 매개변수로 변환한다."""

    params: dict[str, object] = {
        "youtube_url": youtube_url.strip(),
        "audience": audience.strip(),
        "duration_minutes": duration_minutes,
        "output_language": output_language,
        "lesson_type": lesson_type,
        "quiz_count": quiz_count,
        "include_practice": include_practice,
        "output_format": output_format,
    }
    if title.strip():
        params["title"] = title.strip()
    if notion_parent_page_id.strip():
        params["notion_parent_page_id"] = notion_parent_page_id.strip()
    return params


def download_pptx(job_id: str) -> bytes:
    """완료된 작업의 PPTX 파일 데이터를 가져온다."""

    try:
        response = requests.get(
            f"{BACKEND_LECTURE_URL}/{job_id}/pptx",
            timeout=30,
        )
    except requests.RequestException as error:
        raise RuntimeError("PPTX 파일을 가져오지 못했습니다.") from error
    if not response.ok:
        raise RuntimeError(
            f"PPTX 다운로드에 실패했습니다. (HTTP {response.status_code})"
        )
    return response.content


def show_result(result: dict[str, Any], job_id: str) -> None:
    """생성된 강의자료와 선택한 출력 결과를 화면에 표시한다."""

    lesson = result.get("lesson", {})
    notion = result.get("notion", {})
    notion_url = notion.get("page_url", "")
    notion_warning = str(result.get("notion_warning", ""))
    pptx = result.get("pptx", {})
    review = result.get("review", {})
    cache = result.get("cache", {})
    review_status = review.get("status", "fail")
    review_score = int(review.get("score", 0))

    output_format = result.get("lecture_request", {}).get(
        "output_format", "notion"
    )
    output_label = "Notion 저장" if output_format == "notion" else "PPTX 생성"
    if review_status == "fail":
        st.error(f"검토를 통과하지 못해 {output_label}을 중단했습니다.")
    elif notion_warning:
        st.warning(
            "Notion 저장을 완료하지 못했지만 강의자료 생성은 완료했습니다. "
            "페이지 하단에서 결과를 확인할 수 있습니다."
        )
        st.caption(notion_warning)
    elif review_status == "warning":
        st.warning(f"개선할 항목이 있지만 {output_label}을 완료했습니다.")
    else:
        st.success(f"강의자료 검토와 {output_label}을 완료했습니다.")
    if cache.get("generation_hit"):
        st.info("이전에 생성한 강의자료와 검토 결과를 SQLite에서 불러왔습니다.")
    elif cache.get("youtube_hit"):
        st.info("캐시된 YouTube 텍스트를 사용해 강의자료를 생성했습니다.")
    if notion_url:
        st.link_button("Notion 페이지 열기", notion_url)
    if pptx.get("filename"):
        try:
            pptx_data = download_pptx(job_id)
        except RuntimeError as error:
            st.error(str(error))
        else:
            st.download_button(
                "PPTX 다운로드",
                data=pptx_data,
                file_name=str(pptx["filename"]),
                mime=(
                    "application/vnd.openxmlformats-officedocument."
                    "presentationml.presentation"
                ),
                icon=":material/download:",
                width="stretch",
            )

    with st.container(border=True):
        st.subheader("검토 결과")
        st.progress(review_score, text=f"품질 점수: {review_score}점")
        st.write(review.get("summary", "검토 결과가 없습니다."))

        issues = review.get("issues", [])
        if issues:
            for issue in issues:
                st.markdown(
                    f"- **{issue.get('category', 'quality')}**: "
                    f"{issue.get('message', '')}  \n"
                    f"  제안: {issue.get('suggestion', '')}"
                )
        else:
            st.caption("발견된 문제가 없습니다.")
    if not notion_warning:
        st.subheader(lesson.get("title", "생성된 강의자료"))
        st.markdown(lesson.get("markdown", ""))

    with st.expander("YouTube 텍스트 수집 정보"):
        youtube = result.get("youtube", {})
        st.write(f"수집 방식: {youtube.get('source_type', '-')}")
        st.write(f"언어: {youtube.get('language', '-')}")
        st.write(f"출처: {youtube.get('source_url', '-')}")


    research = result.get("research", {})
    with st.expander("웹 보완 자료"):
        sources = research.get("sources", [])
        if sources:
            for source in sources:
                st.link_button(
                    str(source.get("title", "웹 출처")),
                    str(source.get("url", "")),
                    icon=":material/open_in_new:",
                    width="stretch",
                )
        else:
            st.caption(research.get("warning", "사용된 웹 보완 자료가 없습니다."))
    if notion_warning:
        with st.container(border=True):
            st.subheader("Notion에 저장할 강의자료")
            st.caption(
                "Notion 연동 없이도 아래 내용을 확인하거나 Markdown 파일로 저장할 수 있습니다."
            )
            lesson_markdown = str(lesson.get("markdown", ""))
            st.markdown(lesson_markdown)
            st.download_button(
                "Markdown 다운로드",
                data=lesson_markdown,
                file_name="lecture.md",
                mime="text/markdown",
                icon=":material/download:",
                width="stretch",
            )

def main() -> None:
    """Streamlit 강의자료 생성 화면을 구성한다."""

    st.set_page_config(page_title="ALGOPA(AI 강의자료 생성기)", page_icon="📚")
    st.title("📚 ALGOPA(AI 강의자료 생성기)")
    st.caption(
        "YouTube 영상으로 강의자료를 만들고 Notion 또는 PPTX로 출력합니다."
    )

    with st.form("lecture_form"):
        youtube_url = st.text_input(
            "YouTube URL *",
            placeholder="https://www.youtube.com/watch?v=...",
        )
        title = st.text_input(
            "강의 제목",
            placeholder="비워두면 자동으로 생성합니다.",
        )
        audience = st.text_input(
            "학습 대상 *",
            placeholder="예: 비전공 성인 초급자",
        )
        output_format_label = st.segmented_control(
            "출력 형식 *",
            options=list(OUTPUT_FORMAT_OPTIONS),
            default="Notion",
        )

        left_column, right_column = st.columns(2)
        with left_column:
            duration_minutes = st.number_input(
                "수업 시간(분) *",
                min_value=30,
                max_value=480,
                value=120,
                step=30,
            )
            output_language_label = st.selectbox(
                "결과 언어 *", options=list(LANGUAGE_OPTIONS)
            )
            quiz_count = st.number_input(
                "퀴즈 수", min_value=0, max_value=20, value=5, step=1
            )

        with right_column:
            lesson_type_label = st.selectbox(
                "강의 유형 *", options=list(LESSON_TYPE_OPTIONS)
            )
            include_practice = st.checkbox("실습 과제 포함", value=True)
            notion_parent_page_id = st.text_input(
                "Notion 상위 페이지 ID",
                placeholder="비워두면 .env의 NOTION_PAGE_ID를 사용합니다.",
            )

        is_submitted = st.form_submit_button(
            "강의자료 생성",
            type="primary",
            width="stretch",
        )

    if not is_submitted:
        return
    if not youtube_url.strip() or not audience.strip():
        st.error("YouTube URL과 학습 대상을 입력해 주세요.")
        return

    params = build_request_params(
        youtube_url=youtube_url,
        audience=audience,
        duration_minutes=int(duration_minutes),
        output_language=LANGUAGE_OPTIONS[output_language_label],
        lesson_type=LESSON_TYPE_OPTIONS[lesson_type_label],
        title=title,
        quiz_count=int(quiz_count),
        include_practice=include_practice,
        notion_parent_page_id=notion_parent_page_id,
        output_format=OUTPUT_FORMAT_OPTIONS[output_format_label or "Notion"],
    )

    progress_area = st.container(border=True)
    with progress_area:
        status_box = st.status(
            "강의자료 생성 요청을 준비하고 있습니다.",
            expanded=True,
        )
        progress_bar = st.progress(0, text="진행률: 0%")

    try:
        job_id = create_lecture_job(params)
        result = wait_for_lecture_job(job_id, progress_bar, status_box)
    except RuntimeError as error:
        status_box.update(label=str(error), state="error", expanded=True)
        st.error(str(error))
        return

    show_result(result, job_id)


if __name__ == "__main__":
    main()
