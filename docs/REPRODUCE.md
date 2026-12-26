# 처음부터 다시 만들기

서비스만 실행할 때는 필요 없다. 모델과 평가 결과를 다시 만들 때 위에서부터 차례로 실행한다. 모든 명령은 저장소 폴더에서 `.venv`를 켠 상태로 실행하며, 시간은 GPU 없는 Ryzen 7 7735HS 노트북에서 다른 작업과 함께 잰 값이다.

```powershell
.\.venv\Scripts\Activate.ps1
$env:PYTHONUTF8 = "1"; $env:PYTHONPATH = "backend"
pip install torch==2.16.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-train.txt
```

## 1. 자료

```powershell
python scripts/collect_laws.py                 # 법령. 기준일을 고정하려면 --as-of 2026-12-23
python scripts/collect_forms.py                # 표준 양식
python scripts/collect_press.py                # 약관 시정 보도자료
python ml/datasets/press_pairs.py              # 고치기 전·후 조항 짝
python scripts/collect_cases.py                # 판결문(약 320MB). 라벨은 저장소에 있어 다시 고를 때만 필요
python ml/datasets/case_clauses.py             # 판결문에 인용된 계약 조항
python -m contract_guard.knowledge             # 근거 DB
python ml/datasets/build_corpus.py             # 공식 양식을 조항으로 나눔
python ml/datasets/synth.py                    # 가상 계약서 2,835건
python scripts/download_models.py koelectra koelectra-base
```

자료를 다시 받으면 그날 시행 중인 법령과 게시물로 바뀐다. 그러면 이 저장소의 수치와 조금 달라질 수 있다.

## 2. 문서 이해 모델 (약 18시간)

```powershell
foreach ($k in "doc", "clause", "att") { python ml/nlp/baselines.py $k tfidf_v2 }
python ml/nlp/train_multi.py --epochs 3 --threads 7 --lr 1.5e-4 --syn 11000 --real 2 --real-docs 4 --no-mirror --out multitask_v2    # 비교용
python ml/nlp/train_multi.py --layers 12 --epochs 4 --threads 8 --lr 1.2e-4 --syn 11000 --real 2 --real-docs 4 --out multitask_v4
python ml/nlp/export_onnx.py multitask_v4
python ml/nlp/train_att.py --epochs 4          # 확인 문구 전용 모델 1차
python ml/nlp/train_att.py --formal --init attention_base --epochs 3 --lr 3e-5 --none 2500 --out attention_v2    # 멈췄다면 --resume
python ml/nlp/train_att.py --formal --press 3 --init attention_v2 --epochs 3 --lr 3e-5 --none 2500 --threads 6 --out attention_v3    # 시정된 실제 약관으로 이어 학습
python ml/nlp/train_att.py --formal --press 3 --court 4 --init attention_v3 --epochs 3 --lr 3e-5 --none 2500 --threads 6 --out attention_v4    # 임대차·근로 조항으로 이어 학습
python ml/eval/eval_attention.py               # 후보 비교. 아래 내보내기가 이 결과를 쓴다
python ml/nlp/export_att.py                     # 2차 20%와 4차 80%를 섞어 내보낸다(models/trained/attention_mix2/blend.json)
python ml/nlp/doc_type.py                      # 유형 모델 비교와 내보내기
```

## 3. 글자 인식 모델

```powershell
python ml/ocr/prerender.py --split train --n 2500 --shards 30
python ml/ocr/prerender.py --split val --n 1200 --shards 1
python ml/ocr/train_linenet.py --iters 12000 --bs 48 --threads 8 --lr 3e-3 --every 500    # 멈췄다면 --resume
python ml/ocr/export_linenet.py
```

## 4. 평가

```powershell
python scripts/download_models.py tesseract e5 handwriting
python ml/eval/bench_ocr.py make
foreach ($e in "tesseract_fast", "tesseract_best", "easyocr", "ppocrv5", "linenet") { python ml/eval/bench_ocr.py run $e }
python ml/eval/bench_ocr.py latency
python ml/eval/bench_retrieval.py
python ml/eval/eval_runtime.py text
python ml/eval/eval_runtime.py page
python ml/eval/mirror.py service              # 서비스 경로의 방향 점검
python ml/eval/bench_crosscheck.py             # LineNet 숫자 교차 확인
foreach ($s in "dev", "final") { python ml/eval/real_clauses.py $s v4; python ml/eval/fresh_docs.py $s v4; python ml/eval/press_clauses.py $s v4; python ml/eval/court_clauses.py $s v4 }    # 처음 보는 자료
python ml/eval/summarize.py                    # 표와 그래프
```

Tesseract 비교에는 [tesserocr 휠](https://github.com/simonflueckiger/tesserocr-windows_build)을 따로 설치해야 한다. 조항 그림으로 재는 `ml/eval/real_images.py`는 결정문 그림을 따로 받아야 한다. 결과 파일의 `v1`은 처음 공개한 코드로, `v2`는 격식체를 더한 모델로, `v3`은 시정된 약관까지 배운 모델로, `v4`는 지금 모델로 잰 값이다. 1차 확인 문구 모델은 입력 길이가 80토큰일 때 학습했으므로 지금 코드로는 조금 다르게 나온다. `multitask_v3`은 비교용으로 남긴 기록이고, 짝 문장을 넣기 전의 코드로 학습해 지금 코드로는 똑같이 만들 수 없다. 1차 모델(`multitask`)도 배치 증강을 넣기 전의 학습 코드로 만든 것이라 지금 코드로는 똑같이 만들 수 없다. 점수 기록만 `docs/results/nlp`에 남겼다.

## 5. 화면 캡처와 체험판

```powershell
python scripts/record_demo.py shots            # run.ps1로 서버를 켠 상태에서. Chrome 필요
python scripts/record_demo.py video
npm --prefix frontend run build:demo; python scripts/build_demo.py    # frontend/dist-demo
```
