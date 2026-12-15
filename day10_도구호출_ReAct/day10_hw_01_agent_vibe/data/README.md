# 데이터

이 폴더의 파일은 고치지 않고 읽기만 합니다. 위키백과는 파일 없이 한국어 위키백과 API(https://ko.wikipedia.org/w/api.php)로 찾습니다.

## my_postings.json

수업용 예시 공고 3건입니다. 6일차 노트북 03 결과와 같은 형식이고, 실제 공고가 아닙니다. 파일에는 공고 번호가 없습니다.

| 필드 | 값 |
|---|---|
| `role` | 직무 이름 |
| `career_level` | 경력 구분(신입, 경력, 무관) |
| `required` | 필수 조건 목록 |
| `preferred` | 우대 조건 목록 |
| `tech_stack` | 기술 스택 목록 |
| `deadline` | 마감일 "YYYY-MM-DD", 정해지지 않았으면 null |

## sample_disclosures.json

카카오가 제출한 공시의 제목과 날짜 6건입니다. 출처는 금융감독원 전자공시시스템(DART)이고, 2026-12-03 에 모았습니다.

| 필드 | 값 |
|---|---|
| `company` | 기업 이름 |
| `date` | 공시 날짜 "YYYY-MM-DD" |
| `title` | 공시 제목 |
