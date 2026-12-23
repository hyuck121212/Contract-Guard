# 데이터 조사 및 수집

초기 후보 링크 조사일 2026-12-23. 수집 완료가 아니라 확인할 후보. 실제 다운로드 시 최신 버전, 이용약관, 접근 권한, 재배포·모델학습·가중치 공개 허용 여부를 별도로 확인한다.

## 공식 계약/법령 및 소비자 자료
| 후보 | 링크 | 활용 |
|---|---|---|
| 법무부 주택임대차표준계약서 | https://moj.go.kr/moj/314/subview.do | 표준 계약 구조, 원본 게시용/사용용 및 확인사항 |
| 법무부 2023년 10월 양식 게시물 | https://www.moj.go.kr/bbs/moj/118/575868/artclView.do | 버전 확인 후보, 최신 양식이 있는지 별도 조사. 게시물 공공누리 1유형 표기, 첨부물 조건 다시 확인 |
| 국가법령정보센터 | https://www.law.go.kr/ | 민법, 주택임대차보호법, 근로기준법·최저임금법, 약관규제법, 전자상거래 등 유형별 적용 조건과 시행일 |
| 법령 공동활용 API | https://www.law.go.kr/LSO/main.do | 정식 API, 접근 및 인증 요건 확인 |
| 고용노동부 | https://www.moel.go.kr/ | 유형별 최신 표준근로계약서·노동 안내를 사이트에서 직접 찾아 검증 |
| 최저임금위원회 | https://www.minimumwage.go.kr/ | 공식 연도별 기준 및 적용 안내; 법적 적용 조건은 별도 확인 |
| 공정거래위원회 | https://www.ftc.go.kr/ | 거래 분야별 표준약관, 계약서, 소비자 공식 안내 조사 |
| 한국소비자원 | https://www.kca.go.kr/odr/cm/in/rsltnCrtral.do | 소비자분쟁해결기준, 분쟁조정 사례(법적 결론 라벨 아님) |
| 생활법령정보 | https://www.easylaw.go.kr/ | 쉬운 설명 및 공식 근거 후보 |
| HUG 전세사기예방센터 | https://khug.or.kr/jeonse/web/s01/s010102.jsp | 외부 검증 체크 항목과 안심전세 공식 서비스 안내 |
| 실거래가 공개시스템 | https://rt.molit.go.kr/ | 비교 거래 자료 |
| 아파트 전월세 API | https://www.data.go.kr/data/15126474/openapi.do | 지역/기간 단위 거래 자료 (정식 인증키 필요 가능) |
| 아파트 매매 API | https://www.data.go.kr/data/15126469/openapi.do | 거래 금액의 참고 분포 |
| 실거래가 파일 안내 | https://www.data.go.kr/data/3050988/fileData.do | 키 없이 제공되는 범위의 다운로드 자료 후보 |
| 인터넷 등기소/정부24 | https://www.iros.go.kr/ / https://www.gov.kr/ | 사용자 직접 확인·발급용 링크; 개인정보·유료 조회 등을 자동화하지 않음 |

용역·프리랜서·서비스 계약은 정부부처/공정위/공공기관에서 공식 유형별 표준계약서 추가 조사. 금융 관련 계약은 금융감독원 https://www.fss.or.kr/ 등 공적 안내만, 대출 추천/금융 자문 없음. 사례는 신고나 분쟁과 판결을 구분하고 사실관계에서 사기/위법 라벨을 임의 생성하지 않는다. 국가별 법령을 혼합하지 않는다.

