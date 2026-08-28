<<<<<<< HEAD
"""
강의자료 뚝딱이 (Ddukddak-i) — Streamlit Frontend

백엔드(main_back.py)의 단일 동기 엔드포인트 `GET /lecture`를 호출한다.
이 엔드포인트는 요청 안에서 YouTube 텍스트 수집 → 강의자료 생성(LangGraph)
→ Notion 발행까지 한 번에 처리하고 결과를 반환한다 (작업 큐/폴링 없음).

실행: streamlit run main_front.py
"""

from __future__ import annotations

=======
"""강의자료 생성 API를 사용하는 Streamlit 입력 화면."""

from __future__ import annotations

import time
>>>>>>> 9d147ee0e736d165cba0182a6bf9cc2a9d9ebf3e
from typing import Any, Literal

import requests
import streamlit as st

<<<<<<< HEAD
# --------------------------------------------------------------------------
# 설정
# --------------------------------------------------------------------------

try:
    API_BASE_URL = st.secrets.get("API_BASE_URL", "http://localhost:8000")
except Exception:
    # secrets.toml 파일이 아예 없는 경우에도 기본값으로 동작하도록 한다.
    API_BASE_URL = "http://localhost:8000"
REQUEST_TIMEOUT_SECONDS = 300  # 자막 수집 + LLM 생성 + Notion 발행을 한 번에 기다림

LESSON_TYPE_LABELS = {
    "theory": "이론",
    "practice": "실습",
    "mixed": "이론+실습",
}

SOURCE_TYPE_LABELS = {
    "youtube_caption": "YouTube 자막",
    "audio_transcription": "음성 인식(Whisper 대체)",
}

st.set_page_config(
    page_title="강의자료 뚝딱이",
    page_icon="📚",
    layout="wide",
)


# --------------------------------------------------------------------------
# 세션 상태
# --------------------------------------------------------------------------

def init_session_state() -> None:
    defaults = {"result": None, "error": None}
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


init_session_state()


# --------------------------------------------------------------------------
# API 클라이언트
# --------------------------------------------------------------------------

def request_lecture(params: dict[str, Any]) -> dict[str, Any] | None:
    """GET /lecture 호출. 실패 시 상세 오류를 화면에 표시하고 None을 반환한다."""

    # requests가 None 값을 쿼리스트링에 그대로 넣지 않도록 정리한다.
    clean_params = {k: v for k, v in params.items() if v is not None}

    try:
        resp = requests.get(
            f"{API_BASE_URL}/lecture",
            params=clean_params,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        st.error(f"백엔드에 연결하지 못했습니다: {exc}")
        return None

    if not resp.ok:
        detail = resp.text
        try:
            detail = resp.json().get("detail", detail)
        except ValueError:
            pass
        st.error(f"요청 실패 (HTTP {resp.status_code}): {detail}")
        return None

    try:
        return resp.json()
    except ValueError:
        st.error("백엔드 응답을 해석하지 못했습니다.")
        return None


# --------------------------------------------------------------------------
# 사이드바 — 입력 폼
# --------------------------------------------------------------------------

def render_sidebar_form() -> None:
    st.sidebar.header("📥 강의자료 생성 요청")
    st.sidebar.caption(
        "제출하면 자막 수집 → 강의자료 생성 → Notion 발행이 순서대로 "
        "실행됩니다. 완료까지 다소 시간이 걸릴 수 있습니다."
    )

    with st.sidebar.form("lecture_form"):
=======

BACKEND_LECTURE_URL = "http://127.0.0.1:8000/lecture"
JOB_TIMEOUT_SECONDS = 600
POLL_INTERVAL_SECONDS = 1

LANGUAGE_OPTIONS = {"한국어": "ko", "영어": "en"}
LESSON_TYPE_OPTIONS = {
    "이론 + 실습": "mixed",
    "이론": "theory",
    "실습": "practice",
}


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
    }
    if title.strip():
        params["title"] = title.strip()
    if notion_parent_page_id.strip():
        params["notion_parent_page_id"] = notion_parent_page_id.strip()
    return params


def show_result(result: dict[str, Any]) -> None:
    """생성된 강의자료와 Notion 페이지 링크를 화면에 표시한다."""

    lesson = result.get("lesson", {})
    notion = result.get("notion", {})
    notion_url = notion.get("page_url", "")
    review = result.get("review", {})
    review_status = review.get("status", "fail")
    review_score = int(review.get("score", 0))

    if review_status == "fail":
        st.error("검토를 통과하지 못해 Notion에 저장하지 않았습니다.")
    elif review_status == "warning":
        st.warning("개선할 항목이 있지만 Notion 저장을 완료했습니다.")
    else:
        st.success("강의자료 검토와 Notion 저장이 완료되었습니다.")
    if notion_url:
        st.link_button("Notion 페이지 열기", notion_url)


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
    st.subheader(lesson.get("title", "생성된 강의자료"))
    st.markdown(lesson.get("markdown", ""))

    with st.expander("YouTube 텍스트 수집 정보"):
        youtube = result.get("youtube", {})
        st.write(f"수집 방식: {youtube.get('source_type', '-')}")
        st.write(f"언어: {youtube.get('language', '-')}")
        st.write(f"출처: {youtube.get('source_url', '-')}")


def main() -> None:
    """Streamlit 강의자료 생성 화면을 구성한다."""

    st.set_page_config(page_title="AI 강의자료 생성기", page_icon="📚")
    st.title("📚 AI 강의자료 생성기")
    st.caption("YouTube 영상으로 강의자료를 만들고 Notion에 저장합니다.")

    with st.form("lecture_form"):
