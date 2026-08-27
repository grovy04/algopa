"""YouTube 강의자료 생성 요청을 보내는 Streamlit 프런트엔드."""

from typing import Literal, NotRequired, TypedDict

import requests
import streamlit as st


class LectureRequest(TypedDict):
    """강의자료 생성 요청에 사용되는 입력 데이터."""

    youtube_url: str
    audience: str
    duration_minutes: int
    output_language: Literal["ko", "en"]
    lesson_type: Literal["theory", "practice", "mixed"]
    title: NotRequired[str]
    quiz_count: NotRequired[int]
    include_practice: NotRequired[bool]
    notion_parent_page_id: NotRequired[str]


DEFAULT_API_BASE_URL = "http://localhost:8000"
# 강의자료 생성이 끝날 때까지 같은 요청으로 기다린다.
REQUEST_TIMEOUT_SECONDS = 600

LANGUAGE_LABELS: dict[str, Literal["ko", "en"]] = {
    "한국어": "ko",
    "영어": "en",
}
LESSON_TYPE_LABELS: dict[str, Literal["theory", "practice", "mixed"]] = {
    "이론": "theory",
    "실습": "practice",
    "이론 + 실습": "mixed",
}


def build_lecture_request(
    *,
    youtube_url: str,
    title: str,
    audience: str,
    duration_minutes: int,
    output_language: Literal["ko", "en"],
    lesson_type: Literal["theory", "practice", "mixed"],
    quiz_count: int,
    include_practice: bool,
    notion_parent_page_id: str,
) -> LectureRequest:
    """화면 입력값을 API 요청 형식으로 변환하고 빈 선택값은 제외한다."""

    request_data: LectureRequest = {
        "youtube_url": youtube_url.strip(),
        "audience": audience.strip(),
        "duration_minutes": duration_minutes,
        "output_language": output_language,
        "lesson_type": lesson_type,
        "quiz_count": quiz_count,
        "include_practice": include_practice,
    }

    if title.strip():
        request_data["title"] = title.strip()
    if notion_parent_page_id.strip():
        request_data["notion_parent_page_id"] = notion_parent_page_id.strip()

    return request_data


def send_lecture_request(api_base_url: str, request_data: LectureRequest) -> dict:
    """생성을 요청하고 백엔드가 반환한 완료 결과를 받는다."""

    response = requests.post(
        f"{api_base_url.rstrip('/')}/lecture",
        json=request_data,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.json()


st.set_page_config(page_title="YouTube 강의자동화", page_icon="🎓")
st.title("YouTube 강의자동화")
st.caption("YouTube URL과 강의 조건을 입력해 백엔드로 전달합니다.")

with st.sidebar:
    st.subheader("연결 설정")
    api_base_url = st.text_input("백엔드 주소", value=DEFAULT_API_BASE_URL)

with st.form("lecture_request_form"):
    youtube_url = st.text_input(
        "YouTube URL *",
        placeholder="https://youtu.be/VIDEO_ID",
    )
    title = st.text_input("강의 제목", placeholder="비워 두면 추후 LLM이 생성합니다.")
    audience = st.text_input(
        "학습 대상 *",
        value="비전공 성인 초급자",
    )
    duration_minutes = st.number_input(
        "수업 시간(분) *",
        min_value=30,
        max_value=480,
        value=120,
        step=10,
    )

    left_column, right_column = st.columns(2)
    with left_column:
        language_label = st.selectbox("결과 언어 *", list(LANGUAGE_LABELS))
        quiz_count = st.number_input(
            "퀴즈 수",
            min_value=0,
            max_value=20,
            value=5,
            step=1,
        )
    with right_column:
        lesson_type_label = st.selectbox("강의 유형 *", list(LESSON_TYPE_LABELS))
        include_practice = st.checkbox("실습 과제 포함", value=True)

    notion_parent_page_id = st.text_input(
        "Notion 상위 페이지 ID",
        placeholder="예: 1429989f-e8ac-4eff-bc8f-57f56486db54",
        help="Notion 하위 페이지 발행이 필요할 때 상위 페이지 ID를 입력합니다.",
    )
    submitted = st.form_submit_button("요청 전달", type="primary")

if submitted:
    if not youtube_url.strip() or not audience.strip():
        st.error("YouTube URL과 학습 대상은 필수 입력값입니다.")
    elif not api_base_url.strip():
        st.error("백엔드 주소를 입력해 주세요.")
    else:
        lecture_request = build_lecture_request(
            youtube_url=youtube_url,
            title=title,
            audience=audience,
            duration_minutes=int(duration_minutes),
            output_language=LANGUAGE_LABELS[language_label],
            lesson_type=LESSON_TYPE_LABELS[lesson_type_label],
            quiz_count=int(quiz_count),
            include_practice=include_practice,
            notion_parent_page_id=notion_parent_page_id,
        )

        try:
            with st.spinner("강의자료를 생성하고 있습니다. 완료될 때까지 기다려 주세요..."):
                result = send_lecture_request(api_base_url, lecture_request)
        except requests.ConnectionError:
            st.error("백엔드에 연결할 수 없습니다. FastAPI 서버 실행 여부를 확인해 주세요.")
        except requests.Timeout:
            st.error("백엔드 응답 시간이 초과되었습니다.")
        except requests.HTTPError as error:
            response = error.response
            try:
                error_detail = response.json()
            except ValueError:
                error_detail = response.text
            st.error(f"백엔드가 오류를 반환했습니다. (HTTP {response.status_code})")
            st.json(error_detail)
        except requests.RequestException as error:
            st.error(f"요청 전달 중 오류가 발생했습니다: {error}")
        else:
            st.success(result.get("message", "처리 결과를 받았습니다."))
            lecture_material = result.get("lecture_material", {})
            st.subheader(str(lecture_material.get("title", "생성된 강의자료")))
            st.write(lecture_material.get("summary", ""))
            notion_result = lecture_material.get("notion")
            if isinstance(notion_result, dict) and notion_result.get("page_url"):
                st.link_button("Notion 페이지 열기", str(notion_result["page_url"]))
            st.subheader("전체 처리 결과")
            st.json(lecture_material)
