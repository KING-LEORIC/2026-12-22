# DAY 03 · Unstructured Data Processing (비정형 데이터 전처리)

> **비정형 데이터를 검색과 학습에 전달한다**  
> 강의 일자: `2026-12-22` · 한로 강민준 · AI Agent 엔지니어링 및 서비스 개발

전체 과정(`2026.12.18 ~ 2027.01.15`, 총 19일 · 152시수) 중 데이터 엔지니어링 4일 흐름의 **3일차** 실습 정리 문서입니다. PDF, HTML, Excel, 이미지, 신호, DICOM, 영상 등 다양한 비정형·반정형 원천 데이터를 구조 분석 → 파싱/디코딩 → 전처리 → 라벨링·청킹 → 품질검증 → 통합 파이프라인으로 연결한 과정을 흐름 순서대로 정리했습니다.

## 1. 과정 내 위치와 일일 학습 흐름

### 데이터 엔지니어링 4일 연계 흐름

| 일자 | 시수 | 주제 | 주요 산출물 |
| :--- | :--- | :--- | :--- |
| 12/18 | 4H + 특강 4H | API·Web·File 수집 | 계획서, 출처 검토서, 원천, 카탈로그, 결과보고서 |
| 12/21 | 8H | 정형 데이터 전처리 | 데이터 사전, 품질관리 계획서, 전처리 설계, 결과보고서 |
| **12/22 (오늘)** | **8H** | **비정형 데이터 전처리** | **가공 데이터, 라벨링 기준서, 품질검증 결과, 데이터셋 명세서** |
| 12/23 | 8H | ETL · Data Pipeline | PostgreSQL·pgvector·학습 데이터, ETL 설계, 적재 결과, 변경이력, 인수인계서 |

### 8교시 진행 구성 (50분 × 8교시 = 이론 165분 / 코드·시연 150분 / 문서 85분)

| 교시 | 주제 | 시간 배분 (이론/코드/문서) |
| :--- | :--- | :--- |
| 1교시 | 비정형 구조 분석 (`File Inspection`) | 25 / 15 / 10 |
| 2교시 | PDF Parsing | 20 / 20 / 10 |
| 3교시 | Excel · HTML Parsing | 20 / 20 / 10 |
| 4교시 | OCR 처리 | 20 / 20 / 10 |
| 5교시 | 이미지 전처리 | 20 / 20 / 10 |
| 6교시 | 데이터셋 · Labeling (신호·DICOM·영상) | 25 / 15 / 10 |
| 7교시 | Metadata · Chunking · 품질검증 | 20 / 20 / 10 |
| 8교시 | 통합 Pipeline · 결과보고 · 인수인계 | 15 / 20 / 15 |

## 2. 실행 환경 및 원천 데이터 구성

### 개발 환경
- **OS / 도구**: Windows 11 · VS Code · Python `venv` (Git Bash)
- **워크스페이스 배치**: `semester_02_datasets/` (12/18 공통 데이터 v4), `day03_core.py`, `make_figures.py`
- **필수 패키지 설치**:
  ```bash
  python -m pip install pymupdf==1.26.7 opencv-python numpy beautifulsoup4 openpyxl matplotlib pillow
  ```
- **선택 패키지**: `pytesseract` + `python-dotenv` + Tesseract(`eng`, `kor` 선택, PATH 미등록 시 `TESSERACT_CMD` 환경 변수 지정), `pydicom`
- **보조 점검 명령**:
  ```bash
  python ../check_environment.py
  python compare.py 2
  python compare.py 3
  python compare.py 4
  python 06_dataset_labeling/vision_review.py
  python check_submission.py
  ```

### 대표 원천 데이터 8종 (`SOURCES` / 12/18 공통 데이터 v4)

