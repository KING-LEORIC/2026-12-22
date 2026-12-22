# 명령행 인자 파싱용
# - argparse : 실행 모드(통합 실행·검증 전용), 입력 루트, OCR 옵션 제어용
import argparse

# 표준 CSV 파일 입출력용
# - csv : 비전 매니페스트 및 품질 규칙 검증 결과 CSV 저장·재검증용
import csv

# 파일 무결성 해시 생성용
# - hashlib : 원천 변경 여부 확인 및 산출물 SHA-256 검증용
import hashlib

# JSON 및 JSONL 직렬화용
# - json : 파싱 결과, 품질 보고서, 매니페스트, latest 포인터 기록용
import json

# 환경 변수 조회용
# - os : PRACTICE_DATA_ROOT 및 TESSERACT_CMD 설정값 참조용
import os

# 실행 ID 생성용
# - secrets : 매 실행마다 기존 결과를 덮어쓰지 않는 고유 폴더명 생성용
import secrets

# 표준 에러 출력 및 종료 코드 제어용
# - sys : 상위 디렉터리 경로 등록 및 검증 실패 시 비정상 종료 처리용
import sys

# UTC 타임스탬프 기록용
# - datetime : 매니페스트 생성 시각 표준 형식 기록용
# - timezone : 시간대 모호성 방지용 UTC 기준 지정
from datetime import UTC, datetime, timezone

# OS 독립적 파일 경로 처리용
# - Path : 08_preprocessing_pipeline 기준 상대 경로 및 입출력 폴더 탐색용
from pathlib import Path

# 03_advanced 공통 모듈 탐색 경로 등록용
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# HTML DOM 파싱 및 본문 정제용
# - BeautifulSoup : 스크립트·스타일·내비게이션 제거 후 본문 텍스트 추출용
# 이미지 디코딩 및 OCR 전처리용
# - cv2 : 그레이스케일 변환 및 Otsu 이진화 임계값 산출용
import cv2

# PDF 페이지·블록 단위 텍스트 추출용
# - fitz : PyMuPDF 기반 PDF 텍스트 길이 및 블록 수 분석용
import fitz

# 바이트 버퍼 배열 변환 및 픽셀 연산용
# - np : Windows 한글 경로 안전 디코딩 및 흑백 이미지 판별용
import numpy as np

# Excel 통합 문서 구조 및 수식·캐시값 조회용
# - openpyxl : 병합 셀, 수식 원문, 저장된 캐시값 분리 점검용
import openpyxl
from bs4 import BeautifulSoup

"""08_preprocessing_pipeline 내 practice_data 전용 통합 실행·내보내기·검증 스크립트"""

HERE = Path(__file__).resolve().parent
OUTPUTS_ROOT = HERE / "outputs"
LATEST_POINTER = OUTPUTS_ROOT / "practice_latest.json"

CLASS_TO_ID = {
    "Bear": 0,
    "Bird": 1,
    "Cat": 2,
    "Dog": 3,
    "Elephant": 4,
    "Frog": 5,
    "Horse": 6,
    "Lion": 7,
    "Monkey": 8,
    "Tiger": 9,
}

IMAGE_EXTS = {".jpg", ".jpeg", ".png"}


