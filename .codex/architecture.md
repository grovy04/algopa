# Architecture Guide

## 목적

이 문서는 강의자료 생성 Agent MVP의 구조와 파일별 책임을 설명한다. 기능을 추가하거나 파일 위치를 변경할 때 확인한다.

## MVP 원칙

- 가장 단순하게 동작하는 구조를 우선한다.
- 현재 필요한 기능만 구현한다.
- 사용되지 않는 폴더와 추상화 계층을 미리 만들지 않는다.
- 각 Agent는 별도 서버가 아니라 하나의 Python 프로젝트 안에서 실행한다.
- LangGraph는 Lesson Agent 내부에서 사용한다.
- SQLite는 반복 생성 비용을 줄이는 로컬 캐시로 사용하며, 오류 발생 시 기존 흐름을 유지한다.
- ChromaDB와 별도 작업 큐는 사용하지 않는다.
- 기존 파일을 사용자 요청 없이 이동하거나 삭제하지 않는다.

## 프로젝트 구조

```text
C:\myJob_algopa\
├── main_front.py             # Streamlit 화면
├── main_back.py              # 백엔드 실행 진입점
├── cache.py                  # 로컬 SQLite 캐시
├── workflow.py               # Agent 실행 순서
├── agents\
│   ├── __init__.py
│   ├── youtube.py            # YouTube 영상과 자막 수집
│   ├── lesson.py             # 강의자료 생성
│   ├── review.py             # 강의자료 검증
│   └── notion.py             # Notion 페이지 발행
├── prompts\
│   ├── lesson.md             # 생성 프롬프트
│   └── review.md             # 검증 프롬프트
├── templates\
│   └── lesson.md             # 강의자료 출력 양식
├── tests\
│   └── test_workflow.py      # 전체 처리 흐름 테스트
├── document\                 # 기획서와 설명 문서
├── .codex\                   # Codex용 상세 프로젝트 지침
├── AGENTS.md                 # Codex가 자동으로 읽는 기본 규칙
├── .env                      # 비밀 환경변수, Git 제외
├── pyproject.toml
└── README.md
```

## 처리 흐름

```text
main_front.py
  → main_back.py
  → workflow.py
  → agents/youtube.py
  → agents/lesson.py
  → agents/review.py
  → 사용자 승인
  → agents/notion.py
```

## 파일별 책임

### `main_front.py`

- Streamlit 입력 화면을 표시한다.
- 강의자료 생성 진행 상태와 결과를 표시한다.
- 사용자의 Notion 발행 승인을 받는다.
- 외부 API를 직접 호출하지 않는다.

### `main_back.py`

- 화면에서 받은 입력을 백엔드 처리에 전달한다.
- `workflow.py`를 호출하고 결과를 화면에 반환한다.
- MVP에서는 FastAPI 서버를 만들지 않는다.

### `workflow.py`

- 네 Agent의 실행 순서를 관리한다.
- 일반 Python 함수 호출로 연결한다.
- 복잡한 그래프 프레임워크를 사용하지 않는다.

### `agents/`

- `youtube.py`: URL 검증, 영상 ID 추출, 자막 수집
- `lesson.py`: 자막, 사용자 요청, 프롬프트, 템플릿을 사용해 강의자료 생성
- `review.py`: 필수 항목, 내용 일관성, 퀴즈를 검증
- `notion.py`: 승인된 강의자료를 Notion 페이지로 발행

Agent와 외부 API 호출 코드를 별도 `services/` 폴더로 나누지 않는다. 한 파일이 지나치게 커지거나 같은 API 코드가 여러 곳에서 반복될 때만 분리를 검토한다.

## 데이터 전달

MVP에서는 Agent 사이의 데이터를 하나의 `dict`로 전달한다. 구조가 복잡해지거나 필드 오류가 반복될 때만 Pydantic 모델을 추가한다.

## SQLite 캐시

- YouTube 텍스트는 영상 ID 기준으로 30일 캐시한다.
- 강의자료와 검토 결과는 입력 조건, 모델, 프롬프트, 템플릿을 포함한 키로 7일 캐시한다.
- Notion 저장과 PPTX 파일 생성은 매 요청마다 수행한다.
- SQLite 파일을 자동으로 생성하며, 읽기·쓰기 오류가 발생하면 캐시 없이 계속 실행한다.

## Firebase

Firebase는 결과 이력 저장이 필요할 때만 추가한다. 초기에는 Firestore 컬렉션 하나를 사용하며 자막 원문은 기본적으로 저장하지 않는다.

## 구조 변경 기준

새 파일이나 폴더를 추가하기 전에 다음을 확인한다.

1. 현재 MVP 기능에 반드시 필요한가?
2. 기존 파일에 간단히 구현할 수 없는가?
3. 같은 코드가 실제로 두 번 이상 반복되는가?
4. 새 구조를 처음 보는 사람이 쉽게 이해할 수 있는가?

답이 명확하지 않으면 기존 구조를 유지한다.