| 파일 | 경로 | 형식·규모 | 역할 / 통합 여부 |
| :--- | :--- | :--- | :--- |
| `biber.pdf` | `06_documents/pdf/biber.pdf` | 58쪽, 텍스트 기반 (p5 버전 대응표 41행) | 대표 통합 대상 (문서/표) |
| `nginx_index.html` | `02_semi_structured/html/nginx_index.html` | 615 bytes (`h1 / p / a`, 본문 1건) | 대표 통합 대상 (문서) |
| `iris_measurements.xlsx` | `01_structured/excel/iris_measurements.xlsx` | `Iris` 1시트, 151행(헤더 포함)×5열 (데이터 150행) | 대표 통합 대상 (표) |
| `chelsea.png` | `03_images/cat/chelsea.png` | 451×300 RGB `uint8`, CC0 (`2 / Cat` 후보) | 대표 통합 대상 (이미지/라벨) |
| `wave4.dat` | `04_signals/demo/wave4.dat` | 800×4 `float64` LE (`<f8`), 80Hz×10초 = 25,600B | 별도 시연 (합성 파형) |
| `phantom.raw.gz` | `05_medical_images/demo/phantom.raw.gz` | 256×256 `uint16` 압축 해제 131,072B | 별도 시연 (합성 배열) |
| `phantom_sc.dcm` | `05_medical_images/demo/phantom_sc.dcm` | 256×256 `uint16` `OT`/`MONOCHROME2` | 별도 시연 (Secondary Capture) |
| `motion.mp4` | `07_videos/motion/motion.mp4` | 24.0 fps, 192프레임 (8초 합성 영상) | 별도 시연 (프레임 추출) |

- **비교·별도 연습 데이터**:
  - `practice_data/documents`: 2단 PDF(`two_columns.pdf`), 스캔 4쪽(`scan.pdf`), 보고서형 Excel(`data_dictionary_example.xlsx`, `review.xlsx`), 공지 HTML(`bulletin.html`)
  - `practice_data/vision`: 10개 클래스 훈련 사진 1,200장(검증 400·시험 400 제외, 흑백 사진 14장 확인), 이용조건은 `vision/sources.csv` 참조
- **전달 범위**: 12/23 ETL에는 4개 대표 원천(`biber.pdf`, `nginx_index.html`, `iris_measurements.xlsx`, `chelsea.png`)의 통합 결과만 전달합니다.

## 3. 교시별 핵심 학습 흐름

### 1교시 · 비정형 구조 분석 (`01_file_inspection`)
- **핵심 파이프라인**: `Raw → Inspect → Parse / Decode → Validate`
- **형식별 저장 구조**: PDF(Page/Block/Text), XLSX(Workbook/표/병합), HTML(DOM Tree), PNG/JPG(`H×W×C`), EEG/ECG(신호 배열·주석), DICOM(Tag·Pixel Array), MP4(Frame·Timestamp)
- **품질 규칙(Rule ID)**: `DOC-001`, `DOC-002`, `META-001`, `CHK-001/002`, `IMG-001/LAB-001`, `REC-001`, `APPROVAL`
- **승인 원칙**: 기술 기준 통과만으로는 학습 승인이 되지 않으며, 의미 검토와 출처·이용조건 확인을 거쳐야 합니다.
- **스크립트·산출물**: `inspect_sources.py` → `source_inventory.csv`, `file_profile.json`
- **문서**: `reports/source_inventory.xlsx`, `reports/data_quality_plan.docx`

### 2교시 · PDF Parsing (`02_pdf_parsing`)
- **문서 객체와 좌표계**: `Page`, `Text Block`, `Span`, `Image`, `Bounding Box`(`x0, y0, x1, y1`, 좌상단 원점, `1pt = 1/72 inch`)
- **문서 유형 구분**: Text-based PDF, Image-based(스캔) PDF, 혼합 PDF
- **읽기 순서(Reading Order)**: 다단 문서에서 단순히 `y` 좌표만으로 정렬하면 서로 다른 단의 문장이 섞이므로 블록 단위 정렬과 시각적 검토가 필요합니다.
- **표 추출 사례 (`biber.pdf` 5페이지 버전 대응표)**: PyMuPDF `1.26.7` 기본 `lines` 전략은 검출 0개, `text` 전략은 경계가 불완전하여 전용 좌표 규칙(`Rect(250, 100, 401, 615)`, `x ≥ 320` 열 경계)으로 데이터 **41행**을 복원했습니다.
- **스크립트·산출물**: `parse_pdf.py`(`pdf_pages.jsonl`, 58레코드), `inspect_blocks.py`(`text_blocks.json`), `extract_table.py`(`extracted_tables.csv`, 41행), `page_lengths.png`
- **문서**: `reports/preprocessing_design.docx`

