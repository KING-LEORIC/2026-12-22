# DAY 03 · Unstructured Data Processing 학습 정리

비정형 데이터를 검색과 학습에 전달하기 위해 수행한 구조 분석, PDF·Excel·HTML 파싱, OCR, 이미지 전처리, 라벨링·다중 모달 시연, 메타데이터·청킹·품질검증, 통합 파이프라인 구축까지의 전체 학습 흐름을 정리한 문서입니다.

## 과정 개요 및 실습 환경

- **과정명**: 한로 강민준 · AI Agent 엔지니어링 및 서비스 개발
- **일시 및 구성**: `2026.12.22` (비정형 데이터 전처리, 8교시)
- **전체 커리큘럼**: `2026.12.18 ~ 2027.01.15` · 총 19일 · 152시수 (기술교육 140시수 + 취업특강 12시수)
- **개발 환경**: `VS Code` · `Git Bash (UCRT64)` · `Windows 11` · `Python venv`
- **필수 패키지**: `pymupdf==1.26.7`, `opencv-python`, `numpy`, `beautifulsoup4`, `openpyxl`, `matplotlib`, `pillow`
- **선택 패키지**: `pytesseract`, `python-dotenv`, Tesseract(`eng`, `kor` 선택, 미등록 시 `TESSERACT_CMD` 지정), `pydicom`

```bash
python -m pip install pymupdf==1.26.7 opencv-python numpy beautifulsoup4 openpyxl matplotlib pillow
python ../check_environment.py
```

### Data Engineering 4일 연계 흐름

| 일자 | 주제 | 핵심 작업 | 주요 산출물 |
| :--- | :--- | :--- | :--- |
| `12/18` (4H + 특강 4H) | API·Web·File 수집 | 출처 확인, 요청/응답 검사, 원천 저장 | 수집 계획서·출처 검토서, 원천·카탈로그·결과보고서 |
| `12/21` (8H) | 정형 데이터 전처리 | 결측·중복·자료형·병합·Feature Engineering | 데이터 사전·품질관리 계획서·전처리 설계·결과보고서 |
| `12/22` (오늘, 8H) | 비정형 데이터 전처리 | PDF·HTML·Excel·OCR·이미지·라벨링·청킹·파이프라인 통합 | 가공 데이터·라벨링 기준서·품질검증 결과·데이터셋 명세서 |
| `12/23` (8H) | ETL · Pipeline | PostgreSQL·pgvector·학습 데이터 적재 | ETL 설계·적재 결과·변경이력·인수인계서 |

## 전체 전처리 흐름

```text
Raw Data (원천 보존)
  → File Inspection (형식·구조·해시·메타데이터 점검)
  → Parse / Decode (PDF·Excel·HTML 파싱, OCR, 이미지·신호·DICOM·영상 디코딩)
  → Preprocess & Label (리사이즈/패딩·스케일링, 클래스 매핑·라벨 검수)
  → Metadata & Chunking (페이지 단위 Sliding Window 350/50, SHA-256 ID 생성)
  → Validation & Quality Gate (Pass / Review required / Failed)
  → Pipeline & Manifest (자동 실행, 원천·산출물 SHA-256, verify_outputs 검증)
  → Handoff (대표 4종 통합 결과만 Day 04 ETL 전달)
```

- **승인 원칙**: 자동 검증(`pass`)은 기술 기준 통과를 의미할 뿐이며, PDF 의미 검토·출처/이용조건 확인·라벨 충분성 검토 전에는 최종 상태를 `review_required`, `training_approved: false`로 유지합니다.
- **전달 범위**: 12/23 ETL에는 대표 4종 원천(`biber.pdf`, `nginx_index.html`, `iris_measurements.xlsx`, `chelsea.png`)의 통합 결과만 전달하고, OCR·신호·DICOM·영상 및 `practice_data/` 결과는 분리 관리합니다.

## 사용 데이터셋 및 원천 구분

### 대표 원천 8종 (`semester_02_datasets/`)

