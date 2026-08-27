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

    def fake_create_lesson(lecture_request, youtube_result, research_result=None):
        """외부 LLM 호출 없이 사용할 가짜 강의자료를 반환한다."""

        return {
            "title": "테스트 강의",
            "markdown": "# 테스트 강의\n\n테스트 내용",
            "source_url": youtube_result["source_url"],
            "model": "test-model",
        }

    def fake_review_lesson(
        lecture_request, youtube_result, lesson_result, research_result=None
    ):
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


def test_review_lesson_warns_when_required_sections_are_missing(monkeypatch) -> None:
    """필수 섹션 누락을 발행 가능한 warning으로 판정하는지 확인한다."""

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
    assert result["status"] == "warning"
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

    def fake_create_lesson(lecture_request, youtube_result, research_result=None):
        """외부 LLM 호출 없이 가짜 강의자료를 반환한다."""

        return {
            "title": "비동기 테스트 강의",
            "markdown": "# 비동기 테스트 강의\n\n테스트 내용",
            "source_url": youtube_result["source_url"],
            "model": "test-model",
        }

    def fake_review_lesson(
        lecture_request, youtube_result, lesson_result, research_result=None
    ):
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

def test_create_lesson_pptx_fills_template(monkeypatch, tmp_path) -> None:
    """강의자료 내용이 PPTX 템플릿 자리표시자에 채워지는지 확인한다."""

    import zipfile

    import pptx

    monkeypatch.setattr(pptx, "GENERATED_DIR", tmp_path)
    result, output_path = pptx.create_lesson_pptx(
        {
            "title": "테스트 PPTX 강의",
            "markdown": (
                "# 테스트 PPTX 강의\n\n"
                "## 2. 학습 목표\n\n- 핵심 개념을 설명한다.\n"
                "## 3. 핵심 개념\n\n- 템플릿 기반 생성\n"
                "## 5. 확인 퀴즈\n\n- 템플릿의 장점은?\n"
                "## 7. 핵심 요약\n\n- 내용을 자동 배치한다."
            ),
            "source_url": "https://youtu.be/TnQgBKwiKSU",
            "model": "test-model",
        },
        {
            "youtube_url": "https://youtu.be/TnQgBKwiKSU",
            "audience": "초급자",
            "duration_minutes": 60,
            "output_language": "ko",
            "lesson_type": "mixed",
            "output_format": "pptx",
        },
        "test-job",
    )

    assert result["filename"] == "lecture-test-job.pptx"
    assert output_path.is_file()
    with zipfile.ZipFile(output_path) as pptx_zip:
        slide_xml = "".join(
            pptx_zip.read(name).decode("utf-8")
            for name in pptx_zip.namelist()
            if name.startswith("ppt/slides/slide") and name.endswith(".xml")
        )
    assert "테스트 PPTX 강의" in slide_xml
    assert "핵심 개념을 설명한다." in slide_xml
    assert "{{TITLE}}" not in slide_xml

def test_search_supplementary_material_returns_three_sources(monkeypatch) -> None:
    """Tavily 검색 결과를 최대 세 개의 보완 출처로 정리하는지 확인한다."""

    import research

    class FakeSearch:
        """외부 검색 호출 없이 결과를 반환하는 가짜 Tavily 도구."""

        def __init__(self, **kwargs):
            """검색 옵션을 확인한다."""

            assert kwargs["max_results"] == 3

        def invoke(self, search_input):
            """테스트용 검색 결과를 반환한다."""

            assert "query" in search_input
            return {
                "results": [
                    {
                        "title": f"출처 {index}",
                        "url": f"https://example.com/{index}",
                        "content": f"보완 내용 {index}",
                    }
                    for index in range(1, 5)
                ]
            }

    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setattr(research, "TavilySearch", FakeSearch)
    result = research.search_supplementary_material(
        {
            "youtube_url": "https://youtu.be/TnQgBKwiKSU",
            "audience": "초급자",
            "duration_minutes": 60,
            "output_language": "ko",
            "lesson_type": "mixed",
            "title": "LangGraph 기초",
        },
        {
            "video_id": "TnQgBKwiKSU",
            "source_url": "https://youtu.be/TnQgBKwiKSU",
            "language": "ko",
            "source_type": "youtube_caption",
            "transcript": "테스트 자막",
        },
    )

    assert len(result["sources"]) == 3
    assert result["sources"][0]["url"] == "https://example.com/1"

