"""강의 내용의 양에 따라 슬라이드 수를 늘려 PPTX를 생성한다."""

from __future__ import annotations

import html
import re
import uuid
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, NotRequired, TypedDict
from xml.etree import ElementTree

from agents.lesson import LessonResult

if TYPE_CHECKING:
    from main_back import LectureRequest


PROJECT_ROOT = Path(__file__).resolve().parent
TEMPLATE_PATH = PROJECT_ROOT / "templates" / "lecture_template.pptx"
GENERATED_DIR = PROJECT_ROOT / "generated"

PRESENTATION_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
DOCUMENT_REL_NS = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
)
PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPE_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
SLIDE_REL_TYPE = f"{DOCUMENT_REL_NS}/slide"
NOTES_REL_TYPE = f"{DOCUMENT_REL_NS}/notesSlide"
SLIDE_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.presentationml.slide+xml"
)


class PptxResult(TypedDict):
    """생성된 PPTX 파일의 다운로드 정보."""

    filename: str
    download_url: str


class SlideSpec(TypedDict):
    """템플릿에서 복제할 슬라이드와 표시할 내용."""

    source_slide: int
    section: str
    title: str
    prefix: str
    lines: list[str]
    table: NotRequired[list[list[str]]]


class PptxGenerationError(RuntimeError):
    """PPTX 강의자료를 만들지 못했을 때 발생하는 오류."""


def clean_markdown_line(line: str) -> str:
    """슬라이드에 넣기 좋게 Markdown 표시를 제거한다."""

    cleaned = re.sub(r"^\s*(?:[-*+] |\d+[.)]\s*)", "", line.strip())
    cleaned = re.sub(r"^#{1,6}\s*", "", cleaned)
    cleaned = re.sub(r"[*_`]", "", cleaned)
    cleaned = re.sub(r"\[([^]]+)]\([^)]+\)", r"\1", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def split_long_text(text: str, max_length: int = 95) -> list[str]:
    """긴 설명을 의미 단위로 나눠 다음 슬라이드로 넘길 수 있게 한다."""

    if len(text) <= max_length:
        return [text]
    sentences = [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?。다요])\s+", text)
        if sentence.strip()
    ]
    if len(sentences) == 1:
        # 문장을 축약하거나 말줄임표를 붙이지 않는다. 공백이 있는 문장은
        # 단어 경계에서 나누고, 공백이 전혀 없는 긴 문자열만 글자 단위로 나눈다.
        words = text.split()
        if len(words) == 1:
            return [
                text[index : index + max_length]
                for index in range(0, len(text), max_length)
            ]

        parts: list[str] = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if current and len(candidate) > max_length:
                parts.append(current)
                current = word
            else:
                current = candidate
        if current:
            parts.append(current)
        return parts

    parts: list[str] = []
    current = ""
    for sentence in sentences:
        candidate = f"{current} {sentence}".strip()
        if current and len(candidate) > max_length:
            parts.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        parts.append(current)
    return parts


def extract_section_lines(markdown: str, keywords: tuple[str, ...]) -> list[str]:
    """특정 Markdown 구역의 제목과 설명을 빠뜨리지 않고 가져온다."""

    collected: list[str] = []
    is_collecting = False
    section_level = 0
    for line in markdown.splitlines():
        heading = re.match(r"^(#{1,6})\s+(.+)$", line.strip())
        if heading:
            level = len(heading.group(1))
            heading_text = clean_markdown_line(heading.group(2))
            if any(keyword.lower() in heading_text.lower() for keyword in keywords):
                is_collecting = True
                section_level = level
                continue
            if is_collecting and level <= section_level:
                break
            if is_collecting:
                collected.append(heading_text)
                continue
        if is_collecting:
            if is_markdown_table_line(line):
                continue
            cleaned = clean_markdown_line(line)
            if cleaned:
                collected.extend(split_long_text(cleaned))
    return remove_duplicates(collected)


def remove_duplicates(lines: list[str]) -> list[str]:
    """순서를 유지하면서 빈 문장과 중복 문장을 제거한다."""

    unique: list[str] = []
    for line in lines:
        if line and line not in unique:
            unique.append(line)
    return unique


def is_markdown_table_line(line: str) -> bool:
    """Markdown 표의 행인지 확인한다."""

    stripped = line.strip()
    return stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 3


def parse_table_cells(line: str) -> list[str]:
    """Markdown 표 한 행을 셀 목록으로 변환한다."""

    return [clean_markdown_line(cell) for cell in line.strip().strip("|").split("|")]