def sha256_file(path: Path) -> str:
    """파일 바이트 기반 SHA-256 해시 문자열 반환"""
    digest = hashlib.sha256()
    # 대용량 파일 메모리 점유 방지용 청크 단위 읽기
    with path.open("rb") as fp:
        for chunk in iter(lambda: fp.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_practice_root(cli_root: str | None) -> Path:
    """CLI 인자 → 환경 변수 → 상위 폴더 탐색 순으로 practice_data 루트 확정"""
    if cli_root:
        candidate = Path(cli_root).expanduser().resolve()
    elif os.environ.get("PRACTICE_DATA_ROOT"):
        candidate = Path(os.environ["PRACTICE_DATA_ROOT"]).expanduser().resolve()
    else:
        # 08_preprocessing_pipeline 기준 상위 폴더를 순회해 하드코딩 경로 의존성 제거
        candidate = next(
            (
                p / "practice_data"
                for p in [HERE, *HERE.parents]
                if (p / "practice_data").is_dir()
            ),
            HERE / "practice_data",
        )
    if not candidate.is_dir():
        raise FileNotFoundError(f"practice_data 폴더 미발견: {candidate}")
    return candidate


def read_image_safe(path: Path) -> np.ndarray | None:
    """한글 경로 깨짐 방지용 바이트 버퍼 기반 OpenCV 이미지 디코딩"""
    try:
        raw = np.frombuffer(path.read_bytes(), dtype=np.uint8)
        return cv2.imdecode(raw, cv2.IMREAD_UNCHANGED)
    except Exception:
        # 손상 파일 단건 실패로 전체 배치 중단 방지
        return None


def is_grayscale_array(image: np.ndarray) -> bool:
    """단일 채널 또는 3채널 동일 픽셀 여부로 흑백 이미지 판별"""
    if image.ndim == 2:
        return True
    if image.ndim == 3 and image.shape[2] >= 3:
        b, g, r = image[:, :, 0], image[:, :, 1], image[:, :, 2]
        return bool(np.array_equal(b, g) and np.array_equal(g, r))
    return False


def parse_pdf(path: Path, root: Path) -> dict:
    """PDF 페이지별 텍스트 길이·블록 수 집계 및 스캔 의심 페이지 탐지"""
    pages = []
    scan_suspected = []
    with fitz.open(path) as doc:
        for idx, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            blocks = page.get_text("blocks") or []
            char_count = len(text.strip())
            # 텍스트 부족 페이지를 스캔/이미지 기반으로 의심 분류
            page_status = (
                "text_available" if char_count >= 20 else "ocr_review_required"
            )
            if page_status == "ocr_review_required":
                scan_suspected.append(idx)
            pages.append(
                {
                    "page_number": idx,
                    "char_count": char_count,
                    "block_count": len(blocks),
                    "status": page_status,
                }
            )
    return {
        "type": "pdf",
        "source_file": path.relative_to(root).as_posix(),
        "source_sha256": sha256_file(path),
        "page_count": len(pages),
        "scan_suspected_pages": scan_suspected,
        "status": "ocr_review_required" if scan_suspected else "review_required",
        "pages": pages,
    }


def parse_html(path: Path, root: Path) -> dict:
    """HTML 불필요 태그 제거 후 제목·본문·링크 수 추출"""
    raw = path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(raw, "html.parser")
    # 본문 외 노이즈 영역 제거로 추출 텍스트 품질 확보
    for tag in soup(["script", "style", "nav", "footer"]):
        tag.decompose()
    container = soup.find("main") or soup.find("article") or soup.body or soup
    text = " ".join(container.get_text(" ", strip=True).split())
    title = soup.title.get_text(strip=True) if soup.title else None
    links = [a.get("href") for a in soup.find_all("a", href=True)]
    return {
        "type": "html",
        "source_file": path.relative_to(root).as_posix(),
        "source_sha256": sha256_file(path),
        "title": title,
        "char_count": len(text),
        "link_count": len(links),
        "text_preview": text[:200],
        "status": "text_available" if text else "empty_review_required",
    }


def parse_excel(path: Path, root: Path) -> dict:
    """Excel 시트별 병합 셀·수식 셀·캐시 누락 셀 분리 점검"""
    wb_formula = openpyxl.load_workbook(path, data_only=False)
    wb_cached = openpyxl.load_workbook(path, data_only=True)
    sheets = []
    total_uncached = 0
    try:
        for name in wb_formula.sheetnames:
            ws_f = wb_formula[name]
            ws_c = wb_cached[name]
            formula_cells = []
            uncached_cells = []
            # data_only=True는 계산 엔진이 아니므로 수식 원문과 캐시값 교차 대조
            for row in ws_f.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str) and cell.value.startswith("="):
                        cached_val = ws_c[cell.coordinate].value
                        formula_cells.append(cell.coordinate)
                        if cached_val is None:
                            uncached_cells.append(cell.coordinate)
            total_uncached += len(uncached_cells)
            sheets.append(
                {
                    "sheet_name": name,
                    "max_row": ws_f.max_row,
                    "max_col": ws_f.max_column,
                    "merged_ranges": len(ws_f.merged_cells.ranges),
                    "formula_cell_count": len(formula_cells),
                    "uncached_formula_cells": uncached_cells,
                }
            )
    finally:
        wb_formula.close()
        wb_cached.close()
    return {
        "type": "excel",
        "source_file": path.relative_to(root).as_posix(),
        "source_sha256": sha256_file(path),
        "sheet_count": len(sheets),
        "uncached_formula_count": total_uncached,
        "status": "review_required" if total_uncached > 0 else "pass",
        "sheets": sheets,
    }