def test_pptx_slide_count_grows_with_lesson_content() -> None:
    """강의 내용이 많으면 PPTX 슬라이드 명세가 8장보다 늘어나는지 확인한다."""

    import pptx

    concepts = "\n".join(
        f"### 핵심 개념 {index}\n정의와 중요한 이유를 설명합니다.\n"
        f"구체적인 적용 사례 {index}를 살펴봅니다."
        for index in range(1, 9)
    )
    lesson = {
        "title": "동적 슬라이드 테스트",
        "markdown": (
            "# 동적 슬라이드 테스트\n\n"
            "## 2. 학습 목표\n- 목표 1\n- 목표 2\n- 목표 3\n\n"
            f"## 3. 핵심 개념\n{concepts}\n\n"
            "## 4. 강의 진행안\n- 도입\n- 설명\n- 적용\n- 정리\n\n"
            "## 5. 확인 퀴즈\n- 질문 1\n- 정답 1\n- 해설 1\n\n"
            "## 6. 실습 과제\n- 단계 1\n- 단계 2\n\n"
            "## 7. 핵심 요약\n- 요약 1\n- 요약 2\n- 요약 3\n\n"
            "## 8. 출처\n- YouTube"
        ),
        "source_url": "https://youtu.be/TnQgBKwiKSU",
        "model": "test-model",
    }
    request = {
        "youtube_url": "https://youtu.be/TnQgBKwiKSU",
        "audience": "초급자",
        "duration_minutes": 120,
        "output_language": "ko",
        "lesson_type": "mixed",
        "output_format": "pptx",
    }

    specs = pptx.build_slide_specs(lesson, request)

    assert len(specs) > 8
    assert any("(2/" in spec["title"] for spec in specs)

def test_pptx_long_sentence_is_preserved_without_ellipsis() -> None:
    """긴 문장을 축약하지 않고 모든 단어를 다음 항목으로 이어서 보존한다."""

    import pptx

    sentence = (
        "MCP는 LLM의 컨텍스트 제공 방식을 표준화한 개방형 프로토콜이며 "
        "AI 모델이 다양한 데이터 소스와 도구에 연결될 때 공통 인터페이스를 제공합니다"
    )

    parts = pptx.split_long_text(sentence, max_length=35)

    assert len(parts) > 1
    assert " ".join(parts) == sentence
    assert all("..." not in part and "…" not in part for part in parts)
    assert all(len(part) <= 35 for part in parts)

def test_pptx_keeps_each_quiz_question_and_four_choices_together() -> None:
    """질문과 보기 네 개를 한 장에 두고 정답과 해설은 다음 장에 둔다."""

    import pptx

    lesson = {
        "title": "퀴즈 슬라이드 테스트",
        "markdown": (
            "# 퀴즈 슬라이드 테스트\n\n"
            "## 2. 학습 목표\n- 목표\n\n"
            "## 3. 핵심 개념\n- 개념\n\n"
            "## 5. 확인 퀴즈\n"
            "### 문제 1\n"
            "질문: Git과 GitHub의 차이는 무엇인가요?\n"
            "Git은 온라인 저장소이다.\n"
            "Git은 버전 관리 도구이고 GitHub는 저장소 공유 서비스이다.\n"
            "둘은 완전히 같다.\n"
            "Git은 인터넷이 있어야만 동작한다.\n"
            "정답: 2)\n"
            "해설: Git은 로컬에서도 사용할 수 있습니다.\n\n"
            "## 7. 핵심 요약\n- 요약\n"
        ),
        "source_url": "https://youtu.be/example",
        "model": "test-model",
    }
    request = {
        "youtube_url": "https://youtu.be/example",
        "audience": "초급자",
        "duration_minutes": 60,
        "output_language": "ko",
        "lesson_type": "mixed",
        "output_format": "pptx",
    }

    specs = pptx.build_slide_specs(lesson, request)
    question_slide = next(spec for spec in specs if spec["title"] == "문제 1")
    answer_slide = next(
        spec for spec in specs if spec["title"] == "문제 1 정답과 해설"
    )

    assert question_slide["lines"][0].startswith("질문:")
    assert question_slide["lines"][1].startswith("1) ")
    assert question_slide["lines"][4].startswith("4) ")
    assert len(question_slide["lines"]) == 5
    assert answer_slide["lines"] == [
        "정답: 2)",
        "해설: Git은 로컬에서도 사용할 수 있습니다.",
    ]

