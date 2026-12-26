# 출시 점검 결과

`SAFETY_AND_TESTS.md`의 항목별 결과다. 2026-12-24에 로컬에서 확인했고, 확인할 문구 모델을 바꾼 2026-12-25와 2026-12-27에 자동 시험과 성능 평가를 다시 돌렸다. 자동 시험은 `python -m pytest tests`로 다시 돌릴 수 있다.

| 항목 | 결과 | 근거 |
|---|---|---|
| 발표 자료 분석 | 자료 없음 | `reference/`가 비어 있어 원래 프로젝트의 내용과 역할을 적지 않았다 |
| 유형 선택, 자동 분류, 수동 변경, 여러 문서 | 통과 | `test_samples.py` 8종, `test_edit_reruns_rules`, `test_multi_page_order_and_missing` |
| 사진, PNG, 여러 쪽 PDF, 글자 PDF, 스캔 PDF | 통과 | `test_text_pdf`, `test_photo_ocr_and_rotation`, `test_hidden_text_layer_is_not_trusted` |
| 암호 PDF, 잘못된 파일, 회전, 빈 쪽 | 통과 | `test_encrypted_pdf`, `test_bad_files`, `test_unreadable_page_is_not_reported_as_reviewed` |
| 원문 위치 연결, 수정 후 재검사 | 통과 | `test_edit_reruns_rules`, `test_type_and_fields`의 위치 확인 |
| 유리한 문구를 위험하다고 표시하지 않음 | 일부 남음 | `test_protective_clauses_are_not_flagged`, `test_rules_read_direction` 통과. 따로 만든 점검 문장에서는 48개 중 5개를 여전히 잘못 표시한다 |
| 처음 보는 자료에서의 성능 | 일부 남음 | `docs/results/court_clauses.json`, `press_clauses.json`, `real_clauses.json`, `real_images.json`, `fresh_docs.json`. 근로 위험 조항 22개 중 19개, 임대차 20개 중 14개, 시정된 약관 86개 중 62개, 결정문 46개 중 40개를 표시한다. 새 계약서의 항목 F1은 86.7%다. 고친 문장 360개 중 24개, 공식 양식의 5.1%에 헛표시가 붙는다 |
| 숫자 오독 알림 | 통과 | `test_digit_cross_check`, `docs/results/ocr/crosscheck.json` |
| 금액·날짜 정규화, 단위, 내부 모순 | 통과 | `test_normalize.py`, `test_sum_and_dates` |
| 공식 근거의 출처·시행일, 다른 유형 기준이 섞이지 않음 | 통과 | `test_every_citation_exists_in_db`, `test_no_future_or_repealed_law`, `test_type_specific_rules_do_not_leak` |
| 최저임금은 계약 연도 기준 적용 | 통과 | `test_minimum_wage_uses_contract_year` |
| 문서로 알 수 없는 항목 구분, 공식 링크 | 통과 | "직접 확인" 목록. 링크는 기관별 최대 4개씩 26개를 열어 모두 200 응답 |
| 자료 이용 조건, 수량, 해시, 분할 겹침 | 확인 | `docs/DATA.md`, `docs/results/splits.json` |
| 기준 OCR과 자체 학습 비교 | 실행 | `docs/results/ocr/` |
| 문서 유형·필드·조항 모델 비교와 앱 연결 | 실행 | `docs/results/nlp/`, `docs/results/runtime_*.json` |
| 답변의 원문 인용, 근거 없는 질문 보류, 프롬프트 인젝션 | 통과 | `test_ask`, `test_ask_marks_searched_laws`, `test_prompt_injection_in_document` |
| 버전 비교, 체크리스트, 개인정보 가리기, 삭제, 보고서 | 통과 | `test_compare`, `test_report_masks_by_default`, `test_page_pii_boxes`, `test_delete_and_ttl` |
| 큰 파일, 시간 한도, 파일 이름, 경로, 접근 출처 | 통과 | `test_limits`, `test_read_time_limit`, `test_filename_is_plain_text`, `test_host_and_origin` |
| 화면 360·390·768·1280, 키보드, 대비 | 통과 | 6개 화면을 네 폭에서 열어 가로 넘침 0건, 대비 4.5 미만 0건, 이름 없는 버튼 0개. Tab 이동과 Esc 닫기 확인 |
| 새 폴더에서 설치와 실행 | 통과 | 저장소를 복제해 `setup.ps1`(1분 28초), 시험 66건, `run.ps1`, 가상 계약서 분석까지 확인했다. 모델을 바꾼 뒤에는 새로 복제한 폴더에서 시험 84건을 다시 통과했다. 공개한 저장소를 내려받아 캐시 없이 설치(3분 17초), 시험 84건, 가상 계약서 8건 분석, 파일 올리기, 질문, 비교, 보고서, 저장과 삭제도 확인했다. 같은 컴퓨터에서 했으므로 다른 컴퓨터의 결과는 확인하지 못했다 |
| 정적 체험판과 실제 실행 구분 | 통과 | 체험판 상단에 상시 안내. 하위 경로에서 외부 요청 0건 |

## 확인하지 못한 것

| 항목 | 상태 | 이유 |
|---|---|---|
| 실제로 인쇄해 휴대전화로 찍은 문서 평가 | NOT_RUN | 동의받은 실물 자료가 없다. 촬영 조건은 합성이다 |
| 변호사·노무사 검수 | NOT_RUN | 검수를 받지 않았다 |
| 화면 낭독기 실사용 | NOT_RUN | 역할과 이름만 자동으로 점검했다 |
| 실제 사용자 시험 | NOT_RUN | 진행하지 않았다 |
| 분석 프로세스 격리 | 미구현 | 파일 형식·크기·쪽수·화소·시간은 제한하지만 별도 샌드박스 프로세스에서 돌리지는 않는다 |
