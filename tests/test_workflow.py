from fastapi.testclient import TestClient

import main_back
from main_back import app
from youtube import extract_video_id


client = TestClient(app)


def test_extract_video_id() -> None:
    """일반 URL과 단축 URL에서 같은 영상 ID를 추출한다."""

    video_id = "TnQgBKwiKSU"

    assert extract_video_id(
        f"https://www.youtube.com/watch?v={video_id}"
    ) == video_id
    assert extract_video_id(f"https://youtu.be/{video_id}") == video_id


def test_lecture_endpoint_returns_lesson(monkeypatch, capsys) -> None:
    """강의 요청이 YouTube 텍스트와 강의자료를 반환하는지 확인한다."""

    def fake_get_youtube_text(youtube_url: str):
        """외부 API 호출 없이 사용할 가짜 자막 결과를 반환한다."""

        return {
            "video_id": "TnQgBKwiKSU",
            "source_url": youtube_url,
            "language": "ko",
            "source_type": "youtube_caption",
            "transcript": "테스트용 YouTube 자막입니다.",
        }

    def fake_create_lesson(lecture_request, youtube_result):
        """외부 LLM 호출 없이 사용할 가짜 강의자료를 반환한다."""

        return {
            "title": "테스트 강의",
            "markdown": "# 테스트 강의\n\n테스트 내용",
            "source_url": youtube_result["source_url"],
            "model": "test-model",
        }

    def fake_review_lesson(lecture_request, youtube_result, lesson_result):
        """외부 LLM 호출 없이 통과 검토 결과를 반환한다."""

        return {
            "status": "pass",
            "score": 95,
            "summary": "발행할 수 있습니다.",
            "issues": [],
        }

    def fake_publish_lesson_to_notion(lesson_result, parent_page_id=None):
        """외부 Notion 호출 없이 가짜 페이지 정보를 반환한다."""

        assert lesson_result["title"] == "테스트 강의"
        assert parent_page_id is None
        return {
            "page_id": "notion-page-id",
            "page_url": "https://www.notion.so/notion-page-id",
        }


    monkeypatch.setattr(main_back, "get_youtube_text", fake_get_youtube_text)
    monkeypatch.setattr(main_back, "create_lesson", fake_create_lesson)
    monkeypatch.setattr(main_back, "review_lesson", fake_review_lesson)
    monkeypatch.setattr(
        main_back,
        "publish_lesson_to_notion",
        fake_publish_lesson_to_notion,
    )

    response = client.get(
        "/lecture",
        params={
            "youtube_url": "https://www.youtube.com/watch?v=TnQgBKwiKSU",
            "audience": "비전공 성인 초급자",
            "duration_minutes": 120,
            "output_language": "ko",
            "lesson_type": "mixed",
        },
    )

    assert response.status_code == 200
    assert response.json()["youtube"]["source_type"] == "youtube_caption"
    assert response.json()["youtube"]["transcript"]
    assert response.json()["lesson"]["title"] == "테스트 강의"
    assert response.json()["lesson"]["markdown"].startswith("# 테스트 강의")
    assert "=== Generated lesson ===" in capsys.readouterr().out
    assert response.json()["review"]["status"] == "pass"
    assert response.json()["notion"]["page_id"] == "notion-page-id"


def test_lecture_endpoint_rejects_invalid_duration() -> None:
    """허용 범위를 벗어난 수업 시간을 거절하는지 확인한다."""

    response = client.get(
        "/lecture",
        params={
            "youtube_url": "https://www.youtube.com/watch?v=TnQgBKwiKSU",
            "audience": "초급자",
            "duration_minutes": 10,
            "output_language": "ko",
            "lesson_type": "mixed",
        },
    )

    assert response.status_code == 422

def test_get_youtube_text_uses_audio_fallback(monkeypatch) -> None:
    """자막 수집 실패 시 오디오 음성인식 경로를 사용하는지 확인한다."""

    import youtube

    def fake_fetch_youtube_caption(video_id: str):
        """자막이 없는 상황을 만든다."""

        raise youtube.YoutubeProcessingError("자막 없음")

    def fake_transcribe_youtube_audio(youtube_url: str, video_id: str):
        """외부 호출 없이 가짜 음성인식 결과를 반환한다."""

        return {
            "video_id": video_id,
            "source_url": youtube_url,
            "language": "ko",
            "source_type": "audio_transcription",
            "transcript": "오디오에서 변환한 테스트 텍스트입니다.",
        }

    monkeypatch.setattr(youtube, "fetch_youtube_caption", fake_fetch_youtube_caption)
    monkeypatch.setattr(
        youtube,
        "transcribe_youtube_audio",
        fake_transcribe_youtube_audio,
    )

    result = youtube.get_youtube_text(
        "https://www.youtube.com/watch?v=TnQgBKwiKSU"
    )

    assert result["source_type"] == "audio_transcription"
    assert result["transcript"]

