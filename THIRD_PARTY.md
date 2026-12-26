# 외부 자료와 라이선스

이 저장소에 함께 들어 있는 외부 결과물과 실행에 쓰는 주요 라이브러리다. 버전은 `requirements*.txt`와 `frontend/package-lock.json`에 고정했다.

## 저장소에 포함한 것

| 파일 | 출처 | 라이선스 | 바꾼 점 |
|---|---|---|---|
| `models/runtime/ch_PP-OCRv5_det_mobile.onnx` | PaddleOCR PP-OCRv5, RapidOCR의 ONNX 변환본 | Apache-2.0 | 없음 |
| `models/runtime/korean_PP-OCRv5_rec_mobile.onnx` | 위와 같음 | Apache-2.0 | 없음 |
| `models/runtime/multitask.onnx`, `vocab.txt` | [KoELECTRA-small v3](https://github.com/monologg/KoELECTRA)를 미세조정 | Apache-2.0 | 네 가지 과제 출력층을 붙여 다시 학습 |
| `models/runtime/attention.onnx`, `attention_vocab.txt` | [KoELECTRA-base v3](https://huggingface.co/monologg/koelectra-base-v3-discriminator)를 미세조정 | Apache-2.0 | 확인 문구 출력층을 붙여 다시 학습. 쓰지 않는 토큰을 빼고 가중치를 4비트로 줄임 |
| `assets/fonts/NanumGothic-*.ttf` | 네이버, Google Fonts | OFL-1.1 (`assets/fonts/OFL.txt`) | 없음 |
| `data/knowledge/knowledge.sqlite3`의 법령 | 법제처 국가법령정보센터 | 저작권법 제7조 | 조문 단위로 나눔 |
| 같은 DB의 표준약관·표준계약서 정보 | 공정거래위원회, 문화체육관광부, 법무부, 고용노동부 | [자료별 조건](docs/DATA.md) | 제목·출처·링크만 표시 |
| `ml/eval/real_clauses.py`의 약관 조항 | 공정거래위원회 약관 심사 결정문 | 저작권법 제7조 | 조항을 옮겨 적고 회사 이름을 바꿈 |
| `ml/eval/court_labels.json`, `ml/datasets/court_train.json`의 임대차·근로 조항 | 법원 판결문 ([legalize-kr/precedent-kr](https://github.com/legalize-kr/precedent-kr), 원본 국가법령정보센터) | 저작권법 제7조 | 판결에 인용된 계약 조항만 꺼내 라벨을 붙이고 회사 이름을 바꿈 |
| 확인 문구 모델 학습에 쓴 약관 시정 보도자료 | 공정거래위원회 | 공공누리 제1유형(출처표시) | 조항을 문장으로 나눠 라벨을 붙임. 글은 저장소에 넣지 않음 |

루트의 `LICENSE`(MIT)는 직접 만든 코드, 문서, 가상 자료에만 적용한다. 위 표의 항목은 각자의 조건을 따른다.

Apache-2.0 전문은 `models/runtime/licenses/Apache-2.0.txt`에 있다. `linenet.onnx`와 `doctype.npz`는 외부 가중치 없이 처음부터 학습한 모델이다.

## 비교 실험에만 쓴 것(포함하지 않음)

| 이름 | 라이선스 |
|---|---|
| Tesseract 한국어 fast/best 데이터 | Apache-2.0 |
| EasyOCR 한국어 모델 | Apache-2.0 |
| [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) | MIT |
| 한국어 필기 획 `jbaudanza/korean-handwriting-strokes` | CC BY-SA 4.0 |

## 주요 라이브러리

| 구분 | 이름과 라이선스 |
|---|---|
| 서버 | FastAPI(MIT), Uvicorn(BSD-3-Clause), Pydantic(MIT) |
| 이미지·문서 | OpenCV(Apache-2.0), Pillow(MIT-CMU), pypdfium2(BSD-3-Clause/Apache-2.0), ReportLab(BSD), pyclipper(MIT) |
| 추론·검색 | ONNX Runtime(MIT), tokenizers(Apache-2.0), RapidFuzz(MIT) |
| 화면 | React(MIT), Vite(MIT), TypeScript(Apache-2.0), Lucide(ISC) |
| 학습 | PyTorch(BSD-3-Clause 등), Transformers(Apache-2.0), scikit-learn(BSD-3-Clause) |