### 3교시 · Excel · HTML Parsing (`03_excel_html_parsing`)
- **Excel 유형 구분**: 정형 Excel(`iris_measurements.xlsx`, 150행) vs. 보고서형 Excel(제목·결재·병합 셀·수식)
- **주의사항**: 병합 셀의 좌상단 외 `None` 값을 결측으로 오판하지 않아야 합니다. `openpyxl`의 `data_only=True`는 수식 계산 엔진이 아니라 **저장된 캐시 값**만 읽습니다(`review.xlsx` `D5 = "=B5-C5"` 주의).
- **HTML 파싱**: DOM Tree와 CSS Selector(`h1`, `p`, `a[href]`, `style`)를 이해하고, `BeautifulSoup('html.parser')`로 `script`, `style`, `nav`, `footer`를 `decompose()`한 뒤 `main` → `article` → `body` 순서로 본문을 추출합니다.
- **스크립트·산출물**: `inspect_workbook.py`, `parse_excel.py`(`excel_records.jsonl`, 150행), `sheet_profile.json`, `parse_html.py`(`html_document.json`)
- **문서**: `reports/preprocessing_design.docx` 갱신

### 4교시 · OCR 처리 (`04_ocr_processing`)
- **처리 흐름**: `Image → Preprocess → OCR Engine → Validate`
- **엔진 실행**: Tesseract + `pytesseract` 래퍼 (`lang='eng'`, `--psm 6`, `timeout=30`; 검수 환경 Tesseract 5.5.0 / `eng`)
- **전처리 기법**: Grayscale, Gaussian/Median Blur, Thresholding(Otsu — Biber 제목 래스터화 사본에서 `threshold=145.0`), Deskew, Morphology
- **평가 지표와 상태 코드**:
  - `CER = (삽입 + 삭제 + 치환) / 참조 문자 수`
  - `WER = (삽입 + 삭제 + 치환) / 참조 단어 수`
  - Engine Confidence는 정확도·CER와 다른 지표입니다.
  - 상태 코드: `text_available`, `ocr_review_required`, `ocr_failed`, `review_required`
- **스크립트·산출물**: `check_ocr.py`, `threshold_demo.py`, `run_ocr.py`(`ocr_images.png`, `ocr_hist.png`, `ocr.json`)
- **문서**: `reports/preprocessing_design.docx` 갱신

### 5교시 · 이미지 전처리 (`05_image_preprocessing`)
- **배열 구조**: `chelsea.png` → `(300, 451, 3)` `uint8`, 접근 순서 `image[y, x]`, `HWC` ↔ `CHW`(`transpose(2, 0, 1)`)
- **OpenCV 실무 주의**: Windows 한글 경로 대응을 위해 `cv2.imdecode(np.frombuffer(Path(path).read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)` 패턴을 사용합니다. 기본 채널 순서가 **BGR**이므로 Matplotlib 출력·RGB 저장 전 `COLOR_BGR2RGB` 변환이 필요합니다.
- **리사이즈 전략**: `resize`(비율 왜곡), `pad`(비율 유지 + 여백, 대표 예시 `224×224`, `mode="pad"`), `crop`(중앙 정사각 절취, 주변 손실)
- **정규화 및 데이터 누수 방지**: `astype("float32") / 255.0`으로 스케일링하며 원본 파일을 덮어쓰지 않습니다. 결정적 전처리(Deterministic Preprocessing)와 데이터 증강(Data Augmentation)을 구분하고, 증강은 데이터 분할(Split) 이후 Train 세트에만 적용합니다.
- **스크립트·산출물**: `inspect_pixel.py`, `image_histogram.py`, `preprocess_image.py`(`outputs/images/chelsea.png`, `resize_comparison.png`), `pixel_scaling.py`
- **문서**: `reports/preprocessing_design.docx` 갱신

### 6교시 · 데이터셋 · Labeling 및 다중 모달 시연 (`06_dataset_labeling`)
- **Annotation 단위**: Classification, Detection(`bbox`), Segmentation(Mask/Polygon), Keypoint, Sequence
- **고정 클래스 매핑 (알파벳 정렬)**: `0=Bear`, `1=Bird`, `2=Cat`, `3=Dog`, `4=Elephant`, `5=Frog`, `6=Horse`, `7=Lion`, `8=Monkey`, `9=Tiger` (`chelsea.png` → `2 / Cat`, `review_required`, `training_approved=False`)
- **별도 검수 및 모달리티 시연**:
  - 비전 데이터셋: 훈련 사진 1,200장(흑백 14장 확인), `review.html`로 판단 근거 기록
  - 합성 신호(`wave4.dat`): `np.fromfile(SIGNAL, dtype="<f8").reshape(-1, 4)`, Window `[100:300]` = 200표본(2.5초)
  - DICOM(`phantom_sc.dcm`): `pydicom.dcmread()`로 Tag `(0008,0060)` Modality `OT`, `(0028,0010/0011)` `256×256`, `(0028,0100)` 16비트, `(0028,0004)` `MONOCHROME2`, `(7FE0,0010)` Pixel Data 131,072B 확인
  - MP4(`motion.mp4`): `cv2.VideoCapture`로 24.0 fps, 192프레임 중 `[0, 96, 191]` 프레임 디코딩(`frame_positions.csv`)