def test_create_lesson_returns_markdown(monkeypatch) -> None:
    """외부 LLM 호출 없이 강의자료 결과 구조를 확인한다."""

    from agents import lesson

    def fake_call_llm(instructions: str, llm_input: str, model: str) -> str:
        """테스트용 Markdown 강의자료를 반환한다."""

        assert "YouTube 텍스트" in llm_input
        assert "교육 전문가" in instructions
        assert model
        return "# 테스트 강의\n\n## 1. 강의 정보\n\n테스트 내용"

    monkeypatch.setattr(lesson, "call_llm", fake_call_llm)

    lecture_request = {
        "youtube_url": "https://www.youtube.com/watch?v=TnQgBKwiKSU",
        "audience": "비전공 성인 초급자",
        "duration_minutes": 120,
        "output_language": "ko",
        "lesson_type": "mixed",
    }
    youtube_result = {
        "video_id": "TnQgBKwiKSU",
        "source_url": "https://www.youtube.com/watch?v=TnQgBKwiKSU",
        "language": "ko",
        "source_type": "youtube_caption",
        "transcript": "테스트용 YouTube 텍스트입니다.",
    }

    result = lesson.create_lesson(lecture_request, youtube_result)

    assert result["title"] == "테스트 강의"
    assert result["markdown"].startswith("# 테스트 강의")
    assert result["source_url"] == youtube_result["source_url"]

def test_publish_lesson_to_notion(monkeypatch) -> None:
    """강의자료가 올바른 Notion 페이지 요청으로 변환되는지 확인한다."""

    import notion

    class FakeResponse:
        """테스트용 Notion API 성공 응답."""

        ok = True
        status_code = 200

        def json(self):
            """생성된 페이지 정보를 반환한다."""

            return {
                "id": "created-page-id",
                "url": "https://www.notion.so/created-page-id",
            }

    def fake_post(url, headers, json, timeout):
        """외부 요청 대신 전송 데이터를 검사한다."""

        assert url == notion.NOTION_API_URL
        assert headers["Authorization"] == "Bearer test-token"
        assert json["parent"]["page_id"] == "parent-page-id"
        assert json["properties"]["title"]["title"][0]["text"]["content"] == (
            "테스트 강의"
        )
        assert json["markdown"].startswith("# 테스트 강의")
        assert timeout == 30
        return FakeResponse()

    monkeypatch.setenv("NOTION_TOKEN", "test-token")
    monkeypatch.setattr(notion.requests, "post", fake_post)

    result = notion.publish_lesson_to_notion(
        {
            "title": "테스트 강의",
            "markdown": "# 테스트 강의\n\n테스트 내용",
            "source_url": "https://youtu.be/TnQgBKwiKSU",
            "model": "test-model",
        },
        "parent-page-id",
    )

    assert result["page_id"] == "created-page-id"
    assert result["page_url"] == "https://www.notion.so/created-page-id"


def test_publish_lesson_to_notion_reports_permission_error(monkeypatch) -> None:
    """Notion 권한 오류를 사용자가 이해할 수 있는 메시지로 변환한다."""

    import notion
    import pytest

    class FakeResponse:
        """테스트용 Notion API 권한 오류 응답."""

        ok = False
        status_code = 403

    monkeypatch.setenv("NOTION_TOKEN", "test-token")
    monkeypatch.setattr(
        notion.requests,
        "post",
        lambda *args, **kwargs: FakeResponse(),
    )

    with pytest.raises(notion.NotionPublishError, match="연결 권한"):
        notion.publish_lesson_to_notion(
            {
                "title": "테스트 강의",
                "markdown": "# 테스트 강의",
                "source_url": "https://youtu.be/TnQgBKwiKSU",
                "model": "test-model",
            },
            "parent-page-id",
        )


def test_review_lesson_fails_when_required_sections_are_missing(monkeypatch) -> None:
    """필수 섹션이 빠진 강의자료를 fail로 판정하는지 확인한다."""

    from agents import review

    def fake_call_review_llm(instructions: str, review_input: str, model: str):
        """외부 LLM 호출 없이 의미 검토 통과 결과를 반환한다."""

        assert "품질 검토자" in instructions
        assert "YouTube 텍스트" in review_input
        assert model
        return {
            "status": "pass",
            "score": 95,
            "summary": "내용 자체에는 문제가 없습니다.",
            "issues": [],
        }

    monkeypatch.setattr(review, "call_review_llm", fake_call_review_llm)
    result = review.review_lesson(
        {
            "youtube_url": "https://youtu.be/TnQgBKwiKSU",
            "audience": "비전공 성인 초급자",
            "duration_minutes": 120,
            "output_language": "ko",
            "lesson_type": "mixed",
            "quiz_count": 1,
            "include_practice": True,
        },
        {
            "video_id": "TnQgBKwiKSU",
            "source_url": "https://youtu.be/TnQgBKwiKSU",
            "language": "ko",
            "source_type": "youtube_caption",
            "transcript": "테스트용 YouTube 텍스트입니다.",
        },
        {
            "title": "미완성 강의",
            "markdown": "# 미완성 강의\n\n본문만 있습니다.",
            "source_url": "https://youtu.be/TnQgBKwiKSU",
            "model": "test-model",
        },
    )
    assert result["status"] == "fail"
    assert result["issues"]


