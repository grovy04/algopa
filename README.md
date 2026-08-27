# algopa

## 실행 환경 준비

Python 3.11 이상이 필요합니다. PowerShell에서 프로젝트 폴더로 이동한 후
가상환경을 만들고 의존성을 설치합니다.


프로젝트 루트의 `.env` 파일에 필요한 환경 변수를 설정합니다.

```dotenv
OPENAI_API_KEY=your-api-key
NOTION_TOKEN=your-notion-token
```

Notion 발행을 사용하려면 대상 상위 페이지의 `연결 추가` 메뉴에서 발급한
Notion 연결을 공유한 뒤, 화면의 `Notion 상위 페이지 ID`에 해당 페이지 ID를
입력합니다. 이 값을 비워 두면 강의교안만 생성하고 Notion에는 발행하지 않습니다.

## FastAPI 백엔드 실행

```powershell
conda activate ml_env
python -m uvicorn main_back:app --reload
```

서버가 시작되면 API 문서는 <http://localhost:8000/docs>에서 확인할 수
있습니다.

## Streamlit 프런트엔드 실행

새 PowerShell 터미널에서 다음 명령을 실행합니다.

```powershell
conda activate ml_env
python -m streamlit run main_front.py
```
