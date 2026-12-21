# sesac-healthcare — 서울헬스데이터랩 수습 분석가 작업 저장소

SeSAC 헬스케어 데이터 분석 과정의 일자별 실습을 한 저장소에 모았다. 보건소·구청에 넘길 표와 화면을 만들고, 같은 결과를 다시 만들 수 있도록 함수·테스트·재현 스크립트를 함께 남긴다.

## 문제
보건소 담당자와 다음 분석가가 다음 세 가지를 바로 알 수 있어야 한다.
- 결과가 어떤 자료에서 어떤 규칙으로 나왔는가
- 그 숫자를 믿어도 되는가
- 같은 결과를 다시 만들 수 있는가

그래서 일자마다 '넘긴 것'(표·보고서·앱)과 '다시 만드는 법'(함수·테스트·스크립트)을 같이 둔다.

## 데이터
- **합성(가짜) 자료:** 방문검진, 병의원 현황, 진료 기록, 검사 결과 접수 파일이 해당한다. `days/dayNN/tools/make_*.py`로 만든 수업용 자료이며, 실제 환자 정보는 없다.
- **공개 통계:**
  - 건강보험심사평가원 「전국 병의원 및 약국 현황」(공공데이터포털 15051059)
  - 서울 열린데이터광장 API(약국·병의원·실시간 대기질·도시데이터)
  - 질병관리청 감염병포털 감염병 통계
  - 보건복지부 「병원 종사 의료인력 수(시도별)」(2023-12-31 기준, 공공데이터포털)
  - 이용 조건은 각 포털의 공공누리 표시를 따른다.
- **원자료 보관:** 원자료(`data/raw/`)와 API 키(`.env`)는 저장소에 올리지 않는다. 대신 원자료를 받는 스크립트(`scripts/`)와 데이터 카드(`docs/data_cards/`), 수집 기록(`docs/data_ledger.tsv`)을 올린다.

## 실행
~~~bash
uv sync
uv run pytest -q
~~~