| 데이터셋 | 경로 / 형식 | 규모 | 핵심 특징 및 통합 여부 | 교안 원천 SHA-256 |
| :--- | :--- | :--- | :--- | :--- |
| `biber.pdf` | `06_documents/pdf/biber.pdf` | 58쪽 | 텍스트 기반, p5 버전 대응표 41행. **대표 통합 대상** | `c2c7761b8337424babbbdee777be8dd190ba110b2ccbe2b70f4cc5ac3d1d4b34` |
| `nginx_index.html` | `02_semi_structured/html/nginx_index.html` | 615 bytes | `h1 / p / a`, `style` 1, 본문 1건. **대표 통합 대상** | `fb47468a2cd3953c7131431991afcc6a2703f14640520102eea0a685a7e8d6de` |
| `iris_measurements.xlsx` | `01_structured/excel/iris_measurements.xlsx` | `150×5` (헤더 포함 151행) | `Iris` 1시트. **대표 통합 대상** | `ac1ac32fe3069369f15fd19dde68d03e1465e5932666de29395b263c12154568` |
| `chelsea.png` | `03_images/cat/chelsea.png` | `451×300` RGB `uint8` | CC0, `2 / Cat` 후보. **대표 통합 대상** | `596aa1e7cb875eb79f437e310381d26b338a81c2da23439704a73c4651e8c4bb` |
| `wave4.dat` | `04_signals/demo/wave4.dat` | `800×4` `float64` LE (`25,600B`) | 80 Hz × 10초 합성 파형. 별도 시연(제외) | `ec3f4766f9bf98511cf419234de4e5bccadee054a9ebb38df6cbfa56e0d1709d` |
| `phantom.raw.gz` | `05_medical_images/demo/phantom.raw.gz` | `256×256` `uint16` (`131,072B`) | 압축 해제 합성 배열. 별도 시연(제외) | `2a6a08dcff6e073fe184dedb20b79f9dc03e3f2775760dccf5d56a9eaa6d7df4` |
| `phantom_sc.dcm` | `05_medical_images/demo/phantom_sc.dcm` | `256×256` `uint16` `OT` | `MONOCHROME2` Secondary Capture. 별도 시연(제외) | `3dd53657e2246a8db037f93777ce644fe42e7545d112207455934063527830be` |
| `motion.mp4` | `07_videos/motion/motion.mp4` | `24.0 fps`, 192프레임 (8초) | 합성 영상, 확인 프레임 `[0, 96, 191]`. 별도 시연(제외) | `241ebc25f97438fb32b1960aef57f85b463eaa1850c3f3eb13d1cde90bf01e5` |

### 비교·검수 전용 데이터 (`practice_data/`)

| 경로 | 구성 | 규모 | 용도 및 처리 스크립트 |
| :--- | :--- | :--- | :--- |
| `practice_data/documents/` | PDF 2종(`two_columns.pdf`, `scan.pdf`), HTML 1종(`bulletin.html`), Excel 1종(`review.xlsx` 등) | 문서 4건 (스캔 의심 4쪽, 미캐시 수식 13개) | 2~4교시 비교 및 `process_practice_data.py` |
| `practice_data/documents/ocr/` | JPG·PNG OCR 테스트 이미지 | 이미지 7장 | 4교시 OCR 비교 및 `process_practice_data.py --run-ocr` |
| `practice_data/vision/` | `sources.csv` + `data/train/Bear~Tiger/` JPG | 10개 클래스 × 120장 = 1,200장 (흑백 14장) | 6교시 별도 검수 및 `process_practice_data.py` |

## 교시별 학습 내용

### 1교시 · 비정형 구조 분석 (`01_file_inspection/`)

원천 파일을 수정하지 않고 형식별 내부 구조와 품질 규칙을 먼저 정의하는 단계입니다 (`Raw → Inspect → Parse / Decode → Validate`).

- **형식별 저장 구조**: PDF(Page/Block/Text), XLSX(Workbook/표/병합), HTML(DOM Tree), PNG/JPG(`H×W×C`), EEG/ECG(신호 배열·주석), DICOM(Tag·Pixel Array), MP4(Frame·Timestamp)
- **품질 규칙(Rule ID)**: `DOC-001`, `DOC-002`, `META-001`, `CHK-001/002`, `IMG-001/LAB-001`, `REC-001`, `APPROVAL`
- **산출물**: `inspect_sources.py` → `source_inventory.csv`, `file_profile.json`

### 2교시 · PDF Parsing (`02_pdf_parsing/`)

- **문서 객체와 좌표계**: `Page`, `Text Block`, `Span`, `Image`, `Bounding Box`(`x0, y0, x1, y1`, 좌상단 원점, `1pt = 1/72 inch`)
- **문서 유형 및 읽기 순서**: Text-based / Image-based / 혼합 PDF 구분. 다단 문서에서 단순히 `y` 좌표로만 정렬하면 문장이 섞이므로 블록 단위 정렬과 시각적 검토가 필요합니다.
- **표 추출 (`biber.pdf` p5 버전 대응표)**: PyMuPDF `1.26.7` 기본 `lines` 전략 검출 0개, `text` 전략 경계 불완전 → `version_table()` 전용 좌표 규칙(`Rect(250, 100, 401, 615)`, `x ≥ 320` 열 경계)으로 **41행**을 복원했습니다.
- **산출물**: `parse_pdf.py`(`pdf_pages.jsonl`, 58레코드), `inspect_blocks.py`(`text_blocks.json`), `extract_table.py`(`extracted_tables.csv`, 41행), `page_lengths.png`

