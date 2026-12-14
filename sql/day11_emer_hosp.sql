-- 종합병원 중 응급실을 함께 운영하는 병원이 있는 구: 구별 종합병원 수, 그중 응급실 운영 수, 병원 이름
-- 실행(프로젝트 루트에서):  uv run python -m hc.sql sql/day11_emer_hosp.sql
WITH h AS (
  SELECT unnest(TbHospitalInfo.row, recursive := true)
  FROM read_json_auto('data/raw/seoul/TbHospitalInfo/*/page_*.json')
)
SELECT split_part(DUTYADDR, ' ', 2)                                        AS 구,
       count(DISTINCT HPID)                                                AS 종합병원,
       count(DISTINCT HPID) FILTER (WHERE DUTYERYN = '1')                  AS 응급실운영,
       string_agg(DISTINCT DUTYNAME, ', ' ORDER BY DUTYNAME)
         FILTER (WHERE DUTYERYN = '1')                                     AS 병원명
FROM h
WHERE DUTYDIVNAM = '종합병원'
GROUP BY 구
HAVING count(*) FILTER (WHERE DUTYERYN = '1') > 0                         -- 응급실 운영 종합병원이 있는 구만
ORDER BY 응급실운영 DESC, 구;
