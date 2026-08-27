from agents.notion import publish_markdown_page
from main_back import LectureRequest, create_lecture


class FakeNotionResponse:
    """Notion 페이지 생성 성공 응답을 대신하는 테스트 객체."""

    def raise_for_status(self) -> None:
        """성공 응답이므로 HTTP 오류를 발생시키지 않는다."""

    def json(self) -> dict[str, str]:
        """생성된 Notion 페이지 정보를 반환한다."""

        return {
            "id": "created-page-id",
            "url": "https://www.notion.so/created-page-id",
        }


def test_publish_markdown_page_sends_markdown(monkeypatch):
    """Markdown과 상위 페이지 ID를 Notion API에 전달하는지 검증한다."""

    markdown = "# GitHub 강의\n\n강의 본문"
    captured = {}

    def fake_post(url, *, headers, json, timeout):
        """실제 네트워크 호출 없이 Notion 요청 정보를 기록한다."""

        captured.update(
            {
                "url": url,
                "headers": headers,
                "json": json,
                "timeout": timeout,
            }
        )
        return FakeNotionResponse()

    monkeypatch.setenv("NOTION_TOKEN", "test-notion-token")
    monkeypatch.setattr("agents.notion.requests.post", fake_post)

    result = publish_markdown_page(
        markdown,
        "parent-page-id",
        "GitHub 강의",
    )

    assert captured["json"]["parent"]["page_id"] == "parent-page-id"
    assert captured["json"]["markdown"] == "# GitHub 강의\n\n강의 본문"
    assert captured["headers"]["Authorization"] == "Bearer test-notion-token"
    assert result["page_id"] == "created-page-id"
    assert result["parent_page_id"] == "parent-page-id"


def test_create_lecture_publishes_generated_markdown(monkeypatch):
    """백엔드가 생성된 Markdown을 입력된 상위 페이지 아래에 발행하는지 검증한다."""

    lecture_material = {
        "title": "GitHub 강의",
        "markdown": "# GitHub 강의",
    }
    captured = {}

    def fake_publish(markdown, parent_page_id, title):
        """백엔드가 Notion Agent에 전달한 값을 기록한다."""

        captured["markdown"] = markdown
        captured["parent_page_id"] = parent_page_id
        captured["title"] = title
        return {
            "page_id": "created-page-id",
            "page_url": "https://www.notion.so/created-page-id",
            "parent_page_id": parent_page_id,
        }

    monkeypatch.setattr("main_back.generate_lecture_material", lambda request: lecture_material)
    monkeypatch.setattr("main_back.publish_markdown_page", fake_publish)

    request = LectureRequest(
        youtube_url="https://youtu.be/example",
        audience="초급 개발자",
        duration_minutes=60,
        output_language="ko",
        lesson_type="theory",
        notion_parent_page_id="parent-page-id",
    )
    result = create_lecture(request)

    assert captured["markdown"] == "# GitHub 강의"
    assert captured["parent_page_id"] == "parent-page-id"
    assert result.lecture_material["notion"]["page_id"] == "created-page-id"
    assert "markdown" not in result.lecture_material
    assert "Notion 발행" in result.message


def test_create_lecture_excludes_markdown_without_notion(monkeypatch):
    """Notion 발행이 없어도 응답에서 Markdown 본문을 제외하는지 검증한다."""

    monkeypatch.setattr(
        "main_back.generate_lecture_material",
        lambda request: {
            "title": "GitHub 강의",
            "markdown": "# GitHub 강의",
        },
    )
    request = LectureRequest(
        youtube_url="https://youtu.be/example",
        audience="초급 개발자",
        duration_minutes=60,
        output_language="ko",
        lesson_type="theory",
    )

    result = create_lecture(request)

    assert "markdown" not in result.lecture_material
    assert result.lecture_material["title"] == "GitHub 강의"