def test_async_lecture_job_reports_progress_and_result(monkeypatch) -> None:
    """비동기 작업이 완료 상태와 최종 결과를 반환하는지 확인한다."""

    def fake_get_youtube_text(youtube_url: str):
        """외부 YouTube 호출 없이 가짜 자막을 반환한다."""

        return {
            "video_id": "TnQgBKwiKSU",
            "source_url": youtube_url,
            "language": "ko",
            "source_type": "youtube_caption",
            "transcript": "테스트용 YouTube 자막입니다.",
        }

    def fake_create_lesson(lecture_request, youtube_result):
        """외부 LLM 호출 없이 가짜 강의자료를 반환한다."""

        return {
            "title": "비동기 테스트 강의",
            "markdown": "# 비동기 테스트 강의\n\n테스트 내용",
            "source_url": youtube_result["source_url"],
            "model": "test-model",
        }

    def fake_review_lesson(lecture_request, youtube_result, lesson_result):
        """외부 LLM 호출 없이 통과 결과를 반환한다."""

        return {
            "status": "pass",
            "score": 95,
            "summary": "발행할 수 있습니다.",
            "issues": [],
        }

    def fake_publish_lesson_to_notion(lesson_result, parent_page_id=None):
        """외부 Notion 호출 없이 가짜 페이지를 반환한다."""

        return {
            "page_id": "async-page-id",
            "page_url": "https://www.notion.so/async-page-id",
        }

    monkeypatch.setattr(main_back, "get_youtube_text", fake_get_youtube_text)
    monkeypatch.setattr(main_back, "create_lesson", fake_create_lesson)
    monkeypatch.setattr(main_back, "review_lesson", fake_review_lesson)
    monkeypatch.setattr(
        main_back,
        "publish_lesson_to_notion",
        fake_publish_lesson_to_notion,
    )
    main_back.lecture_jobs.clear()

    created = client.post(
        "/lecture",
        params={
            "youtube_url": "https://youtu.be/TnQgBKwiKSU",
            "audience": "초급자",
            "duration_minutes": 120,
            "output_language": "ko",
            "lesson_type": "mixed",
        },
    )

    assert created.status_code == 202
    job_id = created.json()["job_id"]
    status = client.get(f"/lecture/{job_id}/status")
    result = client.get(f"/lecture/{job_id}/result")

    assert status.json()["status"] == "completed"
    assert status.json()["progress"] == 100
    assert result.status_code == 200
    assert result.json()["notion"]["page_id"] == "async-page-id"


def test_frontend_polling_uses_backend_progress(monkeypatch) -> None:
    """프론트 진행률이 백엔드 상태 값을 그대로 반영하는지 확인한다."""

    import main_front

    jobs = iter(
        [
            {
                "status": "queued",
                "progress": 5,
                "message": "요청을 접수했습니다.",
            },
            {
                "status": "processing",
                "progress": 70,
                "message": "강의자료를 검토하고 있습니다.",
            },
            {
                "status": "completed",
                "progress": 100,
                "message": "작업을 완료했습니다.",
            },
        ]
    )

    class FakeProgressBar:
        """표시된 진행률을 기록하는 가짜 프로그레스바."""

        def __init__(self):
            self.values = []

        def progress(self, value, text=None):
            """전달된 진행률을 기록한다."""

            self.values.append(value)

    class FakeStatusBox:
        """상태 갱신을 기록하는 가짜 상태 컨테이너."""

        def __init__(self):
            self.states = []

        def update(self, **changes):
            """전달된 상태를 기록한다."""

            self.states.append(changes)

        def write(self, message):
            """단계 메시지를 받는다."""

    progress_bar = FakeProgressBar()
    status_box = FakeStatusBox()
    monkeypatch.setattr(main_front, "get_lecture_job_status", lambda job_id: next(jobs))
    monkeypatch.setattr(main_front, "get_lecture_job_result", lambda job_id: {"ok": True})
    monkeypatch.setattr(main_front.time, "sleep", lambda seconds: None)

    result = main_front.wait_for_lecture_job("job-id", progress_bar, status_box)

    assert result == {"ok": True}
    assert progress_bar.values == [5, 70, 100]
    assert status_box.states[-1]["state"] == "complete"
