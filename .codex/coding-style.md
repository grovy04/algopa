# Coding Style Guide

## 목적

이 문서는 MVP Python 코드를 일관되고 쉽게 읽을 수 있게 만드는 최소 규칙을 정의한다.

## 기본 규칙

- Python 3.12 문법을 사용한다.
- 패키지 설치와 실행은 `uv`를 사용한다.
- 복잡한 설계보다 읽기 쉬운 코드를 우선한다.
- 함수와 변수 이름은 영문 `snake_case`를 사용한다.
- 클래스와 `TypedDict` 이름은 `PascalCase`를 사용한다.
- 함수 하나는 가능하면 한 가지 역할만 담당한다.
- 사용하지 않는 코드와 주석 처리된 코드를 남기지 않는다.
- API 키와 토큰을 코드에 직접 작성하지 않는다.

## 주석과 문서화

- 모든 함수에는 역할을 설명하는 짧은 한국어 docstring을 작성한다.
- 주요 `TypedDict`와 클래스에도 한국어 docstring을 작성한다.
- 코드만 보아도 분명한 내용을 반복해서 주석으로 쓰지 않는다.
- 외부 API의 제한이나 특이한 판단처럼 이유가 필요한 부분에 주석을 작성한다.

예시:

```python
def extract_video_id(youtube_url: str) -> str:
    """YouTube URL에서 영상 ID를 추출한다."""
    ...
```

## 타입

- 함수의 매개변수와 반환값에 타입 힌트를 작성한다.
- 화면 입력처럼 정해진 딕셔너리 구조에는 `TypedDict`를 사용한다.
- 선택 필드는 `NotRequired`로 표시한다.
- 선택 가능한 문자열이 제한되면 `Literal`을 사용한다.

예시:

```python
from typing import Literal, NotRequired, TypedDict


class LectureRequest(TypedDict):
    """강의자료 생성에 필요한 사용자 입력값."""

    youtube_url: str
    audience: str
    duration_minutes: int
    output_language: Literal["ko", "en"]
    title: NotRequired[str]
```

`TypedDict`는 실행 중 값을 검증하지 않는다. URL 형식과 숫자 범위는 별도 함수에서 검사한다.

## 함수 작성

- 가능한 경우 50줄 이하의 작은 함수를 작성한다.
- Boolean 변수는 `is_`, `has_`, `include_`처럼 의미가 드러나게 작성한다.
- 오류를 무시하지 말고 사용자가 이해할 수 있는 메시지로 변환한다.
- 모든 예외를 무조건 `except Exception`으로 숨기지 않는다.
- 자동 재시도는 최대 1회로 제한한다.

## Agent 반환값

각 Agent는 성공 결과를 반환하고, 화면 출력은 `main_front.py`에서 담당한다. Agent 파일에서 Streamlit UI를 직접 만들지 않는다.

```python
def create_lesson(request: LectureRequest, transcript: str) -> str:
    """자막과 사용자 입력으로 Markdown 강의자료를 생성한다."""
    ...
```

## 환경변수

환경변수는 `.env`에서 불러온다.

```python
import os

from dotenv import load_dotenv


load_dotenv()

notion_token = os.getenv("NOTION_TOKEN")
```

- `.env`의 실제 값은 문서, 로그, 테스트 코드에 복사하지 않는다.
- 필요한 환경변수 이름은 `.env.example`에 빈 값으로 기록한다.

## 프롬프트와 템플릿

- LLM 프롬프트를 Python 문자열로 길게 작성하지 않는다.
- 생성 규칙은 `prompts/lesson.md`에 둔다.
- 검증 규칙은 `prompts/review.md`에 둔다.
- 최종 강의자료 구조는 `templates/lesson.md`에 둔다.

## MVP에서 피할 것

- 필요하지 않은 클래스 상속
- Repository, Factory, Adapter 같은 패턴의 선제 도입
- 하나의 함수만 들어 있는 불필요한 계층
- 사용하지 않는 설정 옵션
- 기능 구현과 관계없는 대규모 리팩터링
