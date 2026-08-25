# AI 강의자료 생성 Agent — Firebase 기반 MVP 기획서

| 항목 | 내용 |
| --- | --- |
| 프로젝트명 | 강의자료 뚝딱이 MVP |
| 문서 버전 | v0.1 |
| 작성일 | 2026-08-25 |
| 목표 사용자 | 유튜브 교육 영상을 강의안으로 빠르게 바꾸려는 1인 강사 |
| 핵심 가치 | 영상 URL 하나로 검토 가능한 강의자료 초안을 만든다 |
| 기본 결과물 | Markdown 강의자료 초안과 출처 링크 |

## 1. 한 줄 정의

사용자가 유튜브 URL과 최소 옵션을 입력하면 자막과 Wikipedia 보충 자료를 바탕으로 강의 개요, 핵심 설명, 퀴즈가 포함된 Markdown 초안을 생성하고 저장하는 단일 사용자용 웹 앱이다.

## 2. 기존 기획서 분석

원안은 기능과 안전장치가 충실하지만 첫 MVP로는 범위가 크다.

- LangGraph, FastAPI, Streamlit, ChromaDB, 별도 메타데이터 DB, 작업 큐를 동시에 운영한다.
- 자막이 없을 때 음원 다운로드와 Whisper 전사까지 처리한다.
- 관련성 평가, 검색어 재작성, 부분 재생성, 체크포인트, SSE, Notion 발행을 모두 포함한다.
- 운영 수준의 재시도·관찰성·멱등성·품질 지표까지 처음부터 구현한다.

이 구성은 좋은 최종 방향이지만 핵심 가설인 “영상으로부터 쓸 만한 강의 초안을 만들 수 있는가”를 검증하기 전에 개발량이 커진다. 따라서 MVP는 입력 → 자료 수집 → 생성 → 검토·저장의 한 경로만 구현한다.

## 3. MVP 목표와 성공 기준

### 목표

1. 자막이 제공되는 공개 유튜브 영상 1개를 처리한다.
2. 영상 내용과 Wikipedia 보충 자료로 한국어 강의 초안을 만든다.
3. 사용자가 결과를 화면에서 검토하고 Markdown으로 복사하거나 내려받는다.
4. 입력, 처리 상태, 결과, 오류를 Firebase에 저장한다.

### 성공 기준

- 테스트 영상 10개 중 8개 이상에서 초안이 생성된다.
- 결과에 제목, 학습 목표, 핵심 개념, 요약, 퀴즈, 출처가 모두 있다.
- 강사가 10분 이내의 수정으로 시범 강의에 사용할 수 있다고 평가한 결과가 70% 이상이다.
- 동일 작업의 상태와 결과를 다시 열어볼 수 있다.

## 4. 대상과 핵심 사용자 흐름

### 대상

- 첫 버전은 로그인 없는 단일 관리자 또는 소수의 내부 테스터를 대상으로 한다.
- 한국어 결과만 지원한다.
- 자막이 있는 30분 이하의 공개 교육 영상만 지원한다.

### 사용자 흐름

1. 사용자가 유튜브 URL을 입력한다.
2. 학습자 수준과 수업 시간만 선택한다.
3. 시스템이 자막을 수집하고 핵심 주제를 찾는다.
4. Wikipedia 문서 1~2개에서 보충 내용을 가져온다.
5. LLM이 정해진 형식의 강의자료를 생성한다.
6. 사용자가 결과와 출처를 검토한다.
7. 결과를 Markdown으로 복사하거나 다운로드한다.

## 5. MVP 기능 범위

### 반드시 포함

| ID | 기능 | 설명 |
| --- | --- | --- |
| M-01 | URL 입력·검증 | YouTube 영상 ID를 추출하고 잘못된 URL을 거절한다. |
| M-02 | 자막 수집 | 한국어 우선, 없으면 영어 자막을 사용한다. |
| M-03 | 주제 추출 | LLM이 주제와 Wikipedia 검색어 1~2개를 만든다. |
| M-04 | 보충 자료 수집 | Wikipedia 문서 1~2개의 요약 또는 관련 절을 가져온다. |
| M-05 | 강의자료 생성 | 고정된 출력 스키마에 맞춰 한국어 초안을 만든다. |
| M-06 | 출처 표시 | 영상 URL과 사용한 Wikipedia URL을 결과 하단에 표시한다. |
| M-07 | 상태·결과 저장 | Firestore에 작업 상태, 옵션, 결과, 오류를 저장한다. |
| M-08 | 결과 사용 | 화면 복사 및 `.md` 다운로드를 제공한다. |