def is_table_separator(cells: list[str]) -> bool:
    """Markdown 표의 헤더 구분선인지 확인한다."""

    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells)


def extract_markdown_tables(markdown: str) -> list[tuple[str, list[list[str]]]]:
    """Markdown 표를 제목과 셀 데이터로 추출한다."""

    lines = markdown.splitlines()
    tables: list[tuple[str, list[list[str]]]] = []
    latest_heading = "비교 표"
    index = 0
    while index < len(lines):
        heading = re.match(r"^#{2,6}\s+(.+)$", lines[index].strip())
        if heading:
            latest_heading = clean_markdown_line(heading.group(1))

        if (
            is_markdown_table_line(lines[index])
            and index + 1 < len(lines)
            and is_markdown_table_line(lines[index + 1])
        ):
            header = parse_table_cells(lines[index])
            separator = parse_table_cells(lines[index + 1])
            if is_table_separator(separator):
                rows: list[list[str]] = []
                index += 2
                while index < len(lines) and is_markdown_table_line(lines[index]):
                    row = parse_table_cells(lines[index])
                    if len(row) == len(header):
                        rows.append(row)
                    index += 1
                if rows:
                    tables.append((latest_heading, [header, *rows]))
                continue
        index += 1
    return tables


def add_table_specs(specs: list[SlideSpec], markdown: str, is_korean: bool) -> None:
    """표를 다른 본문과 섞지 않고 독립 슬라이드로 추가한다."""

    for title, table in extract_markdown_tables(markdown):
        header, data_rows = table[0], table[1:]
        chunks = [data_rows[index : index + 4] for index in range(0, len(data_rows), 4)]
        for chunk_index, chunk in enumerate(chunks, start=1):
            specs.append(
                {
                    "source_slide": 4,
                    "section": "TABLE",
                    "title": numbered_title(title, chunk_index, len(chunks)),
                    "prefix": "",
                    "lines": [],
                    "table": [header, *chunk],
                }
            )

def extract_agenda(markdown: str) -> list[str]:
    """강의자료의 주요 2단계 제목을 목차 항목으로 변환한다."""

    agenda: list[str] = []
    for heading in re.findall(r"^##\s+(.+)$", markdown, flags=re.MULTILINE):
        cleaned = re.sub(r"^\d+[.)]?\s*", "", clean_markdown_line(heading))
        if cleaned and "출처" not in cleaned and "source" not in cleaned.lower():
            agenda.append(cleaned)
    return remove_duplicates(agenda)


def extract_section_items(markdown: str, keywords: tuple[str, ...]) -> list[str]:
    """문장 분할 없이 특정 Markdown 구역의 항목을 순서대로 가져온다."""

    collected: list[str] = []
    is_collecting = False
    section_level = 0
    for line in markdown.splitlines():
        heading = re.match(r"^(#{1,6})\s+(.+)$", line.strip())
        if heading:
            level = len(heading.group(1))
            heading_text = clean_markdown_line(heading.group(2))
            if any(keyword.lower() in heading_text.lower() for keyword in keywords):
                is_collecting = True
                section_level = level
                continue
            if is_collecting and level <= section_level:
                break
            if is_collecting:
                collected.append(heading_text)
                continue
        if is_collecting:
            if is_markdown_table_line(line):
                continue
            cleaned = clean_markdown_line(line)
            if cleaned:
                collected.append(cleaned)
    return collected