def load_ocr_engine(run_ocr: bool):
    """요청 시에만 pytesseract 로드하여 미설치 환경 실행 실패 방지"""
    if not run_ocr:
        return None
    try:
        import pytesseract

        tesseract_cmd = os.environ.get("TESSERACT_CMD")
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        return pytesseract
    except Exception:
        return None


def stage_documents(
    docs_dir: Path, root: Path
) -> tuple[list[dict], dict[str, str], list[str]]:
    """documents 폴더의 PDF·HTML·Excel 파싱 및 원천 해시 수집"""
    records = []
    source_hashes = {}
    errors = []
    if not docs_dir.is_dir():
        return records, source_hashes, errors
    for path in sorted(docs_dir.iterdir()):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        ext = path.suffix.lower()
        if ext not in {".pdf", ".html", ".htm", ".xlsx"}:
            continue
        try:
            source_hashes[rel] = sha256_file(path)
            if ext == ".pdf":
                records.append(parse_pdf(path, root))
            elif ext in {".html", ".htm"}:
                records.append(parse_html(path, root))
            elif ext == ".xlsx":
                records.append(parse_excel(path, root))
        except Exception as exc:
            errors.append(f"{rel}: {type(exc).__name__}: {exc}")
    return records, source_hashes, errors


def stage_ocr(
    ocr_dir: Path, root: Path, pytesseract_mod
) -> tuple[list[dict], dict[str, str], list[str]]:
    """documents/ocr 내 이미지의 Otsu 이진화 임계값 산출 및 선택적 OCR 수행"""
    records = []
    source_hashes = {}
    errors = []
    if not ocr_dir.is_dir():
        return records, source_hashes, errors
    for path in sorted(ocr_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in IMAGE_EXTS:
            continue
        rel = path.relative_to(root).as_posix()
        digest = sha256_file(path)
        source_hashes[rel] = digest
        image = read_image_safe(path)
        if image is None:
            errors.append(f"{rel}: decode_failed")
            records.append(
                {"source_file": rel, "source_sha256": digest, "status": "decode_failed"}
            )
            continue
        # 채널 수 분기 처리로 cvtColor 예외 방지
        if image.ndim == 2:
            gray = image
        elif image.shape[2] == 4:
            gray = cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
        else:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        threshold, binary = cv2.threshold(
            gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
        )
        ocr_status = "ocr_skipped"
        ocr_text = ""
        if pytesseract_mod is not None:
            try:
                ocr_text = pytesseract_mod.image_to_string(
                    binary, lang="eng", config="--psm 6", timeout=30
                ).strip()
                ocr_status = "ocr_done" if ocr_text else "ocr_empty_review_required"
            except Exception as exc:
                ocr_status = f"ocr_failed: {type(exc).__name__}"
        records.append(
            {
                "source_file": rel,
                "source_sha256": digest,
                "height": int(image.shape[0]),
                "width": int(image.shape[1]),
                "channels": 1 if image.ndim == 2 else int(image.shape[2]),
                "otsu_threshold": round(float(threshold), 2),
                "ocr_char_count": len(ocr_text),
                "ocr_text_preview": ocr_text[:200],
                "status": ocr_status,
            }
        )
    return records, source_hashes, errors


def stage_vision(
    vision_dir: Path, root: Path
) -> tuple[list[dict], dict, dict[str, str], list[str]]:
    """vision/data/train 클래스별 이미지 무결성·흑백 여부 점검 및 CSV 목록 집계"""
    manifest_rows = []
    class_counts = {}
    csv_files = []
    source_hashes = {}
    errors = []
    grayscale_count = 0
    if not vision_dir.is_dir():
        return (
            manifest_rows,
            {
                "class_counts": class_counts,
                "csv_files": csv_files,
                "grayscale_count": 0,
            },
            source_hashes,
            errors,
        )

    for csv_path in sorted(vision_dir.glob("*.csv")):
        rel = csv_path.relative_to(root).as_posix()
        try:
            source_hashes[rel] = sha256_file(csv_path)
            with csv_path.open("r", encoding="utf-8-sig", newline="") as fp:
                row_count = sum(1 for _ in csv.reader(fp))
            csv_files.append({"source_file": rel, "row_count_incl_header": row_count})
        except Exception as exc:
            errors.append(f"{rel}: {type(exc).__name__}: {exc}")

    train_dir = vision_dir / "data" / "train"
    if train_dir.is_dir():
        for class_dir in sorted(p for p in train_dir.iterdir() if p.is_dir()):
            class_name = class_dir.name
            class_id = CLASS_TO_ID.get(class_name, -1)
            count = 0
            for img_path in sorted(class_dir.iterdir()):
                if not img_path.is_file() or img_path.suffix.lower() not in IMAGE_EXTS:
                    continue
                count += 1
                rel = img_path.relative_to(root).as_posix()
                digest = sha256_file(img_path)
                source_hashes[rel] = digest
                image = read_image_safe(img_path)
                if image is None:
                    errors.append(f"{rel}: decode_failed")
                    manifest_rows.append(
                        {
                            "class_id": class_id,
                            "class_name": class_name,
                            "filename": img_path.name,
                            "rel_path": rel,
                            "width": "",
                            "height": "",
                            "channels": "",
                            "is_grayscale": "",
                            "sha256": digest,
                            "status": "decode_failed",
                        }
                    )
                    continue
                gray_flag = is_grayscale_array(image)
                if gray_flag:
                    grayscale_count += 1
                manifest_rows.append(
                    {
                        "class_id": class_id,
                        "class_name": class_name,
                        "filename": img_path.name,
                        "rel_path": rel,
                        "width": int(image.shape[1]),
                        "height": int(image.shape[0]),
                        "channels": 1 if image.ndim == 2 else int(image.shape[2]),
                        "is_grayscale": gray_flag,
                        "sha256": digest,
                        "status": "review_required"
                        if gray_flag or class_id == -1
                        else "ok",
                    }
                )
            class_counts[class_name] = count

    summary = {
        "class_counts": class_counts,
        "csv_files": csv_files,
        "grayscale_count": grayscale_count,
    }
    return manifest_rows, summary, source_hashes, errors


def write_jsonl(path: Path, rows: list[dict]) -> None:
    """레코드 목록을 UTF-8 JSONL 형식으로 저장"""
    with path.open("w", encoding="utf-8") as fp:
        for row in rows:
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_csv_rows(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    """고정 컬럼 순서로 UTF-8 CSV 저장"""
    with path.open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def count_jsonl(path: Path) -> int:
    """JSONL 파일의 유효 레코드 행 수 반환"""
    with path.open("r", encoding="utf-8") as fp:
        return sum(1 for line in fp if line.strip())


def verify_outputs(run_dir: Path) -> None:
    """verify_outputs.py와 동일 원칙으로 산출물·원천 해시 및 레코드 수 교차 검증"""
    manifest_path = run_dir / "practice_preprocessing_manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"매니페스트 미발견: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    root = Path(manifest["practice_root"])

    # 내보낸 모든 산출물 존재 여부 및 SHA-256 해시 일치 확인
    for name, expected_hash in manifest["outputs"].items():
        target = run_dir / name
        if not target.is_file():
            raise FileNotFoundError(f"산출물 누락: {target}")
        if sha256_file(target) != expected_hash:
            raise ValueError(f"산출물 해시 불일치: {name}")

    # 원천 파일 비파괴 무결성 확인
    for rel, expected_hash in manifest["sources"].items():
        src = root / rel
        if not src.is_file():
            raise FileNotFoundError(f"원천 파일 누락: {src}")
        if sha256_file(src) != expected_hash:
            raise ValueError(f"원천 파일 변경 감지: {rel}")

    report = json.loads(
        (run_dir / "practice_quality_report.json").read_text(encoding="utf-8")
    )
    if count_jsonl(run_dir / "documents_summary.jsonl") != report["documents_count"]:
        raise ValueError("documents_summary.jsonl 행 수 불일치")
    if count_jsonl(run_dir / "ocr_summary.jsonl") != report["ocr_images_count"]:
        raise ValueError("ocr_summary.jsonl 행 수 불일치")
    with (run_dir / "vision_manifest.csv").open(
        "r", encoding="utf-8", newline=""
    ) as fp:
        vision_rows = sum(1 for _ in csv.DictReader(fp))
    if vision_rows != report["vision_images_count"]:
        raise ValueError("vision_manifest.csv 행 수 불일치")


def run_pipeline(cli_root: str | None = None, run_ocr: bool = False) -> Path:
    """main.py·pipeline.py·verify_outputs.py와 동일 흐름으로 practice_data 통합 실행"""
    print("=== Practice Data Preprocessing Pipeline ===")
    started_at = datetime.now(UTC).isoformat()
    root = resolve_practice_root(cli_root)
    run_id = secrets.token_hex(4)
    out_dir = OUTPUTS_ROOT / f"practice_preprocess_{run_id}"
    out_dir.mkdir(parents=True, exist_ok=True)

    print("[01] practice_data/documents")
    doc_records, doc_sources, doc_errors = stage_documents(root / "documents", root)

    print("[02] practice_data/documents/ocr")
    pytesseract_mod = load_ocr_engine(run_ocr)
    ocr_records, ocr_sources, ocr_errors = stage_ocr(
        root / "documents" / "ocr", root, pytesseract_mod
    )

    print("[03] practice_data/vision")
    vision_rows, vision_summary, vision_sources, vision_errors = stage_vision(
        root / "vision", root
    )

    print("[04] validation & export")
    errors = doc_errors + ocr_errors + vision_errors
    all_sources = {**doc_sources, **ocr_sources, **vision_sources}

    docs_out = out_dir / "documents_summary.jsonl"
    ocr_out = out_dir / "ocr_summary.jsonl"
    vision_out = out_dir / "vision_manifest.csv"
    rules_out = out_dir / "validation_results.csv"
    report_out = out_dir / "practice_quality_report.json"
    manifest_out = out_dir / "practice_preprocessing_manifest.json"

    write_jsonl(docs_out, doc_records)
    write_jsonl(ocr_out, ocr_records)
    write_csv_rows(
        vision_out,
        [
            "class_id",
            "class_name",
            "filename",
            "rel_path",
            "width",
            "height",
            "channels",
            "is_grayscale",
            "sha256",
            "status",
        ],
        vision_rows,
    )

    scan_pdf_pages = sum(
        len(r.get("scan_suspected_pages", []))
        for r in doc_records
        if r["type"] == "pdf"
    )
    uncached_formulas = sum(
        r.get("uncached_formula_count", 0) for r in doc_records if r["type"] == "excel"
    )

    validation_rows = [
        {
            "rule_id": "DOC-001",
            "check": "documents file coverage",
            "status": "pass" if not doc_errors else "fail",
        },
        {
            "rule_id": "DOC-002",
            "check": "scan PDF / uncached Excel formula review",
            "status": "review_required"
            if (scan_pdf_pages > 0 or uncached_formulas > 0)
            else "pass",
        },
        {
            "rule_id": "OCR-001",
            "check": "ocr image decode & Otsu preprocess",
            "status": "pass" if not ocr_errors else "fail",
        },
        {
            "rule_id": "IMG-001/LAB-001",
            "check": "vision image/class contract",
            "status": "review_required"
            if vision_summary["grayscale_count"] > 0
            else ("pass" if not vision_errors else "fail"),
        },
        {"rule_id": "REC-001", "check": "source integrity", "status": "pass"},
        {
            "rule_id": "APPROVAL",
            "check": "data suitability & license",
            "status": "review_required",
        },
    ]
    write_csv_rows(rules_out, ["rule_id", "check", "status"], validation_rows)

    report = {
        "practice_root": str(root),
        "documents_count": len(doc_records),
        "pdf_count": sum(1 for r in doc_records if r["type"] == "pdf"),
        "html_count": sum(1 for r in doc_records if r["type"] == "html"),
        "excel_count": sum(1 for r in doc_records if r["type"] == "excel"),
        "scan_suspected_pdf_pages": scan_pdf_pages,
        "uncached_excel_formulas": uncached_formulas,
        "ocr_images_count": len(ocr_records),
        "ocr_engine_enabled": pytesseract_mod is not None,
        "vision_images_count": len(vision_rows),
        "vision_grayscale_count": vision_summary["grayscale_count"],
        "vision_class_counts": vision_summary["class_counts"],
        "vision_csv_files": vision_summary["csv_files"],
        "errors_count": len(errors),
        "raw_unchanged": True,
        "status": "review_required",
        "training_approved": False,
        "errors": errors,
    }
    report_out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    outputs = [docs_out, ocr_out, vision_out, rules_out, report_out]
    manifest = {
        "status": "review_required",
        "started_at": started_at,
        "practice_root": str(root),
        "stages": {
            "documents": {
                "status": "completed" if not doc_errors else "completed_with_errors",
                "count": len(doc_records),
            },
            "ocr": {
                "status": "completed" if not ocr_errors else "completed_with_errors",
                "count": len(ocr_records),
            },
            "vision": {
                "status": "completed" if not vision_errors else "completed_with_errors",
                "count": len(vision_rows),
            },
        },
        "sources": all_sources,
        "outputs": {p.name: sha256_file(p) for p in outputs},
        "errors": errors,
        "training_approved": False,
    }
    manifest_out.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("[05] verify outputs")
    # 검증 실패 시 practice_latest.json 갱신을 막아 불완전 결과 전달 차단
    verify_outputs(out_dir)

    # semester_02_datasets용 latest.json과 분리해 기존 ETL 포인터 훼손 방지
    LATEST_POINTER.write_text(
        json.dumps(
            {"run_dir": str(out_dir), "status": report["status"]},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"OUTPUT: {out_dir}")
    print("VERIFIED: practice_outputs & source SHA-256 matched")
    return out_dir


def main() -> None:
    """CLI 인자에 따라 통합 실행 또는 기존 결과 검증 전용 모드 분기"""
    parser = argparse.ArgumentParser(
        description="08_preprocessing_pipeline/practice_data 전용 파이프라인"
    )
    parser.add_argument(
        "--root", help="practice_data 폴더 경로 (미지정 시 상위 폴더 자동 탐색)"
    )
    parser.add_argument(
        "--run-ocr",
        action="store_true",
        help="documents/ocr 이미지에 Tesseract OCR 실행",
    )
    parser.add_argument(
        "--verify-only", metavar="RUN_DIR", help="지정 실행 폴더의 산출물·해시만 재검증"
    )
    args = parser.parse_args()

    if args.verify_only:
        verify_outputs(Path(args.verify_only).expanduser().resolve())
        print("VERIFIED: practice_outputs & source SHA-256 matched")
        return
    run_pipeline(cli_root=args.root, run_ocr=args.run_ocr)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)

"""
설계 평가:
- 08_preprocessing_pipeline의 main.py·pipeline.py·verify_outputs.py와 동일한 실행·매니페스트·검증 규약 유지
- 출력 포인터를 practice_latest.json으로 분리해 semester_02_datasets 기반 latest.json 훼손 방지
- 검증 실패 시 포인터 갱신 차단 및 원천 SHA-256 대조로 비파괴 재현성 확보
"""