### MVP에서 제외

- 자막 없는 영상의 Whisper 전사
- ChromaDB 및 임베딩 기반 RAG
- LangGraph와 복잡한 Agent 분기
- FastAPI와 별도 작업 큐
- Notion 자동 발행
- 부분 재생성, 공동 편집, 다중 사용자 권한
- 여러 영상, PDF, PPTX, DOCX, LMS 연동
- 실시간 진행률과 실패 지점부터 재개

제외 기능은 필요가 검증될 때 순서대로 추가한다. 특히 자막 없는 영상은 “지원하지 않는 영상”으로 명확히 안내한다.

## 6. Firebase 전환 설계

### MVP에서 Firebase의 역할

| Firebase 구성 | 역할 |
| --- | --- |
| Firebase Hosting | 웹 화면 배포 |
| Cloud Functions for Firebase | 자막 수집, Wikipedia 호출, LLM 호출을 수행하는 백엔드 함수 |
| Cloud Firestore | 작업 옵션, 상태, 결과 Markdown, 출처, 오류 저장 |
| Firebase App Check | 공개 배포 시 임의의 백엔드 호출 남용 완화 |
| Firebase Authentication | 다중 사용자가 필요해지는 시점에 추가하며 첫 내부 MVP에서는 선택 |

### ChromaDB를 어떻게 바꾸는가

MVP에서는 ChromaDB를 Firestore 벡터 검색으로 즉시 치환하지 않는다. 입력 범위를 30분 이하 영상과 Wikipedia 1~2개로 제한하고, 정제·요약한 문맥을 한 번의 생성 요청에 직접 넣는다. 이 방식은 임베딩 생성, 청크 저장, 벡터 인덱스, 검색 평가 코드를 모두 제거한다.

자료가 길어져 검색 품질이나 입력 토큰 비용이 문제가 될 때 Firestore Vector Search를 2단계 기능으로 추가한다. Firestore는 벡터 값을 문서에 저장하고 KNN 검색을 할 수 있지만 임베딩 자체는 생성하지 않으므로 별도 임베딩 API와 벡터 인덱스 설정이 필요하다.

### 단순 아키텍처

```mermaid
flowchart LR
    U["웹 화면"] --> F["Cloud Function: generateLesson"]
    F --> Y["YouTube 자막"]
    F --> W["Wikipedia"]
    F --> L["LLM API"]
    F <--> D["Cloud Firestore"]
    U <--> D
```

별도 FastAPI 서버, ChromaDB, SQLite/PostgreSQL, Redis, LangGraph는 사용하지 않는다.

## 7. 최소 데이터 모델

Firestore에는 `jobs` 컬렉션 하나만 둔다.

```text
jobs/{jobId}
  youtubeUrl: string
  videoId: string
  audienceLevel: "beginner" | "intermediate"
  durationMinutes: 30 | 60 | 90
  status: "queued" | "processing" | "completed" | "failed"
  lessonMarkdown: string | null
  sources: [{ title, url, type }]
  errorCode: string | null
  errorMessage: string | null
  createdAt: timestamp
  updatedAt: timestamp
```

자막 원문은 기본적으로 Firestore에 저장하지 않는다. 함수 실행 중에만 사용하고 결과에는 출처와 생성된 초안만 남겨 저작권·저장 비용·문서 크기 문제를 줄인다.

## 8. 생성 파이프라인

1. URL에서 영상 ID를 추출한다.
2. Firestore에 `queued` 작업을 만든다.
3. 백엔드 함수가 상태를 `processing`으로 바꾼다.
4. 한국어, 영어 순으로 자막을 요청한다.
5. 자막을 정리하고 최대 입력 길이에 맞춰 자르거나 구간별 요약한다.
6. LLM에서 주제와 Wikipedia 검색어를 구조화해 받는다.
7. Wikipedia 문서 1~2개의 요약/관련 절을 가져온다.
8. 고정 템플릿과 수집 문맥으로 강의자료를 한 번 생성한다.
9. 필수 항목 존재 여부만 코드로 검사한다.
10. 결과와 출처를 Firestore에 저장하고 `completed`로 바꾼다.

재검색이나 자동 자기평가는 하지 않는다. 실패 시 최대 1회만 재시도하고 그래도 실패하면 원인을 표시한다.