def add_quiz_specs(specs: list[SlideSpec], markdown: str, is_korean: bool) -> None:
    """질문과 보기 네 개를 한 장에, 정답과 해설을 다음 장에 배치한다."""

    items = extract_section_items(markdown, ("확인 퀴즈", "quiz"))
    blocks: list[list[str]] = []
    current: list[str] = []
    for item in items:
        if re.match(r"^(?:문제|question)\s*\d+", item, flags=re.IGNORECASE):
            if current:
                blocks.append(current)
            current = [item]
        elif current:
            current.append(item)
    if current:
        blocks.append(current)

    if not blocks:
        add_chunked_specs(
            specs,
            6,
            "CHECK",
            "이해도를 확인하는 질문" if is_korean else "Check understanding",
            "QUIZ",
            items,
            5,
            "퀴즈가 없습니다." if is_korean else "No quiz is available.",
        )
        return

    for quiz_index, block in enumerate(blocks, start=1):
        heading = block[0]
        body = block[1:]
        answer_index = next(
            (
                index
                for index, line in enumerate(body)
                if re.match(r"^(?:정답|answer)\s*:", line, flags=re.IGNORECASE)
            ),
            len(body),
        )
        question_items = body[:answer_index]
        answer_items = body[answer_index:]

        if question_items:
            question = question_items[0]
            choices = question_items[1:5]
        else:
            question = "질문이 없습니다." if is_korean else "Question unavailable."
            choices = []

        normalized_choices: list[str] = []
        for choice_index, choice in enumerate(choices, start=1):
            choice_text = re.sub(r"^\d+[.)]\s*", "", choice).strip()
            normalized_choices.append(f"{choice_index}) {choice_text}")

        specs.append(
            {
                "source_slide": 6,
                "section": "CHECK",
                "title": heading or f"문제 {quiz_index}",
                "prefix": "QUIZ",
                "lines": [question, *normalized_choices],
            }
        )
        if answer_items:
            specs.append(
                {
                    "source_slide": 6,
                    "section": "ANSWER",
                    "title": (
                        f"{heading} 정답과 해설"
                        if is_korean
                        else f"{heading} answer and explanation"
                    ),
                    "prefix": "QUIZ",
                    "lines": answer_items[:5],
                }
            )

def chunk_lines(lines: list[str], size: int, fallback: str) -> list[list[str]]:
    """슬라이드 한 장에 들어갈 문장 수에 맞춰 내용을 나눈다."""

    prepared = lines or [fallback]
    return [prepared[index : index + size] for index in range(0, len(prepared), size)]


def numbered_title(title: str, index: int, total: int) -> str:
    """같은 주제의 슬라이드가 여러 장이면 순번을 제목에 표시한다."""

    return title if total == 1 else f"{title} ({index}/{total})"


def add_chunked_specs(
    specs: list[SlideSpec],
    source_slide: int,
    section: str,
    title: str,
    prefix: str,
    lines: list[str],
    size: int,
    fallback: str,
) -> None:
    """한 구역의 내용을 필요한 수만큼 슬라이드 명세로 추가한다."""

    chunks = chunk_lines(lines, size, fallback)
    for index, chunk in enumerate(chunks, start=1):
        specs.append(
            {
                "source_slide": source_slide,
                "section": section,
                "title": numbered_title(title, index, len(chunks)),
                "prefix": prefix,
                "lines": chunk,
            }
        )


def build_slide_specs(
    lesson_result: LessonResult,
    lecture_request: LectureRequest,
) -> list[SlideSpec]:
    """강의 내용의 양에 따라 동적인 슬라이드 구성을 만든다."""

    markdown = lesson_result["markdown"]
    is_korean = lecture_request["output_language"] == "ko"
    fallback = (
        "강의자료 본문에서 세부 내용을 확인합니다."
        if is_korean
        else "Review the lesson material for details."
    )
    specs: list[SlideSpec] = [
        {"source_slide": 1, "section": "", "title": "", "prefix": "", "lines": []}
    ]

    add_chunked_specs(
        specs,
        2,
        "LEARNING GOALS",
        "이 강의에서 도달할 목표" if is_korean else "Learning objectives",
        "OBJECTIVE",
        extract_section_lines(markdown, ("학습 목표", "learning objective")),
        3,
        fallback,
    )
    add_chunked_specs(
        specs,
        3,
        "ROADMAP",
        "학습 흐름을 한눈에 보기" if is_korean else "Learning roadmap",
        "AGENDA",
        extract_agenda(markdown),
        5,
        fallback,
    )
    add_chunked_specs(
        specs,
        4,
        "CORE CONCEPTS",
        "반드시 이해해야 할 핵심" if is_korean else "Core concepts",
        "CONCEPT",
        extract_section_lines(markdown, ("핵심 개념", "core concept", "key concept")),
        5,
        fallback,
    )
    add_chunked_specs(
        specs,
        4,
        "LESSON FLOW",
        "설명과 활동의 흐름" if is_korean else "Lesson flow",
        "CONCEPT",
        extract_section_lines(markdown, ("강의 진행안", "lesson plan")),
        5,
        fallback,
    )
    add_chunked_specs(
        specs,
        5,
        "PRACTICE",
        "개념을 적용해 보는 활동" if is_korean else "Apply the concepts",
        "PRACTICE",
        extract_section_lines(
            markdown, ("실습 과제", "예제 또는 실습", "practice assignment")
        ),
        5,
        fallback,
    )
    add_table_specs(specs, markdown, is_korean)
    add_quiz_specs(specs, markdown, is_korean)

    add_chunked_specs(
        specs,
        7,
        "TAKEAWAYS",
        "오늘의 핵심을 정리합니다" if is_korean else "Key takeaways",
        "SUMMARY",
        extract_section_lines(markdown, ("핵심 요약", "summary", "takeaway")),
        3,
        fallback,
    )
    specs.append(
        {"source_slide": 8, "section": "SOURCE", "title": "", "prefix": "", "lines": []}
    )
    return specs