### 3교시 · Excel · HTML Parsing (`03_excel_html_parsing/`)

- **Excel**: 정형 Excel(`iris_measurements.xlsx`, 150행)과 보고서형 Excel(병합 셀·수식)을 구분합니다. 병합 셀 좌상단 외 `None` 값을 결측으로 오판하지 않아야 하며, `openpyxl`의 `data_only=True`는 수식 계산 엔진이 아니라 **저장된 캐시 값**만 읽습니다(`review.xlsx` `D5 = "=B5-C5"` 주의).
- **HTML**: `BeautifulSoup('html.parser')`로 `script`, `style`, `nav`, `footer`를 `decompose()`한 뒤 `main` → `article` → `body` 순으로 본문을 추출합니다.
- **산출물**: `inspect_workbook.py`, `parse_excel.py`(`excel_records.jsonl`, 150행), `sheet_profile.json`, `parse_html.py`(`html_document.json`)

### 4교시 · OCR 처리 (`04_ocr_processing/`)

- **흐름**: `Image → Preprocess → OCR Engine → Validate`
- **도구 및 설정**: Tesseract + `pytesseract` 래퍼 (`lang='eng'`, `--psm 6`, `timeout=30`; 검수 환경 Tesseract 5.5.0 / `eng`)
- **전처리 및 평가 지표**: Grayscale, Blur, Thresholding(Otsu — Biber 제목 래스터화 사본 `threshold=145.0`), Deskew, Morphology. `CER = (삽입+삭제+치환)/참조 문자 수`, `WER = (삽입+삭제+치환)/참조 단어 수` (Engine Confidence는 정확도·CER와 다른 지표).
- **상태 코드**: `text_available`, `ocr_review_required`, `ocr_failed`, `review_required`
- **산출물**: `check_ocr.py`, `threshold_demo.py`, `run_ocr.py`(`ocr_images.png`, `ocr_hist.png`, `ocr.json`)

### 5교시 · 이미지 전처리 (`05_image_preprocessing/`)

- **배열 구조**: `chelsea.png` → `(300, 451, 3)` `uint8`, `image[y, x]`, `HWC` ↔ `CHW`(`transpose(2, 0, 1)`)
- **OpenCV 실무 주의**: Windows 한글 경로 대응을 위해 `cv2.imdecode(np.frombuffer(Path(path).read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)`를 사용합니다. 기본 채널 순서가 **BGR**이므로 Matplotlib 출력·RGB 저장 전 `COLOR_BGR2RGB` 변환이 필요합니다.
- **리사이즈 및 누수 방지**: `resize`(비율 왜곡), `pad`(비율 유지+여백, 대표 `224×224` `mode="pad"`), `crop`(주변 손실). 스케일링은 `astype("float32") / 255.0`(원본 보존)이며, 데이터 증강은 Split 이후 Train에만 적용합니다.
- **산출물**: `inspect_pixel.py`, `image_histogram.py`, `preprocess_image.py`(`outputs/images/chelsea.png`, `resize_comparison.png`), `pixel_scaling.py`

### 6교시 · 데이터셋 · Labeling 및 다중 모달 시연 (`06_dataset_labeling/`)

- **Annotation 단위**: Classification, Detection(`bbox`), Segmentation(Mask/Polygon), Keypoint, Sequence
- **고정 클래스 매핑 (알파벳 정렬)**: `0=Bear`, `1=Bird`, `2=Cat`, `3=Dog`, `4=Elephant`, `5=Frog`, `6=Horse`, `7=Lion`, `8=Monkey`, `9=Tiger` (`chelsea.png` = `2 / Cat`, `review_required`, `training_approved=False`)
- **별도 시연 및 검수**:
  - 비전 데이터셋(`practice_data/vision/`): 훈련 사진 1,200장(흑백 14장 확인), `review.html` 기록
  - 합성 신호(`wave4.dat`): `np.fromfile(SIGNAL, dtype="<f8").reshape(-1, 4)`, Window `[100:300]` = 200표본(2.5초)
  - DICOM(`phantom_sc.dcm`): `pydicom.dcmread()`로 Tag `(0008,0060)` Modality `OT`, `(0028,0010/0011)` `256×256`, `(0028,0100)` 16비트, `(0028,0004)` `MONOCHROME2`, `(7FE0,0010)` Pixel Data 131,072B 확인
  - MP4(`motion.mp4`): `cv2.VideoCapture`, 24.0 fps, 192프레임 중 `[0, 96, 191]` 디코딩