- **스크립트·산출물**: `inspect_signal.py`, `inspect_dicom.py`, `build_dataset.py`, `vision_review.py`(`labels.csv`, `vision_manifest.csv`, `review.html`)
- **문서**: `reports/labeling_guideline.docx`, `reports/label_review.xlsx`

### 7교시 · Metadata · Chunking · 품질검증 (`07_metadata_chunking`)
- **메타데이터 필드**: `document_id`, `source_file`, `source_sha256`, `page_number`(PDF 1부터, HTML `null`), `content_type`, `parser`, `parser_version`, `status`
- **청킹 방식**: 페이지 경계를 넘지 않는 문자 단위 Sliding Window (`chunk_size=350`, `overlap=50`, `0 <= overlap < size`)
- **재현 가능한 식별자(`chunk_id`)**:
  ```python
  value = f"{record['source_sha256']}|{record['page_number']}|{record['content_type']}|{size}|{overlap}|{start}|{end}"
  chunk_id = hashlib.sha256(value.encode()).hexdigest()
  ```
- **자동 검증 항목 (`validate_chunks`)**: 중복 ID `0`, 빈 청크/초과 길이 `0`, `text[start_char:end_char] == chunk["text"]` 추적 오류 `0`, 비공백 문자 커버리지 누락 `0`
- **검증 결과**: PDF 58 + HTML 1 = **59 문서 레코드 → 427 Chunks** (오류 `0`, `raw_unchanged=true`). 단, 자동 검사 통과가 곧 학습 승인을 의미하지 않으므로 최종 상태는 `review_required` / `training_approved: false`로 유지합니다.
- **스크립트·산출물**: `create_chunks.py` / `make_chunks.py`(`chunks.jsonl`, `quality_report.json`, `validation_results.csv`, `chunk_lengths.png`)
- **문서**: `reports/chunk_metadata_spec.xlsx`, `reports/quality_assessment_report.docx`

### 8교시 · 통합 Pipeline · 결과보고 · 인수인계 (`08_preprocessing_pipeline`)
- **통합 실행 경로**:
  - Document: PDF 58 + HTML 1 → `documents.jsonl`(59) → `chunks.jsonl`(427)
  - Table: PDF 버전 대응표(`extracted_tables.csv`, 41행) + Excel(`excel_records.jsonl`, 150행)
  - Image: PNG → `224×224` RGB `pad` → `labels.csv`(1행)
- **프로젝트 구조**: `01_file_inspection/` ~ `08_preprocessing_pipeline/`, `common/`, `data/raw/`, `reports/`
- **무결성 검증 및 내보내기**:
  - `main.py` → `pipeline.py` 실행 후 `outputs/preprocess_<실행ID>/` 폴더와 `latest.json` 포인터 갱신
  - `preprocessing_manifest.json`에 단계별 상태, 원천/산출물 SHA-256 해시, 코드 지문(`fingerprint`) 기록
  - `verify_outputs.py`로 최종 산출물 검증 (`subprocess.run(..., check=True)`); 검증 실패 시 이전 `latest.json` 결과를 후속 단계에 전달하지 않습니다.
- **문서**: `reports/preprocessing_report.docx`, `reports/dataset_specification.docx`

## 4. 통합 실행 결과 및 품질검증 요약

### 파이프라인 실행 수치 (`quality_report.json`)

| 항목 | 수치 / 상태 |
| :--- | :--- |
| PDF 페이지 / HTML 문서 | 58 / 1 (총 `document_records`: 59) |
| 생성 청크 (`chunk_size=350`, `overlap=50`) | **427** (`empty_chunks`: 0, `trace_errors`: 0) |
| PDF 표 행 / Excel 행 | 41 / 150 |
| 전처리 이미지 / 클래스 / 라벨 후보 | 1 / 1 / 1 |
| 원천 무결성 (`raw_unchanged`) | `true` |
| 오류 수 (`errors`) | 0 |
| OCR 시연 상태 (`ocr_demo_status`) | `review_required` |
| 최종 상태 / 학습 승인 | **`review_required`** / **`false`** |

### 품질 규칙 판정 (`validation_results.csv`)

