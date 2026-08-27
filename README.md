# ALGOPA(AI 강의자료 생성기)

YouTube 영상의 자막 또는 음성을 텍스트로 변환하고, 웹 보완 자료와 LLM을 이용해 강의자료를 생성·검토한 뒤 Notion 또는 PPTX로 출력하는 MVP이다.

## 주요 기능

- Streamlit 입력 화면과 단계별 진행률 표시
- YouTube 자막 우선 수집
- 자막이 없을 때 오디오 추출 및 음성인식 fallback
- Tavily를 이용한 웹 보완 자료 검색(선택)
- LangChain 1.x와 LangGraph 1.x 기반 강의자료 생성
- Python 규칙과 LLM을 결합한 품질 검토
- Notion 페이지 저장 또는 PPTX 다운로드
- Notion 설정 누락·저장 실패 시 Markdown 결과 유지
- 내용 분량에 따라 늘어나는 PPTX 슬라이드
- PPTX 문장 보존, 객관식 문제 단위 분리, Markdown 표의 네이티브 표 변환
- SQLite 기반 반복 생성 결과 재사용

## 처리 흐름

```text
Streamlit 입력
  → FastAPI 비동기 작업 생성
  → SQLite에서 기존 영상 텍스트·생성 결과 확인
  → YouTube 자막 수집 또는 음성인식
  → Tavily 웹 보완 검색(설정된 경우)
  → Lesson Agent 강의자료 생성
  → Review Agent 품질 검토
  → Notion 저장 또는 PPTX 생성
  → Streamlit 결과 표시
```

Review 결과가 `fail`이면 출력 생성을 중단하지만 생성된 강의자료와 검토 결과는 반환한다. `warning`은 개선 항목을 표시하면서 출력을 계속한다.

Notion 출력에서 토큰, 상위 페이지 ID 또는 권한이 없으면 전체 작업을 실패시키지 않는다. 화면 하단에 Notion으로 저장하려던 Markdown 전체와 다운로드 버튼을 표시한다.

## 프로젝트 구조

```text
C:\myJob_algopa\
├── main_front.py                 # Streamlit 입력·진행률·결과 화면
├── main_back.py                  # FastAPI API와 메모리 기반 비동기 작업 관리
├── cache.py                      # 로컬 SQLite 캐시
├── youtube.py                    # YouTube URL 검증, 자막, 음성인식 fallback
├── research.py                   # Tavily 웹 보완 검색
├── notion.py                     # Notion API 페이지 저장
├── pptx.py                       # 동적 PPTX 생성과 Markdown 표 변환
├── workflow.py                   # 초기 워크플로 파일
├── agents\
│   ├── lesson.py                 # LangChain·LangGraph 강의자료 생성
│   └── review.py                 # 규칙 및 LLM 품질 검토
├── prompts\
│   ├── lesson.md                 # 생성 규칙과 문체·퀴즈 규칙
│   └── review.md                 # 검토 기준
├── templates\
│   ├── lesson.md                 # Markdown 강의자료 구조
│   └── lecture_template.pptx     # PPTX 디자인 템플릿
├── generated\                   # 생성된 PPTX 파일
├── tests\
│   └── test_workflow.py          # 핵심 흐름 테스트
├── .codex\                      # 프로젝트별 Codex 지침
├── AGENTS.md                     # 기본 프로젝트 규칙
├── .env                          # 로컬 비밀 환경변수
├── .env.example                  # 환경변수 이름 예시
├── 기획서.md
├── pyproject.toml
└── README.md
```

## 입력값

| 입력값 | 필수 | 형식·범위 | 설명 |
|---|---:|---|---|
| YouTube URL | 예 | 지원 URL | 분석할 영상 |
| 강의 제목 | 아니요 | 문자열 | 미입력 시 자동 생성 |
| 학습 대상 | 예 | 자유 입력 | 예: 비전공 성인 초급자 |
| 수업 시간 | 예 | 30~480분 | 강의 분량과 구성 기준 |
| 결과 언어 | 예 | `ko`, `en` | 한국어 또는 영어 |
| 강의 유형 | 예 | `theory`, `practice`, `mixed` | 이론·실습·혼합 |
| 퀴즈 수 | 아니요 | 0~20 | 객관식 문제 수 |
| 실습 과제 포함 | 아니요 | Boolean | 실습 과제 생성 여부 |
| 출력 형식 | 예 | `notion`, `pptx` | 저장 또는 다운로드 방식 |
| Notion 상위 페이지 ID | 아니요 | Page ID | 요청값 우선, 없으면 환경변수 사용 |

## 사전 준비

- Python 3.12
- `uv`
- OpenAI API 키
- 자막 없는 영상까지 처리하려면 `ffmpeg`
- 웹 보완 검색을 사용하려면 Tavily API 키
- Notion 저장을 사용하려면 Notion Integration 토큰과 연결된 상위 페이지

Notion 설정은 선택 사항이다. 설정이 없어도 강의자료 생성과 화면 표시는 가능하다.

## 환경변수

프로젝트 루트의 `.env`에 필요한 값만 설정한다.

```env
OPENAI_API_KEY=your_openai_api_key

# 선택: 웹 보완 검색
TAVILY_API_KEY=your_tavily_api_key

# 선택: Notion 저장
NOTION_TOKEN=your_notion_integration_token
NOTION_PAGE_ID=your_notion_parent_page_id

# 선택: 모델 변경
OPENAI_LESSON_MODEL=gpt-5.6-sol
OPENAI_REVIEW_MODEL=gpt-5.4-mini
```

실제 API 키와 토큰은 문서, 코드, Git 저장소에 올리지 않는다.

## 설치

```powershell
cd C:\myJob_algopa
uv sync
```

자막 없는 영상의 오디오 처리를 위해 시스템에 `ffmpeg`가 설치되어 있어야 한다.

## 실행

두 개의 터미널을 사용한다.

### FastAPI 백엔드

```powershell
uv run uvicorn main_back:app --host 127.0.0.1 --port 8000
```

- API 문서: `http://127.0.0.1:8000/docs`
- 로컬 전용 실행을 원하면 `--host 127.0.0.1`을 명시한다.

### Streamlit 프론트엔드

```powershell
uv run streamlit run main_front.py --server.address 127.0.0.1 --server.port 8501
```

- 화면: `http://127.0.0.1:8501`

## API

| Method | Endpoint | 설명 |
|---|---|---|
| `POST` | `/lecture` | 작업을 생성하고 `job_id` 반환 |
| `GET` | `/lecture/{job_id}/status` | 단계, 진행률, 메시지 조회 |
| `GET` | `/lecture/{job_id}/result` | 완료된 최종 결과 조회 |
| `GET` | `/lecture/{job_id}/pptx` | 생성된 PPTX 다운로드 |
| `GET` | `/lecture` | 동기 호출 호환용 |

비동기 작업은 서버 메모리에 최대 100개까지 저장된다. 서버를 재시작하면 작업 상태가 사라진다.

## 진행 단계

| 단계 | 진행률 | 설명 |
|---|---:|---|
| 요청 접수 | 5% | 작업 ID 생성 |
| YouTube | 10% | 자막 또는 음성 텍스트 수집 |
| 웹 검색 | 20% | Tavily 보완 자료 검색 |
| 강의자료 생성 | 35% | Lesson Agent 실행 |
| 품질 검토 | 70% | Review Agent 실행 |
| Notion/PPTX | 90% | 선택한 출력 처리 |
| 완료 | 100% | 결과 조회 가능 |

진행률은 남은 시간을 예측하는 값이 아니라 현재 처리 단계를 나타낸다.

## 출력 동작

### Notion

- 요청의 상위 페이지 ID를 우선 사용
- 없으면 `.env`의 `NOTION_PAGE_ID` 사용
- 성공하면 생성된 페이지 링크 표시
- 설정 누락 또는 API 오류 시 작업은 정상 완료
- 화면 하단에 Markdown 전체 표시 및 다운로드 제공

### PPTX

- `templates/lecture_template.pptx`의 디자인 사용
- 내용량에 따라 슬라이드 자동 증가
- 긴 문장을 축약하거나 말줄임표로 삭제하지 않음
- 질문과 보기 `1)~4)`를 한 슬라이드에 유지
- 정답과 해설은 다음 슬라이드에 배치
- Markdown 표를 실제 PowerPoint 표로 변환
- 긴 표는 최대 4개 데이터 행씩 분리하고 헤더 반복

## SQLite 캐시

- 1단계 캐시는 YouTube 영상 ID를 기준으로 자막·음성인식 텍스트를 30일간 저장한다.
- 2단계 캐시는 웹 검색 결과·강의자료·검토 결과를 7일간 함께 저장한다.
- YouTube URL만 같고 강의 조건이 달라지면 영상 텍스트만 재사용하고 강의자료는 새로 생성한다.
- 영상과 강의 조건, 모델, 프롬프트, 템플릿, Tavily 사용 여부가 모두 같으면 LLM 생성과 검토를 생략하고 완성 결과를 재사용한다.
- 출력 형식과 Notion 상위 페이지는 캐시 키에서 제외하므로 같은 강의자료를 Notion 또는 PPTX로 다시 발행할 수 있다.
- 검토 단계 이전에 실패한 작업은 완성 결과 캐시에 저장되지 않으므로 다음 요청에서 강의자료와 검토를 다시 실행한다.
- 화면의 `캐시된 YouTube 텍스트를 사용해 강의자료를 생성했습니다.`는 1단계만 적중한 상태다.
- 화면의 `이전에 생성한 강의자료와 검토 결과를 SQLite에서 불러왔습니다.`는 2단계까지 적중한 상태다.
- SQLite 읽기·쓰기 오류 발생 시 캐시 없이 기존 생성 흐름을 유지한다.
- 캐시는 `data/algopa_cache.db`에 저장하며 작업 진행 상태는 계속 서버 메모리에 저장한다.

## 테스트

```powershell
uv run python -m pytest -q
```

현재 핵심 테스트는 19개이며 외부 YouTube, OpenAI, Tavily, Notion 호출은 가짜 응답으로 대체한다.

## 커스터마이징

| 변경 대상 | 파일 |
|---|---|
| 강의자료 섹션 구조 | `templates/lesson.md` |
| 문체, 깊이, 퀴즈 형식 | `prompts/lesson.md` |
| 검토 기준 | `prompts/review.md`, `agents/review.py` |
| 생성 모델 | `.env`의 `OPENAI_LESSON_MODEL` |
| 검토 모델 | `.env`의 `OPENAI_REVIEW_MODEL` |
| PPTX 디자인 | `templates/lecture_template.pptx` |
| PPTX 분할·표 규칙 | `pptx.py` |
| 화면 입력과 결과 표시 | `main_front.py` |
| 진행 단계와 오류 정책 | `main_back.py` |

템플릿의 섹션 제목을 변경하면 Lesson 프롬프트, Review 필수 섹션 검사, PPTX 섹션 인식 키워드도 함께 확인한다.

## 문제 해결

- 백엔드 연결 실패: `127.0.0.1:8000`에서 FastAPI 실행 여부 확인
- 작업 조회 `404`: 서버 재시작으로 메모리 작업이 삭제됐는지 확인
- YouTube 처리 실패: URL, 자막 제공 여부, `ffmpeg`, OpenAI 키 확인
- 웹 검색 미사용: `TAVILY_API_KEY` 확인. 키가 없으면 검색만 생략
- Notion 저장 실패: 토큰, 페이지 ID, Integration 연결 권한 확인. 강의자료는 화면 하단에서 확인 가능
- PPTX가 이전 형식으로 생성됨: 백엔드를 재시작하고 새 작업으로 다시 생성

## MVP 제한사항

- 로그인과 사용자별 권한 없음
- 작업 상태와 이력의 영구 저장 없음
- 여러 서버 인스턴스 간 작업 상태 공유 없음
- 여러 YouTube 영상을 하나의 강의로 합치는 기능 없음
- Review 결과의 자동 재작성 없음
- Notion 사용자별 OAuth 연결 없음