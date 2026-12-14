-- 병의원 원본 JSON에 바로 질문: 구별 병의원 수, 응급실 운영 병원 수
WITH h AS (
  SELECT unnest(TbHospitalInfo.row, recursive := true)
  FROM read_json_auto('data/raw/seoul/TbHospitalInfo/*/page_*.json')
)
SELECT split_part(DUTYADDR, ' ', 2)               AS 구,
       count(*)                                   AS 병의원,
       count(*) FILTER (WHERE DUTYERYN = '1')     AS 응급실운영,
       count(*) FILTER (WHERE DUTYDIVNAM = '종합병원') AS 종합병원
FROM h
GROUP BY 구
ORDER BY 응급실운영 DESC
LIMIT 10;