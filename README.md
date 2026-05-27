# exhibit-reco

과거 전시(키워드/그룹/장르 기반)로 현재 전시를 추천하는 FastAPI 웹 앱.

## 데이터 준비

`data/` 폴더에 CSV/XLSX 파일들을 넣어주세요.

- 과거 전시 파일: 파일명에 `past` 또는 `과거`가 들어가면 자동 인식
- 현재 전시 파일: 파일명에 `current` 또는 `현재`가 들어가면 자동 인식
- 위 규칙에 안 맞으면, 앱 실행 후 `/admin/data` 화면에서 파일 분류를 조정할 수 있게 확장 가능하도록 구조만 잡아둔 상태입니다.

CSV/XLSX는 아래 컬럼 중 일부만 있어도 동작합니다.

- 전시 식별/제목: `title`, `name`, `exhibition`, `전시명`
- 키워드: `keywords`, `keyword`, `tags`, `분위기키워드`, `키워드`
- 그룹(선택): `group`, `cluster`, `그룹`, `group_id`

키워드/장르 값은 `a|b|c`, `a,b,c`, `a; b; c` 형태를 자동 파싱합니다.

추천 점수는 아래를 혼합해 계산합니다.

- TF-IDF 코사인 유사도
- `genres` 일치 여부(4대 장르)
- 그룹(`group`, `cluster`) 일치 여부
- 키워드 Jaccard 유사도

로컬 PC에서 파일 경로를 직접 지정하려면:

```powershell
$env:EXHIBIT_RECO_PAST_FILE="C:\Users\jungw\Desktop\최종_4대장르_과거전시.xlsx"
$env:EXHIBIT_RECO_CURRENT_FILE="C:\Users\jungw\Desktop\최종_4대장르_현재전시 (1).xlsx"
uvicorn app.main:app --reload
```

주의: 위 방식은 로컬 전용입니다. 인터넷 배포(Render 등)에서는 서버가 내 PC `Desktop` 파일을 읽을 수 없으니, `data/` 폴더에 데이터 파일을 포함해 배포해야 합니다.

## 실행

```bash
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

브라우저에서 `http://127.0.0.1:8000` 접속.

## API

- `GET /api/past` 과거 전시 목록
- `GET /api/recommend?past_id=...&k=10` 추천 결과

## 인터넷 배포 (Render)

1. 이 프로젝트를 GitHub 저장소에 올립니다.
2. `data/` 폴더에 배포에 사용할 `과거/현재` 파일(CSV/XLSX)을 넣고 커밋합니다.
3. Render에서 `New +` -> `Blueprint` 선택 후 GitHub 저장소를 연결합니다.
4. Render가 루트의 `render.yaml`을 읽어 자동 배포합니다.
5. 배포 완료 후 발급되는 `https://...onrender.com` URL을 공유하면 다른 사람도 접속 가능합니다.

