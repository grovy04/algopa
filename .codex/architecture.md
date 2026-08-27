# Architecture Guide

## 목적

이 문서는 `기획서.md`를 기준으로 YouTube 강의자료 생성 Agent MVP의 구조와
파일별 책임을 설명한다. 기능을 추가하거나 파일 위치를 변경할 때 확인한다.

## MVP 원칙

- 가장 단순하게 동작하는 구조를 우선한다.
- 현재 필요한 기능만 구현한다.
- 사용되지 않는 폴더와 추상화 계층을 미리 만들지 않는다.
- 각 Agent는 별도 서버가 아니라 하나의 Python 프로젝트 안에서 실행한다.
- Streamlit은 화면과 상태 표시에 집중하고 외부 API를 직접 호출하지 않는다.
- FastAPI는 요청 검증, 비동기 작업 생성, 상태 조회 및 결과 반환을 담당한다.
- Agent 실행 순서와 분기는 LangGraph로 관리한다.
- 작업 상태는 서버 메모리에 최대 100개까지 저장한다.
- ChromaDB, Firebase, Redis 및 별도 작업 큐는 MVP에서 사용하지 않는다.
- 서버 재시작 시 메모리에 저장된 작업 상태가 사라지는 것을 허용한다.
- 기존 파일을 사용자 요청 없이 이동하거나 삭제하지 않는다.

## 프로젝트 구조

```text
D:\algopa\
├── main_front.py             # Streamlit 입력, 진행 상태 및 결과 화면
├── main_back.py              # FastAPI 엔드포인트와 인메모리 작업 관리
├── workflow.py               # LangGraph 기반 Agent 실행 순서와 분기
├── agents\
│   ├── __init__.py
│   ├── youtube.py            # YouTube 자막 수집과 음성인식 대체 처리
│   ├── lesson.py             # Markdown 강의자료 생성
│   ├── review.py             # Python 규칙 및 LLM 품질 검토
│   └── notion.py             # Notion 페이지 발행
├── prompts\
│   ├── lesson.md             # 강의자료 생성 프롬프트
│   └── review.md             # 의미 품질 검토 프롬프트
├── templates\
│   └── lesson.md             # 강의자료 출력 양식
├── tests\
│   ├── test_agents.py        # Agent 입력과 출력 검증
│   └── test_workflow.py      # 전체 처리 흐름 회귀 테스트
├── .codex\                   # Codex용 상세 프로젝트 지침
├── AGENTS.md                 # 기본 프로젝트 규칙
├── 기획서.md                 # MVP 요구사항의 기준 문서
├── .env                      # 비밀 환경변수, Git 제외
└── README.md                 # 설치 및 실행 안내
```

구조도는 MVP의 목표 상태를 나타낸다. 아직 구현하지 않은 파일은 해당 기능을
개발하는 시점에만 추가한다.

## 전체 처리 흐름

```text
사용자
  → main_front.py
  → POST /lecture
  → main_back.py가 job_id 반환
  → workflow.py의 LangGraph 실행
      → agents/youtube.py
      → agents/lesson.py
      → agents/review.py
          ├─ pass 또는 warning → agents/notion.py → completed
          └─ fail → Notion 발행 없이 completed
  → main_front.py가 상태와 결과 조회
```

처리 중 예외가 발생하면 작업 상태를 `failed`로 바꾸고 사용자가 이해할 수 있는
오류 메시지를 저장한다.

## 파일별 책임

### `main_front.py`

- Streamlit 입력 화면을 표시한다.
- `POST /lecture`로 작업을 생성한다.
- 1초 간격으로 작업 상태를 조회한다.
- 현재 단계, 진행률, 검토 결과 및 Notion 결과를 표시한다.
- OpenAI, YouTube 및 Notion API를 직접 호출하지 않는다.

### `main_back.py`

- FastAPI 애플리케이션과 요청·응답 모델을 정의한다.
- 입력값을 검증하고 비동기 작업을 생성한다.
- 서버 메모리에 최대 100개의 작업 상태와 결과를 저장한다.
- 백그라운드에서 `workflow.py`를 실행한다.
- 상태 조회와 최종 결과 API를 제공한다.
- 외부 API의 오류를 사용자가 이해할 수 있는 응답으로 변환한다.


### `workflow.py`

