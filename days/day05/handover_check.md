# 저장소 인수인계 점검 결과

- 점검 폴더: sample_repo
- 파일 수: 11개

## 1. 다시 실행할 수 있나

| 점검 | 결과 | 찾은 곳 |
|---|---|---|
| README에 실행 명령 | ⚠️ 명령 없음 | README.md |
| README에 데이터 출처 칸 | ⚠️ 없음 | README.md |
| 내 PC에만 있는 경로(C드라이브 사용자 폴더) | ⚠️ 3건 | ./notebooks/analysis_final.ipynb ./src/preprocess.py  |
| 버전 없는 패키지 | ⚠️ 3건 | requirements.txt |
| 이름에 final이 들어간 파일 | 2개 | ./notebooks/analysis_final.ipynb ./notebooks/analysis_final_FINAL.ipynb  |

## 2. 숫자가 맞나

| 문서에 적힌 퍼센트 | 파일 |
|---|---|
| 95% | ./docs/meeting_2026-11-18.md:4 |
| 95% | ./notebooks/analysis_final.ipynb:1 |
| 91% | ./notebooks/analysis_final_FINAL.ipynb:1 |
| 95% | ./README.md:3 |
| 95% | ./results.txt:3 |

## 3. 데이터 상태 (CSV마다)

| 파일 | 행 수 | 같은 ID 중복 | 빈칸 있는 행 | 날짜에 / |
|---|---|---|---|---|
| ./data/processed/vitals_clean.csv | 34 | P024  | 1 | 4 |
| ./data/raw/vitals_2026-11.csv | 40 | P013 P024  | 3 | 4 |

## 4. 밖으로 나가면 안 되는 것

| 점검 | 결과 | 찾은 곳 |
|---|---|---|
| 키·비밀번호 | ⚠️ 2건 | ./.env  |
| 전화번호 모양 | ⚠️ 1건 | ./docs/meeting_2026-11-18.md  |
| .gitignore에 .env | ⚠️ 없음 | - |

## 5. 월요일 전에 먼저 고칠 것 (내가 고른 3가지)

| 순서 | 고칠 것 | 위 표의 어느 줄 때문에 | 오늘 몇 교시에 배우나 |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
| 3 | | | |

## 6. 팀장님께 한 줄

- "정확도 95%"는 (그대로 발표해도 된다 / 다시 재야 한다). 이유:
