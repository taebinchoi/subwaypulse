# SubwayPulse

세계 7개 도시의 시간대별 지하철 혼잡도를 노선도 위의 빛과 흐름으로 옮긴 인터랙티브 데이터 시각화 (TouchDesigner, 2026)

![지구본에서 도시를 고르는 화면](images/still_globe.png)

- 도시: 서울, 도쿄, 타이베이, 멜버른, 런던, 파리, 뉴욕
- 기록 영상: [taebinchoi.com/portfolio](https://taebinchoi.com/portfolio#subwaypulse)

## 화면

| 서울, 18:30 | 네 도시, LOCAL | 네 도시, UTC |
|---|---|---|
| ![서울 노선도](images/still_seoul1.png) | ![같은 현지 시각으로 맞춘 네 도시](images/still_local4.png) | ![같은 순간의 네 도시](images/still_utc4.png) |

- **LOCAL**: 모든 도시를 같은 현지 시각으로 맞춰 하루의 리듬을 비교
- **UTC**: 지구 위 같은 순간에 각 도시가 보내는 시간을 비교
- 선이 굵고 밝을수록 혼잡한 구간
- 노선도는 0·45·90°로 단순화
- 혼잡도는 도시별로 정규화한 상대값, 도시 간 절대 비교는 불가

## 실행

1. [TouchDesigner](https://derivative.ca/download) 설치
2. 저장소 전체를 내려받아 `SubwayPulse.toe` 열기 (`data` 폴더와 같은 위치 유지)
3. `/project1/subway_pulse` 선택 후 F1로 전체 화면 보기

| 조작 | 동작 |
|---|---|
| 지구본 드래그 | 회전 |
| 도시 핀 클릭 | 선택·해제 (최대 4개) |
| ENTER / GLOBE | 노선도 보기 / 지구본으로 돌아가기 |
| LOCAL / UTC | 시간 기준 전환 |
| 시간 막대, 재생 버튼 | 시각 이동, 재생·정지 |

글꼴이 다르게 보일 경우 Textport에서 네트워크 재생성

```python
SP_DIR = '저장소 폴더 경로'; exec(open(SP_DIR + '/build_globe.py', encoding='utf-8').read())
```

## 구성

| 파일 | 내용 |
|---|---|
| `SubwayPulse.toe` | TouchDesigner 프로젝트 |
| `build_globe.py` | 네트워크 전체를 생성하는 Python 스크립트 |
| `data/cities.csv` | 도시 위치, 시차, 데이터 출처, 시간대별 평균 |
| `data/stations.csv` | 역 1,784개의 좌표와 시간대별 값 |
| `data/segments.csv` | 노선 구간 3,142개의 좌표, 노선 색, 시간대별 값 |
| `data/globe.csv` | 지구본 해안선과 격자 |
| `data/raw/` | 정리 전 집계 자료 (런던, 멜버른, 뉴욕, 파리, 타이베이) |
| `fonts/` | Bebas Neue, Pretendard |

## 데이터 출처

| 도시 | 자료 | 기준 |
|---|---|---|
| 서울 | 서울교통공사 지하철혼잡도정보, 2022년 4분기~2026년 2분기 | 열차 혼잡도 |
| 도쿄 | 도쿄메트로 Metro CrowdNavi, 2026년 11월 | 열차 혼잡 단계 |
| 타이베이 | 타이베이 메트로 역별 시간대별 이용량, 2026년 9월 | 역 진출입 인원 |
| 멜버른 | Transport Victoria Train Service Passenger Counts, 2024–25 | 열차 평균 탑승 인원 |
| 런던 | TfL Crowding API, 역별 이용량 | 역 진출입 인원 (추정) |
| 파리 | Île-de-France Mobilités 검표 자료, 2026년 2분기 | 역 진입 인원 |
| 뉴욕 | MTA Subway Hourly Ridership, 2025년 10월 | 역 진입 인원 |

- 모두 평일 기준, 도시마다 측정 기준이 다름
- 도쿄 도에이 4개 노선은 데이터 없음
- 자료의 권리는 각 제공 기관에 있음

## 글꼴 라이선스

Bebas Neue, Pretendard: SIL Open Font License (`fonts` 폴더의 라이선스 파일 참고)