- **산출물**: `inspect_signal.py`, `inspect_dicom.py`, `build_dataset.py`, `vision_review.py`(`labels.csv`, `vision_manifest.csv`, `review.html`)

### 7교시 · Metadata · Chunking · 품질검증 (`07_metadata_chunking/`)

- **메타데이터 필드**: `document_id`, `source_file`, `source_sha256`, `page_number`(PDF 1부터/HTML `null`), `content_type`, `parser`, `parser_version`, `status`
- **청킹 방식**: 페이지 경계를 넘지 않는 문자 단위 Sliding Window (`chunk_size=350`, `overlap=50`, `0 <= overlap < size`)
- **재현 가능한 식별자(`chunk_id`)**:
  ```python
  value = f"{record['source_sha256']}|{record['page_number']}|{record['content_type']}|{size}|{overlap}|{start}|{end}"
  chunk_id = hashlib.sha256(value.encode()).hexdigest()
  ```
- **검증(`validate_chunks`)**: 중복 ID `0`, 빈/초과 길이 Chunk `0`, `text[start_char:end_char] == chunk["text"]` 추적 오류 `0`, 비공백 문자 커버리지 누락 `0` → PDF 58 + HTML 1 = **59 문서 레코드 → 427 Chunks**
- **산출물**: `create_chunks.py` / `make_chunks.py`(`chunks.jsonl`, `quality_report.json`, `validation_results.csv`, `chunk_lengths.png`)

### 8교시 · 통합 Pipeline 및 `practice_data` 확장 (`08_preprocessing_pipeline/`)

`08_preprocessing_pipeline/` 폴더에는 대표 원천(`semester_02_datasets/`) 통합 파이프라인과 비교·검수 원천(`practice_data/`) 전용 파이프라인이 서로 포인터를 덮어쓰지 않도록 분리되어 있습니다.

```text
08_preprocessing_pipeline/
├── main.py                    # semester_02_datasets 통합 실행 진입점
├── pipeline.py                # 1~7교시 결과 통합·내보내기 (outputs/latest.json)
├── verify_outputs.py          # 대표 산출물·원천 SHA-256 검증
└── process_practice_data.py   # practice_data 전용 실행·내보내기·검증 (outputs/practice_latest.json)
```

```bash
# 대표 원천(semester_02_datasets) 통합 실행
python 08_preprocessing_pipeline/main.py

# practice_data 전용 실행 + OCR + 자동 검증 (Git Bash 기준)
/c/workspace/2026-12/2026-12-22/.venv/Scripts/python.exe \
  /c/workspace/2026-12/2026-12-22/mentee/03_advanced/08_preprocessing_pipeline/process_practice_data.py --run-ocr

# practice_data 기존 결과 재검증
/c/workspace/2026-12/2026-12-22/.venv/Scripts/python.exe \
  /c/workspace/2026-12/2026-12-22/mentee/03_advanced/08_preprocessing_pipeline/process_practice_data.py \
  --verify-only "/c/workspace/2026-12/2026-12-22/mentee/03_advanced/08_preprocessing_pipeline/outputs/practice_preprocess_71c471d9"
```

## 실행 결과 요약 (`semester_02_datasets` · `practice_data`)

### 1. 대표 통합 파이프라인 실행 결과 (`quality_report.json`)

| 항목 | 수치 / 상태 | 비고 |
| :--- | :--- | :--- |
| PDF 페이지 / HTML 문서 | `58` / `1` | 총 `document_records`: `59` |
| 생성 청크 (`350 / 50`) | `427` | `empty_chunks: 0`, `trace_errors: 0` |
| PDF 표 행 / Excel 행 | `41` / `150` | `extracted_tables.csv`, `excel_records.jsonl` |
| 이미지 / 클래스 / 라벨 후보 | `1` / `1` / `1` | `224×224×3` RGB `pad` (`chelsea.png` → `Cat`) |
| 원천 무결성 / 오류 수 | `raw_unchanged: true` / `errors: 0` | `ocr_demo_status: review_required` |
| 최종 판정 / 학습 승인 | `review_required` / `false` | 출력 폴더: `outputs/preprocess_pzrjcrsl` |