| Rule ID | 점검 항목 | 판정 |
| :--- | :--- | :--- |
| `DOC-001` | 페이지/문서 커버리지 | `pass` |
| `DOC-002` | PDF 읽기 순서·표 의미 확인 | `review_required` |
| `META-001` | 원천 메타데이터 | `pass` |
| `CHK-001/002` | 비어 있지 않음, 오프셋, 커버리지 | `pass` |
| `IMG-001/LAB-001` | 이미지/라벨 계약 | `pass` |
| `REC-001` | 원천 무결성 | `pass` |
| `APPROVAL` | 데이터 적합성 및 이용조건 | `review_required` |

### 검토 필요 항목 (`review`)
1. PDF 읽기 순서·표 의미 확인
2. 원천 이용조건 및 활용 승인
3. 라벨/데이터셋 충분성 확인
4. OCR·합성 신호·DICOM·영상은 별도 시연이며 대표 통합 데이터에서 제외

## 5. 산출물 및 9종 문서 체계

### 통합 출력 폴더 주요 파일 (`outputs/preprocess_<실행ID>/`)
- 데이터·라벨: `documents.jsonl`, `chunks.jsonl`, `extracted_tables.csv`, `excel_records.jsonl`, `images/chelsea.png`, `labels.csv`
- 매니페스트·검증: `preprocessing_manifest.json`, `image_manifest.json`, `label_manifest.json`, `sheet_profile.json`, `text_blocks.json`, `quality_report.json`, `validation_results.csv`
- 시각화: `figures/chunk_lengths.png`, `figures/pipeline_counts.png`

### 필수 9종 문서 (`reports/`)
1. `source_inventory.xlsx` — 원천 데이터 구조 분석서 (1교시)
2. `data_quality_plan.docx` — 데이터 품질관리 계획서 (1교시)
3. `preprocessing_design.docx` — 전처리 설계서 (2~5교시)
4. `labeling_guideline.docx` — 라벨링 기준서 (6교시)
5. `label_review.xlsx` — 라벨 검수표 (6교시)
6. `chunk_metadata_spec.xlsx` — 청크·메타데이터 명세서 (7교시)
7. `quality_assessment_report.docx` — 품질검증 결과보고서 (7교시)
8. `preprocessing_report.docx` — 통합 전처리 결과보고서 (8교시)
9. `dataset_specification.docx` — 데이터셋 명세서 (8교시)

## 6. 다음 단계 (Day 04 · ETL 인수인계)
- **전달 대상**: 대표 통합 4종 원천 결과(`documents.jsonl`, `chunks.jsonl`, `extracted_tables.csv`, `excel_records.jsonl`, `images/chelsea.png`, `labels.csv`, `quality_report.json`, `preprocessing_manifest.json`)
- **제외 대상**: OCR, 합성 신호(`wave4.dat`), `phantom.raw.gz`, DICOM(`phantom_sc.dcm`), 영상(`motion.mp4`) 별도 시연 결과
- **후속 작업**: PostgreSQL·pgvector 적재 및 학습 데이터 연결 전, `review_required` 4개 항목(PDF 의미 검토, 이용조건, 라벨 충분성, 시연 데이터 제외 확인)에 대한 최종 승인 여부를 점검합니다.

## 7. 공식 참고 자료
- [Biber (CTAN 매뉴얼)](https://ctan.org/pkg/biber)
- [PyMuPDF 공식 문서](https://www.google.com/search?q=https%3A%2F%2Fpymupdf.readthedocs.io%2Fen%2Flatest%2F)
- [openpyxl 공식 문서](https://www.google.com/search?q=https%3A%2F%2Fopenpyxl.readthedocs.io%2F)
- [BeautifulSoup 공식 문서](https://www.google.com/search?q=https%3A%2F%2Fwww.crummy.com%2Fsoftware%2FBeautifulSoup%2Fbs4%2Fdoc%2F)
- [Tesseract OCR 문서](https://www.google.com/search?q=https%3A%2F%2Ftesseract-ocr.github.io%2Ftessdoc%2F)
- [OpenCV 공식 문서](https://www.google.com/search?q=https%3A%2F%2Fdocs.opencv.org%2F4.x%2F)
- [Matplotlib 공식 문서](https://www.google.com/search?q=https%3A%2F%2Fmatplotlib.org%2Fstable%2F)
- [NumPy fromfile 문서](https://www.google.com/search?q=https%3A%2F%2Fnumpy.org%2Fdoc%2Fstable%2Freference%2Fgenerated%2Fnumpy.fromfile.html)
- [pydicom 공식 문서](https://www.google.com/search?q=https%3A%2F%2Fpydicom.github.io%2Fpydicom%2Fstable%2F)
- [scikit-image `chelsea` 데이터셋 출처](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.chelsea)