## OCR·문서 이해 연구
| 후보 | 링크 | 용도 |
|---|---|---|
| AI Hub 한국어 문자 OCR 데이터 | https://aihub.or.kr/aihubdata/data/view.do?aihubDataSe=data&dataSetSn=91&topMenu=103 | 한글 인쇄체/손글씨 OCR 후보. 접근 권한과 다운로드·가중치 배포 요건 확인. 계약서 전문 라벨이라고 간주하지 않음 |
| PaddleOCR | https://github.com/PaddlePaddle/PaddleOCR | 한국어 인식 모델을 포함한 후보. 버전·모델카드·라이선스·CPU/GPU 의존성 확인 |
| Tesseract | https://github.com/tesseract-ocr/tessdata | kor 언어팩 기준 비교 |
| EasyOCR | https://github.com/JaidedAI/EasyOCR | 한국어 지원 및 최신 버전 확인 후 비교 |
| CUAD | https://www.atticusprojectai.org/cuad/ | 510개 영문 상업계약, 41개 조항 유형의 전문가 라벨 데이터. 별도 영어 조항 추출 실험 후보이며 한국 법률 또는 사기 라벨이 아님 |
| LayoutLMv3 | https://huggingface.co/microsoft/layoutlmv3-base | 레이아웃 모델 후보. 실제 지원 언어, 가중치 및 라이선스 확인 후 선택 |
| 기타 한국어 NER/문서 AI | https://huggingface.co/models | 모델카드 및 출처 검증. 임의 원격 코드 실행 금지, 검증된 아티팩트와 safetensors 우선 |

## 데이터셋 설계
A. OCR: 인쇄/손글씨 줄 이미지와 정답, 문서 사진과 영역 bbox, 실제 허용 데이터. B. 레이아웃/항목: 공식 허용 양식 또는 자체 가상 양식을 구조화해 문서 유형, 필드 값·정규화값·페이지/bbox를 라벨링. C. 조항: 유형, 항목, 원문 범위, 조건, 출처, 법령 적용일, 전문가/비전문가 라벨 구분. D. 위험 검토: 확인 필요/판독 불가/해당 없음/추가 자료 필요/내용 일치 등 검토 상태; 사기 라벨 사용 금지(공식 확정 사례로 별도 연구 시에도 사실 범위만). E. 실제 인쇄해 촬영한 비개인 합성 문서 홀드아웃.

합성 데이터는 다양한 글꼴(라이선스 확인), 길이, 표/열, 숫자/한글 혼용, 페이지 전환, 회전, 그림자, 노이즈, 구김, 원근, 압축 등 실촬영 조건을 모사. 원본 근거 없는 법률 문구나 실제 사람 이름·계좌·주민번호·도장·서명을 넣지 않는다. 양식에는 큰 '연습용/가상 문서' 표시, 실제 계약 용도로 재사용 못하도록 한다. 위험 조항 테스트는 계약 검토 교육용 추상 사례로 구성한다. 원본 문서의 워터마크를 제거하지 않는다. 워터마크가 정답을 누설하지 않도록 모든 합성 클래스에 동일하게 적용한다.

## 수집 프로세스
공식 기관/공개 리포지토리에서 후보 추가 검색 → 개별 라이선스 및 최신 문서 확인 → 접근 가능 자료 실제 수집 → 포맷/헤더·손상·해시 검사 → 민감정보 제거 또는 사용 제외 → 원본 ID 매핑 → 정제/라벨 → 템플릿/문서 패밀리 기준 split → 통계·누수 검사.
source manifest: id, title, provider, origin_url, retrieved_at, published_at, effective_from, effective_to, jurisdiction, version, license, train_allowed, redistribute_allowed, weights_allowed, access, sha256, counts, notes. 불명은 false/unknown. 다운로드·로그인/수집 차단 우회 금지. 인증키/승인 필요시 대기하지 말고 다른 합법적 공개 자료로 진행. 데이터 없는 경우 합성으로 시작하되 실제 계약 성능이라고 하지 않는다.
공식 법령/자료 갱신은 날짜와 버전 유지. 오래된 법령을 현행으로 표시하지 말고 계약일에 따른 적용 범위를 확인. 기준이 불명확하면 관련 원문만 표시하고 판단 유보. 원본 사용자 문서와 공적 자료 수집을 완전히 분리한다.