def common_replacements(
    lesson_result: LessonResult,
    lecture_request: LectureRequest,
) -> dict[str, str]:
    """표지와 출처 슬라이드에서 공통으로 사용할 값을 만든다."""

    language = lecture_request["output_language"]
    lesson_type = lecture_request["lesson_type"]
    type_labels = {
        "ko": {"theory": "이론", "practice": "실습", "mixed": "이론+실습"},
        "en": {"theory": "Theory", "practice": "Practice", "mixed": "Mixed"},
    }
    return {
        "TITLE": lesson_result["title"],
        "SUBTITLE": (
            f"{lecture_request['audience']}를 위한 강의자료"
            if language == "ko"
            else f"Lecture material for {lecture_request['audience']}"
        ),
        "META": (
            f"{lecture_request['duration_minutes']}분 · "
            f"{type_labels[language][lesson_type]}"
        ),
        "SOURCE_URL": lesson_result["source_url"],
        "CLOSING": (
            "핵심 내용을 자신의 말로 설명해 보세요."
            if language == "ko"
            else "Explain the key ideas in your own words."
        ),
    }


def replace_shape_text(xml: str, shape_name: str, value: str) -> str:
    """이름으로 찾은 기존 텍스트 상자의 문구만 교체한다."""

    pattern = (
        rf'(<p:sp><p:nvSpPr><p:cNvPr[^>]*name="{re.escape(shape_name)}"'
        rf'.*?<a:t>)(.*?)(</a:t>.*?</p:sp>)'
    )
    return re.sub(
        pattern,
        lambda match: f"{match.group(1)}{html.escape(value, quote=False)}{match.group(3)}",
        xml,
        count=1,
        flags=re.DOTALL,
    )


def remove_marker(xml: str, marker_name: str) -> str:
    """내용이 없는 행의 표시 사각형을 제거한다."""

    return re.sub(
        rf'<p:sp><p:nvSpPr><p:cNvPr[^>]*name="{re.escape(marker_name)}".*?</p:sp>',
        "",
        xml,
        count=1,
        flags=re.DOTALL,
    )


def remove_shape(xml: str, shape_name: str) -> str:
    """이름으로 지정한 텍스트 상자나 도형을 제거한다."""

    return re.sub(
        rf'<p:sp><p:nvSpPr><p:cNvPr[^>]*name="{re.escape(shape_name)}".*?</p:sp>',
        "",
        xml,
        count=1,
        flags=re.DOTALL,
    )


def build_table_xml(rows: list[list[str]]) -> str:
    """슬라이드에 삽입할 PowerPoint 네이티브 표 XML을 만든다."""

    column_count = max(len(row) for row in rows)
    total_width = 10_820_400
    base_width = total_width // column_count
    widths = [base_width] * column_count
    widths[-1] += total_width - sum(widths)
    grid = "".join(f'<a:gridCol w="{width}"/>' for width in widths)
    table_rows: list[str] = []
    for row_index, row in enumerate(rows):
        cells: list[str] = []
        for column_index in range(column_count):
            value = row[column_index] if column_index < len(row) else ""
            escaped = html.escape(value, quote=False)
            is_header = row_index == 0
            fill = "EAF3FF" if is_header else ("F7F9FC" if row_index % 2 == 0 else "FFFFFF")
            font_color = "1E3A5F" if is_header else "20242A"
            bold = ' b="1"' if is_header else ""
            cells.append(
                '<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p>'
                '<a:pPr algn="l"/>'
                f'<a:r><a:rPr lang="ko-KR" sz="1650"{bold}>'
                f'<a:solidFill><a:srgbClr val="{font_color}"/></a:solidFill>'
                f'</a:rPr><a:t>{escaped}</a:t></a:r>'
                '<a:endParaRPr lang="ko-KR" sz="1650"/>'
                '</a:p></a:txBody>'
                '<a:tcPr marL="114300" marR="114300" marT="76200" marB="76200" anchor="ctr">'
                f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>'
                '<a:lnL w="12700"><a:solidFill><a:srgbClr val="C9D2DE"/></a:solidFill></a:lnL>'
                '<a:lnR w="12700"><a:solidFill><a:srgbClr val="C9D2DE"/></a:solidFill></a:lnR>'
                '<a:lnT w="12700"><a:solidFill><a:srgbClr val="C9D2DE"/></a:solidFill></a:lnT>'
                '<a:lnB w="12700"><a:solidFill><a:srgbClr val="C9D2DE"/></a:solidFill></a:lnB>'
                '</a:tcPr></a:tc>'
            )
        table_rows.append(f'<a:tr h="700000">{"".join(cells)}</a:tr>')
    return (
        '<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="900" name="generated-table"/>'
        '<p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr>'
        '<p:xfrm><a:off xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" x="685800" y="1905000"/>'
        '<a:ext xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" cx="10820400" cy="3500000"/></p:xfrm>'
        '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
        '<a:tbl><a:tblPr firstRow="1" bandRow="1"/><a:tblGrid>'
        f'{grid}</a:tblGrid>{"".join(table_rows)}</a:tbl>'
        '</a:graphicData></a:graphic></p:graphicFrame>'
    )

