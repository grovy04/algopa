import sys
from pathlib import Path

sys.path.append(str(Path.cwd()))

from agents.lesson import create_lesson_from_test_data
from main_back import LectureRequest, generate_lecture_material


def mock_llm_lesson(monkeypatch, captured=None):
    def fake_create_lesson(
        lecture_request,
        source_material,
        *,
        allow_offline_fallback,
    ):
        if captured is not None:
            captured["lecture_request"] = lecture_request
            captured["source_material"] = source_material
            captured["allow_offline_fallback"] = allow_offline_fallback
        return {
            "title": lecture_request["title"],
            "markdown": (
                f"# {lecture_request['title']}\n\n"
                f"- 학습 대상: {lecture_request['audience']}\n\n"
                "## 5. 확인 퀴즈\n\n"
                + "\n".join(
                    f"### 문제 {index}"
                    for index in range(1, lecture_request["quiz_count"] + 1)
                )
                + "\n\n## 6. 실습 과제\n"
            ),
            "source_url": source_material["source_url"],
            "model": "test-model",
        }

    monkeypatch.setattr("main_back.create_lesson", fake_create_lesson)


def test_create_lesson_from_test_data_returns_markdown():
    """테스트 자료에서 강의교안 Markdown을 조립하는 오프라인 폴백 함수를 검증한다."""
    text = Path("tests/GitHub_info.txt").read_text(encoding="utf-8")
    result = create_lesson_from_test_data(text, title="GitHub 완전 정복")
    assert isinstance(result, str)
    assert "# GitHub 완전 정복" in result
    assert "## 1. 강의 정보" in result
    assert "## 5. 확인 퀴즈" in result
    assert "GitHub" in result


def test_generate_lecture_material_uses_full_development_transcript(monkeypatch):
    captured = {}
    mock_llm_lesson(monkeypatch, captured)
    request = LectureRequest(
        youtube_url="https://youtu.be/example",
        audience="비전공자 초급자",
        duration_minutes=90,
        output_language="ko",
        lesson_type="mixed",
        quiz_count=5,
        include_practice=True,
    )

    result = generate_lecture_material(request)

    assert result["title"] == "GitHub 완전 정복"
    assert result["source_file"] == "tests/GitHub_info.txt"
    assert "# GitHub 완전 정복" in result["markdown"]
    assert "비전공자 초급자" in result["markdown"]
    assert "실습 과제" in result["markdown"]
    assert result["markdown"].count("### 문제 ") == 5
    assert captured["source_material"]["transcript"] == Path(
        "tests/GitHub_info.txt"
    ).read_text(encoding="utf-8")
    assert captured["allow_offline_fallback"] is False
    assert result["model"] == "test-model"
