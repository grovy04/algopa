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

    monkeypatch.setattr(main_back, "get_youtube_text", fake_get_youtube_text)
    monkeypatch.setattr(main_back, "create_lesson", fake_create_lesson)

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