def render_slide_xml(
    source_xml: str,
    spec: SlideSpec,
    common: dict[str, str],
    page_number: int,
) -> bytes:
    """슬라이드 명세를 원본 레이아웃의 자리표시자에 채운다."""

    xml = source_xml
    source_slide = spec["source_slide"]
    table = spec.get("table")
    if table:
        for index in range(1, 6):
            xml = remove_shape(xml, f"CONCEPT-marker-{index}")
            xml = remove_shape(xml, f"CONCEPT-{index}")
        xml = xml.replace("</p:spTree>", f"{build_table_xml(table)}</p:spTree>", 1)
    replacements = dict(common)
    if spec["prefix"]:
        slot_count = 3 if spec["prefix"] in {"OBJECTIVE", "SUMMARY"} else 5
        for index in range(1, slot_count + 1):
            value = spec["lines"][index - 1] if index <= len(spec["lines"]) else ""
            replacements[f"{spec['prefix']}_{index}"] = value

    for key, value in replacements.items():
        if not value and "_" in key:
            prefix, index = key.rsplit("_", 1)
            xml = remove_marker(xml, f"{prefix}-marker-{index}")
        xml = xml.replace(f"{{{{{key}}}}}", html.escape(value, quote=False))

    if spec["section"]:
        xml = replace_shape_text(xml, f"section-{source_slide}", spec["section"])
    if spec["title"]:
        xml = replace_shape_text(xml, f"title-{source_slide}", spec["title"])
    if source_slide != 1:
        xml = replace_shape_text(
            xml, f"page-{source_slide}", str(page_number).zfill(2)
        )

    xml = re.sub(r"{{[A-Z0-9_]+}}", "", xml)
    xml = re.sub(
        r'(<a16:creationId id=")[^"]+("[^>]*/>)',
        lambda match: f'{match.group(1)}{{{str(uuid.uuid4()).upper()}}}{match.group(2)}',
        xml,
    )
    return xml.encode("utf-8")