>>>>>>> 9d147ee0e736d165cba0182a6bf9cc2a9d9ebf3e
        youtube_url = st.text_input(
            "YouTube URL *",
            placeholder="https://www.youtube.com/watch?v=...",
        )
<<<<<<< HEAD
        title = st.text_input("강의 제목 (선택)", placeholder="미입력 시 자동 생성")
        audience = st.text_input("학습 대상 *", value="비전공 성인 초급자")
        duration_minutes = st.slider(
            "수업 시간 (분) *", min_value=30, max_value=480, value=120, step=10
        )
        output_language = st.selectbox("결과 언어 *", ["한국어", "영어"], index=0)
        lesson_type: Literal["theory", "practice", "mixed"] = st.selectbox(
            "강의 유형 *",
            options=["mixed", "theory", "practice"],
            format_func=lambda v: LESSON_TYPE_LABELS[v],
        )
        quiz_count = st.number_input("퀴즈 수 (선택)", min_value=0, max_value=20, value=5)
        include_practice = st.checkbox("실습 과제 포함", value=True)
        notion_parent_page_id = st.text_input(
            "Notion 상위 페이지 ID (선택)",
            placeholder="미입력 시 서버의 NOTION_PAGE_ID 사용",
        )

        submitted = st.form_submit_button(
            "🚀 생성 및 Notion 발행 시작", use_container_width=True
        )

    if not submitted:
        return

    if not youtube_url.strip():
        st.sidebar.error("YouTube URL은 필수입니다.")
        return

    params = {
        "youtube_url": youtube_url.strip(),
        "audience": audience.strip(),
        "duration_minutes": int(duration_minutes),
        "output_language": "ko" if output_language == "한국어" else "en",
        "lesson_type": lesson_type,
        "title": title.strip() or None,
        "quiz_count": int(quiz_count),
        "include_practice": include_practice,
        "notion_parent_page_id": notion_parent_page_id.strip() or None,
    }

    st.session_state.result = None
    st.session_state.error = None

    with st.spinner(
        "자막 수집 → 강의자료 생성 → Notion 발행 중입니다... "
        "영상 길이에 따라 몇 분 걸릴 수 있어요."
    ):
        result = request_lecture(params)

    if result:
        st.session_state.result = result
        st.rerun()


# --------------------------------------------------------------------------
# 결과 렌더링
# --------------------------------------------------------------------------

def render_youtube_section(youtube: dict[str, Any]) -> None:
    st.subheader("🎬 YouTube 수집 결과")
    cols = st.columns(3)
    cols[0].metric("영상 ID", youtube.get("video_id", "-"))
    cols[1].metric("언어", youtube.get("language", "-"))
    cols[2].metric(
        "수집 방식",
        SOURCE_TYPE_LABELS.get(youtube.get("source_type", ""), youtube.get("source_type", "-")),
    )
    st.markdown(f"[원본 영상 열기]({youtube.get('source_url', '')})")

    with st.expander("전체 자막/전사 텍스트 보기"):
        st.text_area(
            "transcript",
            value=youtube.get("transcript", ""),
            height=250,
            label_visibility="collapsed",
        )


def render_lesson_section(lesson: dict[str, Any]) -> None:
    st.subheader("📝 생성된 강의자료")
    st.markdown(f"**제목:** {lesson.get('title', '(제목 없음)')}")
    st.caption(f"생성 모델: {lesson.get('model', '-')}  ·  출처: {lesson.get('source_url', '-')}")

    st.markdown("---")
    st.markdown(lesson.get("markdown", "*생성된 내용이 없습니다.*"))

    st.download_button(
        "⬇️ Markdown 파일로 다운로드",
        data=lesson.get("markdown", ""),
        file_name=f"{lesson.get('title', 'lesson')}.md",
        mime="text/markdown",
        use_container_width=True,
    )


def render_notion_section(notion: dict[str, Any]) -> None:
    st.subheader("🎉 Notion 발행 완료")
    page_url = notion.get("page_url")
    if page_url:
        st.success("Notion 페이지가 생성되었습니다.")
        st.link_button("📄 Notion에서 열기", page_url, use_container_width=True)
        st.code(page_url, language="text")
    else:
        st.warning("Notion 페이지 URL을 찾을 수 없습니다.")
    st.caption(f"페이지 ID: {notion.get('page_id', '-')}")


def render_request_summary(lecture_request: dict[str, Any]) -> None:
    with st.expander("📋 요청 조건 다시 보기"):
        st.json(lecture_request)


def render_result() -> None:
    result = st.session_state.result
    if not result:
        st.info("왼쪽 사이드바에서 YouTube URL과 옵션을 입력하고 생성을 시작하세요.")
        return

    render_notion_section(result["notion"])
    st.divider()
    render_lesson_section(result["lesson"])
    st.divider()
    render_youtube_section(result["youtube"])
    st.divider()
    render_request_summary(result["lecture_request"])


# --------------------------------------------------------------------------
# 엔트리 포인트
# --------------------------------------------------------------------------

def main() -> None:
    st.title("📚 강의자료 뚝딱이")
    st.caption(
        "YouTube 영상 자막(또는 음성 인식) → LangGraph 기반 강의자료 생성 "
        "→ Notion 자동 발행"
    )

    render_sidebar_form()
    render_result()


if __name__ == "__main__":
    main()
=======
        title = st.text_input(
            "강의 제목",
            placeholder="비워두면 자동으로 생성합니다.",
        )
        audience = st.text_input(
            "학습 대상 *",
            placeholder="예: 비전공 성인 초급자",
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

    show_result(result)


if __name__ == "__main__":
    main()
>>>>>>> 9d147ee0e736d165cba0182a6bf9cc2a9d9ebf3e