- LangGraph로 YouTube, Lesson, Review, Notion Agent의 실행 순서를 관리한다.
- 각 단계가 시작되거나 완료될 때 작업 상태와 진행률을 갱신한다.
- Review 상태에 따라 Notion 발행 여부를 분기한다.
- `pass`와 `warning`은 Notion Agent로 전달한다.
- `fail`은 정상 완료로 처리하되 Notion 결과를 만들지 않는다.
- Review 실패 결과를 자동으로 수정하지 않는다.


### `agents/`

- `youtube.py`: URL 검증, 영상 ID 추출, 자막 수집, 오디오 음성인식
- `lesson.py`: 사용자 조건과 자막을 반영한 Markdown 강의자료 생성
- `review.py`: Python 규칙과 LLM을 이용한 발행 가능 여부 판정
- `notion.py`: `pass` 또는 `warning` 강의자료를 Notion 페이지로 발행

Agent와 외부 API 호출 코드를 별도 `services/` 폴더로 나누지 않는다. 한 파일이 지나치게 커지거나 같은 API 코드가 여러 곳에서 반복될 때만 분리를 검토한다.

## 작업 상태 관리

| 단계 | 상태 코드 | 진행률 |
|---|---|---:|
| 요청 접수 | `queued` | 5% |
| YouTube 처리 | `youtube` | 10% |
| 강의자료 생성 | `lesson` | 30% |
| 품질 검토 | `review` | 70% |
| Notion 발행 | `notion` | 90% |
| 완료 | `completed` | 100% |
| 실패 | `failed` | 마지막 진행률 유지 |

진행률은 예상 시간이 아니라 실제 처리 단계의 완료 여부를 나타낸다.

## 데이터 전달

- FastAPI 경계에서는 Pydantic 모델로 입력 범위와 응답 형식을 검증한다.
- LangGraph 내부 상태는 워크플로에 필요한 필드를 가진 `TypedDict`로 정의한다.
- 최종 `LectureResponse`는 `lecture_request`, `youtube`, `lesson`, `review`를
  포함한다.
- Review가 `pass` 또는 `warning`이면 `notion`을 포함한다.
- Review가 `fail`이면 `notion`을 포함하지 않는다.
- API 키, 토큰 및 자막 원문을 작업 로그에 기록하지 않는다.

## API 책임

| Method | Endpoint | 책임 |
|---|---|---|
| `POST` | `/lecture` | 작업을 생성하고 `job_id`, `queued` 반환 |
| `GET` | `/lecture/{job_id}/status` | 단계, 진행률 및 메시지 반환 |
| `GET` | `/lecture/{job_id}/result` | 완료된 `LectureResponse` 반환 |
| `GET` | `/lecture` | 기존 동기 방식 호환 |

- 없는 작업 ID에는 `404`를 반환한다.
- 진행 중인 작업의 결과 요청에는 `202`를 반환한다.
- 잘못된 요청 입력에는 FastAPI 검증 결과인 `422`를 반환한다.

## 외부 연동과 환경변수

- OpenAI API는 강의자료 생성, 의미 품질 검토 및 음성인식에 사용한다.
- Notion API는 검토를 통과한 강의자료 발행에 사용한다.
- 인증 정보는 `.env`에서 읽으며 코드와 문서에 실제 값을 작성하지 않는다.
- 요청의 Notion 상위 페이지 ID가 환경변수보다 우선한다.

## 테스트 경계

- 외부 API 호출은 테스트 대역으로 교체하고 실제 네트워크를 사용하지 않는다.
- 각 Agent의 입력과 출력 형식을 단위 테스트로 검증한다.
- 전체 상태 전이와 Review 결과별 Notion 분기를 워크플로 테스트로 검증한다.
- `pass`와 `warning`은 발행되고 `fail`은 발행되지 않는지 확인한다.
- 서버 메모리 작업의 생성, 상태 조회, 완료 및 실패 응답을 검증한다.

## 구조 변경 기준

새 파일이나 폴더를 추가하기 전에 다음을 확인한다.

1. 현재 MVP 기능에 반드시 필요한가?
2. 기존 파일에 간단히 구현할 수 없는가?
3. 같은 코드가 실제로 두 번 이상 반복되는가?
4. 새 구조를 처음 보는 사람이 쉽게 이해할 수 있는가?

답이 명확하지 않으면 기존 구조를 유지한다.
