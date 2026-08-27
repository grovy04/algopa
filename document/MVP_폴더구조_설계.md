# 강의자료 생성 Agent MVP 폴더 구조

## 1. 결론

MVP에서는 `agents/`와 `services/`를 나누지 않는다.

두 계층을 분리하면 외부 API 교체와 단위 테스트에는 유리하지만, 지금은 기능당 구현 파일이 작고 처리 흐름도 하나뿐이다. 따라서 Agent의 판단과 해당 API 호출을 같은 파일에 두는 편이 이해하고 수정하기 쉽다.

프로젝트 루트는 `C:\myJob_algopa`이다.

## 2. 최소 폴더 구조

```text
C:\myJob_algopa\
├── main_front.py             # Streamlit 화면 실행 진입점
├── main_back.py              # 백엔드 실행 진입점
├── workflow.py               # 4개 기능의 실행 순서 관리
├── agents\
│   ├── __init__.py
│   ├── youtube.py            # 영상 정보·자막 가져오기
│   ├── lesson.py             # LLM으로 강의자료 만들기
│   ├── review.py             # 생성 결과 검증하기
│   └── notion.py             # Notion 페이지로 보내기
├── prompts\
│   ├── lesson.md             # 강의자료 생성 규칙
│   └── review.md             # 검증 규칙
├── templates\
│   └── lesson.md             # 이유정 강의자료 form
├── tests\
│   └── test_workflow.py      # 전체 흐름 중심 테스트
├── document\
│   └── MVP_폴더구조_설계.md
├── .env                     # API 키, Git 제외
├── .env.example             # 필요한 환경변수 이름
├── .gitignore
├── pyproject.toml
└── README.md
```

핵심 Python 파일은 `main_front.py`, `main_back.py`, `workflow.py`, 네 개 Agent 파일까지 총 7개다.

## 3. 파일별 책임

### `main_front.py`

- YouTube URL과 추가 요청 입력
- 생성 버튼과 현재 단계 표시
- 강의자료 미리보기
- Notion 전송 승인
- 완료된 Notion URL 표시

Streamlit 화면은 다음 명령으로 실행한다.

```powershell
streamlit run main_front.py
```

### `main_back.py`

- 화면에서 전달받은 입력을 `workflow.py`에 전달
- 백엔드 처리 시작점 제공
- 처리 성공·실패 결과 반환

MVP에서는 FastAPI 서버를 만들지 않는다. `main_front.py`가 `main_back.py`의 함수를 직접 호출한다.

### `workflow.py`

다음 실행 순서와 성공·실패만 관리한다. LangGraph 대신 일반 Python 함수로 연결한다.

```text
youtube → lesson → review → 사용자 승인 → notion
```

### `agents/youtube.py`

- YouTube URL 검증과 영상 ID 추출
- 한국어 또는 영어 자막 가져오기
- 영상 제목과 URL 정리
- 자막이 없을 때 오류 반환

별도의 `youtube_service.py`는 만들지 않는다.

### `agents/lesson.py`

- 생성 프롬프트와 강의자료 템플릿 읽기
- 자막과 사용자 추가 요청 조합
- LLM 호출
- Markdown 강의자료 반환

별도의 `llm_service.py`는 만들지 않는다.

### `agents/review.py`

- 필수 항목 누락 검사
- 자막과 결과의 일치 여부 검토
- 퀴즈 정답과 해설 확인
- `pass`, `warning`, `fail`과 수정 의견 반환

자동 수정 반복은 하지 않는다. 검증 결과와 강의자료를 사용자에게 함께 보여준다.

### `agents/notion.py`

- Markdown을 Notion 블록으로 변환
- Notion 페이지 생성
- 페이지 URL 반환

별도의 `notion_service.py`는 만들지 않는다.

## 4. 입력 구조

사용자 입력은 두 개만 받는다.

```text
youtube_url
custom_instruction
```

예시:

```text
YouTube URL: https://youtube.com/watch?v=...
추가 요청: 비전공자 대상의 60분 강의로 만들어줘
```

화면에서 `@` 기호를 요구할 필요는 없다. 입력란 이름은 `추가 요청`으로 표시하고 내부 변수만 `custom_instruction`으로 사용한다.

## 5. Prompt 구성

Agent 2가 다음 네 가지를 합쳐 LLM에 전달한다.

```text
prompts/lesson.md
+ templates/lesson.md
+ YouTube 자막
+ 사용자 추가 요청
```

- `prompts/lesson.md`: 작성 원칙과 금지사항
- `templates/lesson.md`: 결과에 포함할 제목과 섹션
- 사용자 추가 요청: 대상, 난이도, 시간, 말투 등의 가변 조건

## 6. 처리 흐름

```mermaid
flowchart LR
    UI["Streamlit"] --> A1["YouTube"]
    A1 --> A2["강의자료 생성"]
    A2 --> A3["검증"]
    A3 --> OK["사용자 확인"]
    OK -->|승인| A4["Notion 전송"]
```

Firebase는 MVP에서 생성 결과 이력 저장에만 사용한다. `firebase.py`는 실제 이력 저장을 구현할 때 추가한다.

## 7. 최소 데이터 전달 형식

처음에는 `models/` 폴더 없이 Python `dict`를 사용한다.

```python
result = {
    "video": {
        "id": "...",
        "title": "...",
        "url": "...",
        "transcript": "...",
    },
    "lesson_markdown": "...",
    "review": {
        "status": "pass",
        "issues": [],
    },
    "notion_url": None,
}
```

필드가 복잡해지거나 형식 오류가 반복될 때 Pydantic 모델을 추가한다.

## 8. Firebase 저장 범위

Firebase가 꼭 필요한 경우 Firestore 컬렉션 하나만 사용한다.

```text
jobs/{jobId}
  status
  youtubeUrl
  customInstruction
  lessonMarkdown
  reviewStatus
  notionUrl
  error
  createdAt
```

자막 원문은 기본적으로 저장하지 않는다.

## 9. MVP에서 만들지 않을 것

- `services/`와 `models/` 계층
- `api/` 폴더와 FastAPI 서버
- LangGraph
- ChromaDB 또는 벡터 검색
- 외부 캐시 서버와 작업 큐
- 별도 프런트엔드 프로젝트
- Agent별 독립 서버
- Repository 패턴
- 각 파일마다 잘게 나눈 테스트

## 10. 언제 `services/`를 분리하는가

다음 문제가 실제로 생길 때만 분리한다.

- YouTube 수집 방식을 두 종류 이상 지원할 때
- LLM 제공자를 자주 교체해야 할 때
- 같은 Notion 호출 코드를 여러 기능에서 사용할 때
- 외부 API를 가짜 구현으로 바꾼 단위 테스트가 많이 필요할 때
- 한 Agent 파일이 약 300줄을 넘어 이해하기 어려울 때

그전에는 현재의 평평한 구조를 유지한다.

## 11. 구현 순서

1. `templates/lesson.md`에 실제 이유정 강의자료 양식을 확정한다.
2. `youtube.py`로 자막 수집을 확인한다.
3. `lesson.py`로 강의자료를 생성한다.
4. `review.py`로 최소 검증을 추가한다.
5. `main_front.py`와 `main_back.py`에서 입력과 결과 미리보기를 연결한다.
6. 사용자 승인 뒤 `notion.py`를 연결한다.
7. 마지막에 필요하면 Firestore 결과 저장을 추가한다.

프로그램 구현 전에는 위 구조와 강의자료 템플릿부터 확정한다.