def test_pptx_renders_markdown_table_as_native_powerpoint_table(
    monkeypatch, tmp_path
) -> None:
    """Markdown 표가 글머리표 문자열이 아니라 네이티브 PPT 표로 생성된다."""

    import re
    import zipfile

    import pptx

    markdown = (
        "# Git 기초\n\n"
        "## 2. 학습 목표\n- Git 명령 이해\n\n"
        "## 3. 핵심 개념\n"
        "### 주요 명령과 역할\n"
        "```bash\n"
        "git init\n"
        "```\n\n"
        "| 명령 | 역할 |\n"
        "|---|---|\n"
        "| git config --global user.name | 작성자 이름 등록 |\n"
        "| git config --global user.email | 작성자 이메일 등록 |\n"
        "| git init | Git 저장소 생성 |\n"
        "| git remote add origin URL | 원격 저장소 연결 |\n\n"
        "## 7. 핵심 요약\n- 핵심 정리\n"
    )
    lesson = {
        "title": "Git 기초",
        "markdown": markdown,
        "source_url": "https://youtu.be/example",
        "model": "test-model",
    }
    request = {
        "youtube_url": "https://youtu.be/example",
        "audience": "초급자",
        "duration_minutes": 60,
        "output_language": "ko",
        "lesson_type": "mixed",
        "output_format": "pptx",
    }

    specs = pptx.build_slide_specs(lesson, request)
    table_specs = [spec for spec in specs if spec.get("table")]

    assert len(table_specs) == 1
    assert table_specs[0]["table"][0] == ["명령", "역할"]
    assert table_specs[0]["table"][1][0] == "git config --global user.name"
    assert all("|---|" not in line for spec in specs for line in spec["lines"])

    monkeypatch.setattr(pptx, "GENERATED_DIR", tmp_path)
    _, output_path = pptx.create_lesson_pptx(lesson, request, "table-test")
    with zipfile.ZipFile(output_path) as archive:
        slide_xml = "\n".join(
            archive.read(name).decode("utf-8")
            for name in archive.namelist()
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
        )

    assert "<a:tbl>" in slide_xml
    assert "generated-table" in slide_xml
    assert "|---|---|" not in slide_xml

def test_async_job_keeps_lesson_when_notion_publish_fails(monkeypatch) -> None:
    """Notion 저장 실패가 강의자료 생성 작업 전체를 실패시키지 않는다."""

    from notion import NotionPublishError

    monkeypatch.setattr(
        main_back,
        "get_youtube_text",
        lambda youtube_url: {
            "video_id": "TnQgBKwiKSU",
            "source_url": youtube_url,
            "language": "ko",
            "source_type": "youtube_caption",
            "transcript": "테스트용 YouTube 자막",
        },
    )
    monkeypatch.setattr(
        main_back,
        "search_with_fallback",
        lambda lecture_request, youtube_result: {"query": "", "sources": []},
    )
    monkeypatch.setattr(
        main_back,
        "create_lesson",
        lambda lecture_request, youtube_result, research_result=None: {
            "title": "Notion 실패 테스트",
            "markdown": "# Notion 실패 테스트\n\n화면에 남아야 하는 강의자료",
            "source_url": youtube_result["source_url"],
            "model": "test-model",
        },
    )
    monkeypatch.setattr(
        main_back,
        "review_lesson",
        lambda *args, **kwargs: {
            "status": "pass",
            "score": 95,
            "summary": "발행 가능한 강의자료",
            "issues": [],
        },
    )

    def fail_notion_publish(lesson_result, parent_page_id=None):
        raise NotionPublishError("NOTION_TOKEN 환경변수가 설정되지 않았습니다.")

    monkeypatch.setattr(
        main_back, "publish_lesson_to_notion", fail_notion_publish
    )
    job_id = "notion-fallback-job"
    main_back.lecture_jobs.clear()
    main_back.lecture_jobs[job_id] = {
        "job_id": job_id,
        "status": "queued",
        "step": "queued",
        "progress": 5,
        "message": "접수",
    }
    request = {
        "youtube_url": "https://youtu.be/TnQgBKwiKSU",
        "audience": "초급자",
        "duration_minutes": 60,
        "output_language": "ko",
        "lesson_type": "mixed",
        "output_format": "notion",
    }

    main_back.run_lecture_job(job_id, request)
    job = main_back.get_lecture_job(job_id)
    result = job["result"]

    assert job["status"] == "completed"
    assert job["progress"] == 100
    assert "Notion 저장은 완료하지 못했지만" in job["message"]
    assert "NOTION_TOKEN" in result["notion_warning"]
    assert result["lesson"]["markdown"].startswith("# Notion 실패 테스트")
    assert "notion" not in result


def test_review_result_normalizes_nonstandard_llm_status() -> None:
    """LLM의 비표준 검토 상태를 작업 실패 대신 warning으로 보정한다."""

    from agents.review import normalize_llm_result

    result = normalize_llm_result(
        {
            "status": "needs_improvement",
            "score": 84,
            "summary": "일부 보완이 필요합니다.",
            "issues": [],
        }
    )

    assert result["status"] == "warning"
    assert result["score"] == 84


def test_review_result_uses_warning_for_unknown_status() -> None:
    """알 수 없는 상태도 warning과 확인 항목으로 안전하게 반환한다."""

    from agents.review import normalize_llm_result

    result = normalize_llm_result(
        {
            "status": "확인 필요",
            "score": "점수 없음",
            "summary": "직접 확인이 필요합니다.",
            "issues": [],
        }
    )

    assert result["status"] == "warning"
    assert result["score"] == 0
    assert result["issues"]
