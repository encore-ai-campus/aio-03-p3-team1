# 지역 후보 데이터

- legal_regions.csv는 국토교통부 전국 법정동의 2026-06-30 공개 자료 사본입니다. 원본 항목과 생성일을 보존합니다.
  - 공공데이터포털 https://www.data.go.kr/data/15063424/fileData.do
  - 내려받은 사본 https://github.com/iubns/korea-administrative-district/blob/main/korea-legal-dong-codes-20260630.csv
- 시·도, 시·군·구, 읍·면·동을 색인하며 리 단위는 제외합니다. 별도 API 키나 런타임 외부 조회가 필요하지 않습니다.
- region_aliases.json은 통칭을 연결합니다. source에 근거를 기록하고, 대상 주소가 법정동 자료에 존재하는지 로딩할 때 검증합니다.
- 부산 송도는 서구청 관광 자료에서 확인한 암남동으로 연결합니다. 인천과 포항의 송도동은 법정동 원본에서 검색됩니다.
- 자료에 없는 지역이나 여러 후보가 남는 입력은 사용자에게 확인합니다. 행정구역 변경 시 CSV를 갱신하고 후보 테스트를 실행합니다.