def build_presentation_xml(data: bytes, slide_count: int) -> bytes:
    """프레젠테이션의 슬라이드 목록을 새 구성으로 교체한다."""

    ElementTree.register_namespace("p", PRESENTATION_NS)
    ElementTree.register_namespace("r", DOCUMENT_REL_NS)
    root = ElementTree.fromstring(data)
    slide_list = root.find(f"{{{PRESENTATION_NS}}}sldIdLst")
    if slide_list is None:
        raise PptxGenerationError("PPTX 슬라이드 목록을 찾지 못했습니다.")
    slide_list.clear()
    for index in range(1, slide_count + 1):
        slide = ElementTree.SubElement(
            slide_list,
            f"{{{PRESENTATION_NS}}}sldId",
            {"id": str(255 + index)},
        )
        slide.set(f"{{{DOCUMENT_REL_NS}}}id", f"Rdynamic{index}")
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def build_presentation_relationships(data: bytes, slide_count: int) -> bytes:
    """새 슬라이드 파일을 프레젠테이션 관계에 등록한다."""

    ElementTree.register_namespace("", PACKAGE_REL_NS)
    root = ElementTree.fromstring(data)
    for relation in list(root):
        if relation.get("Type") == SLIDE_REL_TYPE:
            root.remove(relation)
    for index in range(1, slide_count + 1):
        ElementTree.SubElement(
            root,
            f"{{{PACKAGE_REL_NS}}}Relationship",
            {
                "Type": SLIDE_REL_TYPE,
                "Target": f"/ppt/slides/slide{index}.xml",
                "Id": f"Rdynamic{index}",
            },
        )
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def build_content_types(data: bytes, slide_count: int) -> bytes:
    """동적으로 생성된 모든 슬라이드를 PPTX 콘텐츠 목록에 등록한다."""

    ElementTree.register_namespace("", CONTENT_TYPE_NS)
    root = ElementTree.fromstring(data)
    for override in list(root):
        if str(override.get("PartName", "")).startswith("/ppt/slides/slide"):
            root.remove(override)
    for index in range(1, slide_count + 1):
        ElementTree.SubElement(
            root,
            f"{{{CONTENT_TYPE_NS}}}Override",
            {
                "PartName": f"/ppt/slides/slide{index}.xml",
                "ContentType": SLIDE_CONTENT_TYPE,
            },
        )
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def build_slide_relationships(data: bytes) -> bytes:
    """복제된 슬라이드에서 원본 노트 연결만 제거한다."""

    ElementTree.register_namespace("", PACKAGE_REL_NS)
    root = ElementTree.fromstring(data)
    for relation in list(root):
        if relation.get("Type") == NOTES_REL_TYPE:
            root.remove(relation)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def create_lesson_pptx(
    lesson_result: LessonResult,
    lecture_request: LectureRequest,
    file_id: str,
) -> tuple[PptxResult, Path]:
    """템플릿 레이아웃을 복제해 내용에 맞는 분량의 PPTX를 생성한다."""

    if not TEMPLATE_PATH.is_file():
        raise PptxGenerationError("PPTX 템플릿 파일을 찾을 수 없습니다.")
    safe_file_id = re.sub(r"[^a-zA-Z0-9_-]", "", file_id)
    if not safe_file_id:
        raise PptxGenerationError("올바른 PPTX 파일 식별자가 아닙니다.")

    GENERATED_DIR.mkdir(exist_ok=True)
    output_path = GENERATED_DIR / f"lecture-{safe_file_id}.pptx"
    specs = build_slide_specs(lesson_result, lecture_request)
    common = common_replacements(lesson_result, lecture_request)

    try:
        with zipfile.ZipFile(TEMPLATE_PATH, "r") as source_zip:
            source_slides = {
                index: source_zip.read(f"ppt/slides/slide{index}.xml").decode("utf-8")
                for index in range(1, 9)
            }
            source_rels = {
                index: source_zip.read(
                    f"ppt/slides/_rels/slide{index}.xml.rels"
                )
                for index in range(1, 9)
            }
            with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as output_zip:
                for item in source_zip.infolist():
                    if re.fullmatch(r"ppt/slides/slide\d+\.xml", item.filename):
                        continue
                    if re.fullmatch(
                        r"ppt/slides/_rels/slide\d+\.xml\.rels", item.filename
                    ):
                        continue
                    data = source_zip.read(item.filename)
                    if item.filename == "ppt/presentation.xml":
                        data = build_presentation_xml(data, len(specs))
                    elif item.filename == "ppt/_rels/presentation.xml.rels":
                        data = build_presentation_relationships(data, len(specs))
                    elif item.filename == "[Content_Types].xml":
                        data = build_content_types(data, len(specs))
                    elif item.filename == "docProps/app.xml":
                        data = re.sub(
                            rb"<Slides>\d+</Slides>",
                            f"<Slides>{len(specs)}</Slides>".encode(),
                            data,
                        )
                    output_zip.writestr(item, data)

                for page_number, spec in enumerate(specs, start=1):
                    source_slide = spec["source_slide"]
                    output_zip.writestr(
                        f"ppt/slides/slide{page_number}.xml",
                        render_slide_xml(
                            source_slides[source_slide], spec, common, page_number
                        ),
                    )
                    output_zip.writestr(
                        f"ppt/slides/_rels/slide{page_number}.xml.rels",
                        build_slide_relationships(source_rels[source_slide]),
                    )
    except (OSError, KeyError, zipfile.BadZipFile, ElementTree.ParseError) as error:
        raise PptxGenerationError("PPTX 강의자료 생성에 실패했습니다.") from error

    return (
        {
            "filename": output_path.name,
            "download_url": f"/pptx/{output_path.name}",
        },
        output_path,
    )