Python 3.12 이상과 [uv](https://docs.astral.sh/uv/)가 필요하다. 모든 명령은 저장소 맨 위 폴더에서 실행한다.

API를 쓰는 스크립트와 앱은 `.env` 파일에 키가 있어야 한다.

~~~bash
# .env (저장소에 올리지 않음)
SEOUL_KEY=서울열린데이터광장_인증키
DATA_GO_KR_KEY=공공데이터포털_인증키
~~~

자주 쓰는 명령:

~~~bash
bash scripts/fetch_all.sh TbPharmacyOperateInfo          # 서울 API 원본 전체 받기 → data/raw/seoul
bash scripts/fetch_hira_file.sh                          # HIRA 병의원·약국 현황 파일 받기
uv run python -m hc.sql sql/day12_mri.sql                # SQL 파일 하나를 DuckDB로 실행
uv run python -m hc.quality --report data/synthetic/day14/inbox   # 접수 파일 품질 리포트
uv run python days/day16/tools/build_dashboard.py        # 감염병 대시보드(HTML)
uv run streamlit run app/health_now.py                   # 지금 우리 동네 건강 알리미
~~~

## 결과
`uv run pytest -q`를 실행하면 테스트 100개가 통과한다(`100 passed`).

일자별로 넘긴 것:

| 일자 | 주제 | 넘긴 것 |
|---|---|---|
| Day05 | 저장소 인수인계 | 저장소 점검기 `days/day05/tools/check_repo.sh` · README 점검기 `check_readme.sh` |
| Day07 | 방문검진 판정 | `src/hc/vitals.py`(혈압·BMI·공복혈당 분류) + 경계값 테스트 |
| Day08 | 우리 구는 전국 몇 위인가 | `src/hc/regions.py` · 시군구 229곳 10만 명당 의료자원 요약표 · 재현 스크립트 |
| Day09–10 | SQL·진료 기록 | `sql/day09/` · DuckDB 실행기 `src/hc/sql.py` |
| Day11 | 서울 열린데이터 API | `src/hc/seoul.py` · Tableau용 CSV · Streamlit 앱 `app/health_now.py`, `health_now_plus.py` |
| Day12 | HIRA 병의원·장비 | `src/hc/hira.py`, `specialists.py`, `charts.py` · `sql/day12_*.sql` · `app/hospital_finder.py`, `specialist_finder.py` |
| Day13 | 더러운 데이터 정제 | 정제 규칙 R01~R10 `docs/cleaning_rules.md` · `src/hc/clean.py` · 정제 전후 비교표 |
| Day14 | 접수 파일 품질 게이트 | `src/hc/quality.py` · `days/day14/tools/gate.sh` |
| Day16 | 감염병포털 실제 통계 | ILI·월별·지역별 정리(`notebooks/day16_kdca.ipynb`) · 데이터 카드 `docs/data_cards/kdca_infectious.md` · `reports/day16/kdca_dashboard.html` |

일자별 자세한 설명은 `days/dayNN/README.md`에 있다.

### 인사이트 대시보드 웹앱(`apps_script/`)
실습에서 모은 **실제 공개 통계만** 한 화면에 모은 Google Apps Script 웹앱이다. 합성 자료는 넣지 않는다.

| 주제 | 출처 | 데이터셋 |
|---|---|---|
| 서울 생활 건강(Day11) | 서울 열린데이터광장 API | 구별 약국·병의원·응급실, 실시간 대기질 |
| 의료기관·장비(Day12) | 건강보험심사평가원 | 구별 기관·일요일 진료·MRI, 연도별 개설 추이 |
| 의료인력 현황 | 보건복지부 | 2023 시도별 병원 종사 의료인력, 2015~2023 전국 추이 |
| 감염병 감시(Day16) | 질병관리청 감염병포털 | ILI 3개 절기, 월별 신고, 전년 대비 증감, 수두·성홍열·쯔쯔가무시증 시도별 발생률(2025) |

- 파일은 `appsscript.json` · `Code.gs` · `frontend.html` 3개다. 데이터 12개는 `Code.gs`의 `SEED`에 들어 있다.
- `setupData`를 실행하면 스프레드시트 `appsscripts_test`에 `hc_*` 시트 12개와 `hc__meta`가 생긴다. 대시보드는 이 시트를 읽는다.
- AI 인사이트는 Claude API(`claude-opus-5-5`)가 시트의 숫자만 근거로 만든다. API 키는 스크립트 속성 `ANTHROPIC_API_KEY`에 둔다.
- 배포: 편집기에서 `setupData`를 한 번 실행해 권한을 승인한 뒤 배포 > 웹 앱. 접근 권한은 기본값이 '나만'이다.

## 폴더 구조
~~~text
app/        Streamlit 앱
days/       일자별 실습: tools/(생성기·재현 스크립트), original/(받은 원본 코드), README
src/hc/     다시 쓰는 함수 모음(파이썬 패키지 hc)
tests/      src/hc 테스트(pytest)
sql/        DuckDB 질의
scripts/    원자료 수집 스크립트
notebooks/  수업 노트북
docs/       데이터 카드·사전·정제 규칙·수집 기록
reports/    넘긴 표·그림·대시보드
apps_script/ 실제 공개 통계 인사이트 대시보드(Apps Script 웹앱)
data/       synthetic/(합성) · processed/(정리본) · raw/(원본, 올리지 않음)
~~~

## 한계
- **테스트는 함수만 확인한다.** 노트북 결과, 앱 화면, API 응답은 자동으로 검사하지 않는다.
- **원자료가 저장소에 없다.** 새로 받은 저장소에서 Day11·12·16 결과를 다시 만들려면 먼저 원자료를 받아야 한다. 수집 스크립트를 쓰거나 포털에서 직접 내려받는다.
- **감염병 통계는 잠정치다.** 포털 최종 업데이트 2026-12-17 23:59 기준이다. 2026년 12월은 17일까지만 집계됐다. 자세한 내용은 데이터 카드에 있다.
- **합성 자료의 숫자는 실제 통계가 아니다.** 시군구 이름과 숫자도 가짜이므로 실제 정책 판단에 쓰면 안 된다. 그래서 인사이트 대시보드에는 넣지 않았다.
- **대시보드 숫자의 한계.** 지역별 감염병 원본은 머리글이 없어 시도 열 순서를 인구 역산으로 확인했다. 2026년 쯔쯔가무시증 지역 파일은 열 순서가 맞지 않아 쓰지 않았다. 의료인력은 인구로 나누지 않은 인원 수다.
- **점검기가 찾지 못하는 문제가 있다.** 나이 230 같은 불가능한 값이나 학습 데이터로 잰 정확도는 사람이 확인해야 한다.
