# Day11 서울 건강 데이터 — 다시 만드는 법

## 다시 만들기 (과정 폴더 맨 위에서)
```bash
bash scripts/fetch_all.sh TbPharmacyOperateInfo     # 약국 운영시간 원본 → data/raw/seoul
bash scripts/fetch_all.sh TbHospitalInfo            # 병의원 정보 원본
bash scripts/air_snapshot.sh                        # 실시간 대기질 스냅샷
uv run python -m hc.seoul --day 7 --time 2100       # 일요일 21시 기준 Tableau용 CSV
uv run pytest tests/test_seoul.py                   # 영업시간 규칙 테스트
uv run streamlit run app/health_now.py              # 지금 우리 동네 건강 알리미
uv run streamlit run app/health_now_plus.py         # 오늘 산책 추천
```

## 서비스 두 개
| 파일 | 무엇 | 쓰는 API |
| --- | --- | --- |
| `app/health_now.py` | ① 지금 공기 ② 문 연 약국 ③ 응급실 ④ 약국 근처 따릉이 ⑤ 가볼 곳 혼잡도 ⑥ 응급실 사각지대 | RealtimeCityAir · TbPharmacyOperateInfo · TbHospitalInfo · bikeList · citydata |
| `app/health_now_plus.py` | 공원·한강공원 20곳 중 지금 산책하기 좋은 곳 순위(혼잡·공기·날씨·따릉이·거리 점수) | citydata · TbPharmacyOperateInfo |

기획과 한계는 [service.md](service.md)에 있습니다.

## 준비
- 키: `.env`의 `SEOUL_KEY` (서울 열린데이터광장 일반 인증키). `.env`는 `.gitignore`에 있어서 올라가지 않습니다
- 원본(`data/raw/`, `data/interim/`)과 생성 파일(`exports/tableau/day11_*.csv`)은 위 명령으로 다시 만들 수 있으므로 커밋하지 않습니다
- Tableau Public: (6교시 대시보드 주소를 여기에 붙이기)

## 오늘 친 명령
[commands.md](commands.md) — `history`에서 curl·jq·sort·uniq·for 줄을 모은 것(키는 `$SEOUL_KEY` 변수로만 남아 있음)
