# YouTube 강의자료 생성 Agent MVP

YouTube 영상의 자막 또는 음성을 텍스트로 변환하고, LLM으로 강의자료를 생성·검토한 뒤 Notion 페이지에 저장하는 MVP입니다.

## 주요 기능

- YouTube URL과 강의 조건 입력
- YouTube 자막 우선 수집
- 자막이 없으면 영상 오디오를 내려받아 음성인식
- LangChain과 LangGraph를 이용한 Markdown 강의자료 생성
- Python 규칙 검사와 LLM을 이용한 강의자료 품질 검토
- 검토 결과가 `pass` 또는 `warning`이면 Notion 페이지 발행
- 검토 결과가 `fail`이면 Notion 발행 중단
- 실제 백엔드 처리 단계에 따른 Streamlit 프로그레스바 제공

## 처리 흐름

```text
Streamlit 입력
  → 비동기 작업 생성
  → YouTube 텍스트 수집
  → 강의자료 생성
  → 강의자료 검토
  → Notion 페이지 저장
  → 결과와 페이지 URL 표시
```

진행률은 백엔드의 실제 단계에 따라 표시됩니다.

| 단계 | 진행률 |
|---|---:|
| 요청 접수 | 5% |
| YouTube 텍스트 수집 | 10% |
| 강의자료 생성 | 30% |
| 강의자료 검토 | 70% |
| Notion 저장 | 90% |
| 완료 | 100% |

## 프로젝트 구조

```text
C:\myJob_algopa\
├── main_front.py          # Streamlit 입력 및 결과 화면
├── main_back.py           # FastAPI 및 비동기 작업 상태 관리
├── youtube.py             # 자막 수집 및 음성인식 fallback
├── notion.py              # Notion API 페이지 발행
├── agents\
│   ├── lesson.py          # 강의자료 생성
│   └── review.py          # 규칙 검사 및 LLM 품질 검토
├── prompts\
│   ├── lesson.md          # 강의자료 생성 규칙
│   └── review.md          # 검토 기준
├── templates\
│   └── lesson.md          # 강의자료 Markdown 양식
├── tests\
│   └── test_workflow.py   # 핵심 처리 흐름 테스트
├── 기획서.md
├── pyproject.toml
└── .env
```

## 사전 준비

- Python 3.12
- `uv`
- OpenAI API 키
- Notion Internal Integration 토큰
- Integration에 연결된 Notion 상위 페이지
- 자막이 없는 영상을 처리하려면 `ffmpeg`

## 환경변수

프로젝트 루트의 `.env`에 다음 값을 설정합니다.

```env
OPENAI_API_KEY=your_openai_api_key
NOTION_TOKEN=your_notion_integration_token
NOTION_PAGE_ID=your_notion_parent_page_id

# 선택 설정
OPENAI_LESSON_MODEL=gpt-5.4-mini
OPENAI_REVIEW_MODEL=gpt-5.4-mini
```

토큰을 코드나 Git 저장소에 올리지 마세요. Notion 상위 페이지는 해당 Integration에 연결되어 있어야 합니다.

## 설치

```powershell
cd C:\myJob_algopa
uv sync
```

## 실행

터미널 두 개를 사용합니다.

백엔드:

```powershell
uv run uvicorn main_back:app --host 127.0.0.1 --port 8000
```

프론트엔드:

```powershell
uv run streamlit run main_front.py --server.address 127.0.0.1 --server.port 8501
```

브라우저에서 다음 주소를 엽니다.

```text
http://127.0.0.1:8501
```

FastAPI 문서는 다음 주소에서 확인할 수 있습니다.

```text
http://127.0.0.1:8000/docs
```

## 비동기 API

| Method | Endpoint | 설명 |
|---|---|---|
| `POST` | `/lecture` | 작업 생성 후 `job_id` 반환 |
| `GET` | `/lecture/{job_id}/status` | 현재 단계와 진행률 조회 |
| `GET` | `/lecture/{job_id}/result` | 완료된 최종 결과 조회 |
| `GET` | `/lecture` | 기존 동기 호출 호환용 |

작업 상태는 서버 메모리에 최대 100개까지 보관합니다. FastAPI 서버를 재시작하면 작업 상태가 사라집니다.

## 테스트

```powershell
uv run python -m pytest tests/test_workflow.py -q
```

외부 YouTube, LLM, Notion 호출은 테스트에서 가짜 응답으로 대체합니다.

## 커스터마이징

- 강의자료 구조 변경: `templates/lesson.md`
- 강의자료 생성 규칙 변경: `prompts/lesson.md`
- 검토 기준 변경: `prompts/review.md`
- 생성 모델 변경: `.env`의 `OPENAI_LESSON_MODEL`
- 검토 모델 변경: `.env`의 `OPENAI_REVIEW_MODEL`
- 프론트 입력 기본값 변경: `main_front.py`
- 진행 단계와 진행률 변경: `main_back.py`의 `run_lecture_job()`

## 문제 해결

- 백엔드 연결 실패: `127.0.0.1:8000`에서 FastAPI가 실행 중인지 확인합니다.
- Notion `401`: `NOTION_TOKEN`이 올바른지 확인합니다.
- Notion `403` 또는 `404`: 상위 페이지가 Integration에 연결됐는지 확인합니다.
- 자막 없는 영상 처리 실패: `ffmpeg` 설치와 OpenAI API 키를 확인합니다.
- 작업 조회 `404`: FastAPI가 재시작되어 메모리 작업 정보가 사라졌을 수 있습니다.