## 9. 입력과 출력

### 입력 필드

| 항목 | 값 |
| --- | --- |
| YouTube URL | 필수 |
| 학습자 수준 | 초급 / 중급 |
| 수업 시간 | 30분 / 60분 / 90분 |

제목, 언어, 강의 유형, 퀴즈 수는 입력받지 않고 기본 규칙으로 자동 결정한다.

### 출력 템플릿

```markdown
# 강의 제목

## 수업 정보
- 대상:
- 예상 시간:
- 선수 지식:

## 학습 목표
1.
2.
3.

## 핵심 개념
### 개념 1
설명과 간단한 예시

## 수업 진행안
- 도입
- 설명
- 적용
- 정리

## 확인 퀴즈
1. 질문
   - 정답:
   - 해설:

## 핵심 요약
-

## 출처
- YouTube:
- Wikipedia:
```

출처는 우선 문서 단위로 표시한다. 문장별 인용 연결은 후속 기능으로 둔다.

## 10. 화면 구성

단일 페이지면 충분하다.

1. 상단: URL, 학습자 수준, 수업 시간, 생성 버튼
2. 중단: `대기 → 자료 수집 → 생성 → 완료` 상태 문구
3. 하단: Markdown 미리보기, 복사, 다운로드, 다시 생성 버튼
4. 오류 시: 짧은 원인과 재시도 버튼

결과 직접 편집기는 MVP에서 제외한다. 사용자는 Markdown을 내려받아 원하는 편집기에서 수정한다.

## 11. 오류 정책

| 상황 | 동작 |
| --- | --- |
| URL 형식 오류 | 생성 전에 즉시 안내 |
| 비공개·삭제 영상 | 처리 중단 및 접근 불가 안내 |
| 한국어·영어 자막 모두 없음 | 현재 MVP 미지원 안내 |
| Wikipedia 결과 없음 | 영상 자막만으로 생성하고 경고 표시 |
| LLM 오류 또는 형식 누락 | 1회 재시도 후 실패 저장 |
| 처리 시간 초과 | 실패 상태와 재시도 버튼 표시 |

## 12. 보안·비용 원칙

- LLM 키와 외부 API 키는 클라이언트에 넣지 않고 서버 측 비밀로 관리한다.
- Cloud Function만 외부 API를 호출한다.
- URL은 YouTube 허용 도메인과 영상 ID 형식을 검사한다.
- 입력 영상 길이를 30분으로 제한한다.
- 작업별 최대 입력 문자 수와 최대 출력 토큰을 고정한다.
- 원본 자막은 로그와 Firestore에 남기지 않는다.
- 공개 서비스 전환 시 Authentication, App Check, 사용자별 보안 규칙, 사용량 제한을 추가한다.

## 13. 커스터마이징 방법

커스터마이징은 코드 여러 곳을 고치지 않도록 `app_config` 문서와 프롬프트 템플릿으로 분리한다.

### 설정 구조 예시

```json
{
  "brandName": "강의자료 뚝딱이",
  "defaultLanguage": "ko",
  "maxVideoMinutes": 30,
  "audienceOptions": ["beginner", "intermediate"],
  "durationOptions": [30, 60, 90],
  "wikipediaDocumentLimit": 2,
  "quizCount": 3,
  "includePractice": false,
  "tone": "쉽고 간결한 강사 말투",
  "lessonTemplateVersion": "basic-v1"
}
```

### 가장 쉬운 변경

| 바꾸고 싶은 것 | 수정 위치 | 예시 |
| --- | --- | --- |
| 퀴즈 수 | `quizCount` | 3 → 5 |
| 실습 포함 | `includePractice` | false → true |
| 문체 | `tone` | 초급 친화적 / 대학 강의식 |
| 영상 길이 제한 | `maxVideoMinutes` | 30 → 60 |
| Wikipedia 수 | `wikipediaDocumentLimit` | 2 → 3 |
| 결과 구조 | 프롬프트의 출력 템플릿 | 토론 질문, 과제 섹션 추가 |
| 화면 이름·문구 | 프런트엔드 상수 | 서비스명, 버튼 문구 변경 |

### 강의 분야별 프리셋

분야별로 전체 코드를 복제하지 않고 프롬프트 프리셋만 둔다.

