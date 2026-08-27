# Testing Guide

## 목적

이 문서는 MVP Python 코드의 핵심 기능을 검증하고 회귀를 줄이기 위한 최소 테스트 원칙을 정의한다.

## 기본 원칙

- 테스트는 기능이 실제로 동작하는지 확인하는 최소 명세로 작성한다.
- 단위 테스트와 통합 테스트를 모두 가능한 범위에서 최소로 준비한다.
- 테스트는 실패 원인이 빠르게 드러나도록 간단하고 읽기 쉽게 작성한다.
- 외부 API 호출, 네트워크, 파일 쓰기, 사용자 입력은 테스트에서 실제로 실행하지 않고 가볍게 분리한다.
- 테스트 데이터는 문서나 코드에 하드코딩하지 않고, 필요하면 임시 파일이나 간단한 fixture를 사용한다.

## 테스트 구조

```text
tests/
├── test_workflow.py       # 전체 흐름을 사용한 최소 회귀 테스트
└── test_agents.py         # Agent 입력/출력 형식 검증
```

## 작성 기준

- `pytest`를 사용해 테스트를 실행한다.
- 테스트 함수 이름은 `test_`로 시작한다.
- 상태 검증은 `assert`로 명확하게 표현한다.
- 같은 입력에 대해 같은 결과가 나오는지 확인한다.
- 오류 메시지는 사용자가 이해할 수 있는 한국어 또는 영어 문장으로 작성한다.

## Agent 테스트

- 각 Agent는 입력 `dict` 또는 `TypedDict`와 출력 문자열/`dict`의 최소 형태를 검증한다.
- `youtube.py`는 URL 형식과 영상 ID 추출 결과를 검증한다.
- `lesson.py`는 프롬프트와 템플릿을 사용해 Markdown 문자열을 생성하는지 검증한다.
- `review.py`는 검증 항목이 누락되거나 불일치하면 실패로 판단한다.
- `notion.py`는 승인된 결과만 발행 함수로 전달되는지 검증한다.

## 워크플로 테스트

```python
from workflow import run_workflow


def test_run_workflow_returns_final_markdown():
    """워크플로가 최종 문서를 반환하는지 확인한다."""
    result = run_workflow({"youtube_url": "https://youtu.be/dQw4w9WgXcQ"})
    assert isinstance(result, str)
    assert "#" in result
```

## 예외 처리

- 테스트는 예외를 숨기지 않고 실제 메시지를 확인한다.
- `ValueError`, `TypeError`, `FileNotFoundError` 같은 명확한 예외를 기대한다.
- 외부 API가 실패할 때는 사용자 오류 메시지로 변환해 테스트한다.

## MVP에서 피할 것

- 실제 API를 호출하는 느린 테스트
- 주석만 있는 테스트
- mock 객체를 지나치게 많이 사용하는 테스트
- 안전하지 않은 파일 삭제 또는 외부 서비스 상태 변경
- 대규모 테스트 프레임워크 도입