### 2. 품질 규칙 판정 (`validation_results.csv`)

| Rule ID | 점검 항목 | 판정 |
| :--- | :--- | :--- |
| `DOC-001` | 페이지/문서 커버리지 | `pass` |
| `DOC-002` | PDF 읽기 순서·표 의미 확인 | `review_required` |
| `META-001` | 원천 메타데이터 | `pass` |
| `CHK-001/002` | 비어 있지 않음, 오프셋, 커버리지 | `pass` |
| `IMG-001/LAB-001` | 이미지/라벨 계약 | `pass` |
| `REC-001` | 원천 무결성 | `pass` |
| `APPROVAL` | 데이터 적합성 및 이용조건 | `review_required` |

### 3. `practice_data` 전용 파이프라인 실행 결과 (`practice_preprocess_71c471d9`)

| 항목 | 수치 / 상태 | 비고 |
| :--- | :--- | :--- |
| 입력 루트 | `practice_data/` | `C:\workspace\2026-12\2026-12-22\practice_data` |
| `documents/` 처리 | `4건` (PDF `2`, HTML `1`, Excel `1`) | 스캔 의심 PDF `4쪽`, 미캐시 Excel 수식 `13개` |
| `documents/ocr/` 처리 | 이미지 `7장` | `--run-ocr` 실행 (`ocr_engine_enabled: true`) |
| `vision/` 처리 | 이미지 `1,200장` (10개 클래스 × `120장`) | 흑백 이미지 `14장`, `vision/sources.csv` `1,201행`(헤더 포함) |
| 원천 무결성 / 오류 수 | `raw_unchanged: true` / `errors_count: 0` | `VERIFIED: practice_outputs & source SHA-256 matched` |
| 최종 판정 / 학습 승인 | `review_required` / `false` | 포인터: `outputs/practice_latest.json` (기존 `latest.json`과 분리) |

- 자동 생성 파일: `documents_summary.jsonl`, `ocr_summary.jsonl`, `vision_manifest.csv`, `validation_results.csv`, `practice_quality_report.json`, `practice_preprocessing_manifest.json`
- 기본 실행(OCR 미호출) 검증본: `outputs/practice_preprocess_4b12595e`

## 실습 폴더 구조 및 최종 제출 문서

### 전체 실습 폴더 구성 (`03_advanced/`)

`01_file_inspection/` ~ `08_preprocessing_pipeline/`, `common/`, `data/raw/`, `reports/`, `README.md`

### 최종 제출 문서 (`reports/`)

| 파일명 | 문서명 | 형식 | 작성 교시 |
| :--- | :--- | :--- | :--- |
| `reports/source_inventory.xlsx` | 원천 데이터 구조 분석서 | Excel | 1교시 |
| `reports/data_quality_plan.docx` | 데이터 품질관리 계획서 | Word | 1교시 |
| `reports/preprocessing_design.docx` | 전처리 설계서 | Word | 2~5교시 |
| `reports/labeling_guideline.docx` | 라벨링 기준서 | Word | 6교시 |
| `reports/label_review.xlsx` | 라벨 검수표 | Excel | 6교시 |
| `reports/chunk_metadata_spec.xlsx` | 청크·메타데이터 명세서 | Excel | 7교시 |
| `reports/quality_assessment_report.docx` | 품질검증 결과보고서 | Word | 7교시 |
| `reports/preprocessing_report.docx` | 통합 전처리 결과보고서 | Word | 8교시 |
| `reports/dataset_specification.docx` | 데이터셋 명세서 | Word | 8교시 |

## 참고 자료

- [Biber (CTAN 매뉴얼)](https://ctan.org/pkg/biber)
- [PyMuPDF 공식 문서](https://pymupdf.readthedocs.io/en/latest/)
- [openpyxl 공식 문서](https://openpyxl.readthedocs.io/)
- [BeautifulSoup 공식 문서](https://www.crummy.com/software/BeautifulSoup/bs4/doc/)
- [Tesseract OCR 문서](https://tesseract-ocr.github.io/tessdoc/)
- [OpenCV 공식 문서](https://docs.opencv.org/4.x/)
- [Matplotlib 공식 문서](https://matplotlib.org/stable/)
- [NumPy `fromfile` 문서](https://numpy.org/doc/stable/reference/generated/numpy.fromfile.html)
- [pydicom 공식 문서](https://pydicom.github.io/pydicom/stable/)
- [scikit-image `chelsea` 데이터셋 출처](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.chelsea)