```text
presets/
  general.md       # 일반 이론 강의
  coding.md        # 코드 예제와 실습 중심
  humanities.md    # 토론 질문과 관점 비교 중심
```

- `general`: 핵심 개념, 예시, 퀴즈를 균형 있게 생성한다.
- `coding`: 실행 가능한 짧은 코드, 흔한 오류, 실습 단계를 추가한다.
- `humanities`: 쟁점, 서로 다른 관점, 토론 질문을 추가한다.

첫 MVP에는 `general` 하나만 제공하고 실제 사용자 요구가 확인된 뒤 프리셋을 추가한다.

### 커스터마이징 안전 규칙

1. 출력 섹션을 바꿀 때 검증 규칙도 함께 바꾼다.
2. 프롬프트에는 “주어진 자료에 없는 사실을 단정하지 말 것”을 유지한다.
3. 최대 길이와 호출 횟수 제한은 설정에서 제거하지 않는다.
4. 프롬프트 버전을 결과에 저장해 결과 차이를 추적한다.
5. 설정 변경 전후에 동일한 테스트 영상 3개로 품질을 비교한다.

## 14. Firebase Vector Search 추가 시점

아래 중 하나가 반복되면 다음 버전에서 도입한다.

- 30분을 넘는 영상이나 여러 자료를 함께 처리해야 한다.
- 전체 문맥이 LLM 입력 제한을 자주 넘는다.
- 요약 과정에서 필요한 세부 정보가 자주 빠진다.
- 같은 자료를 여러 강의안에서 재사용해야 한다.

그때 `jobs/{jobId}/chunks/{chunkId}` 또는 별도 `chunks` 컬렉션에 본문, 출처, 임베딩을 저장하고 Firestore KNN 검색을 사용한다. 임베딩 차원에 맞는 벡터 인덱스를 만들고, `jobId` 또는 사용자 ID로 사전 필터링한다. 이 변경은 MVP의 데이터 수집·생성 화면을 유지한 채 내부 검색 단계만 확장할 수 있다.

## 15. 단계별 출시 계획

### 1단계 — 핵심 검증

- 단일 웹 화면
- 자막 있는 영상 1개
- Wikipedia 1~2개
- 한 번의 강의안 생성
- Firestore 상태·결과 저장
- Markdown 복사·다운로드

### 2단계 — 사용성 개선

- Firebase Authentication
- 결과 이력 목록
- 템플릿 프리셋과 설정 화면
- 결과 편집과 섹션 단위 재생성
- Notion 발행

### 3단계 — 대용량·검색 품질

- Firestore Vector Search
- 여러 영상·문서 입력
- 문장 또는 섹션별 근거 연결
- Task Queue 기반 긴 작업 재시도
- 자막 없는 영상 전사

## 16. MVP 완료 정의

- [ ] 자막이 있는 공개 YouTube URL을 검증하고 처리한다.
- [ ] 한국어 우선, 영어 차선으로 자막을 가져온다.
- [ ] Wikipedia 보충 자료를 최대 2개 사용한다.
- [ ] 고정 템플릿의 한국어 강의자료가 생성된다.
- [ ] 영상 및 Wikipedia 출처 링크가 표시된다.
- [ ] 작업 상태와 결과가 Firestore에 저장된다.
- [ ] 사용자가 결과를 복사하거나 Markdown으로 내려받는다.
- [ ] 자막 없음과 외부 API 실패를 이해 가능한 문구로 안내한다.
- [ ] API 키와 자막 원문이 클라이언트·로그·Firestore에 노출되지 않는다.
- [ ] 테스트 영상 10개로 성공 기준을 평가한다.

## 17. 최종 권고

첫 버전의 검증 대상은 Agent 기술이나 벡터 검색이 아니라 생성 결과의 교육적 유용성이다. 따라서 Firebase를 Hosting, Cloud Functions, Firestore의 세 요소로만 사용하고 자막 없는 영상, Notion, LangGraph, 벡터 검색은 미룬다. 사용자 반응에서 “긴 자료 검색”이 실제 문제로 드러날 때 ChromaDB 대신 Firestore Vector Search를 추가하는 것이 가장 낮은 비용의 확장 경로다.

## 18. 참고 자료

- [Cloud Firestore Vector Search](https://firebase.google.com/docs/firestore/vector-search)
- [Cloud Functions for Firebase](https://firebase.google.com/docs/functions)
- [Firebase Task Queue Functions](https://firebase.google.com/docs/functions/task-functions)

