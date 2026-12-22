# 시스템 경로 조작 및 모듈 탐색 경로 추가용
# - sys : 상위 디렉터리 모듈 임포트 경로 등록용
import sys

# 운영체제 독립 파일 경로 처리용
# - Path : 현재 스크립트 기준 상위 루트 경로 계산용
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 청크 길이 분포 히스토그램 계산 및 커버리지 불리언 배열 생성용
# - np : 원문 문자별 포함 여부 배열 생성 및 히스토그램 구간 계산용
import numpy as np

# 7교시 청크 길이 시각화 저장용
# - plt : 청크 길이 분포 그림·축 객체 생성용
# - save_plot : 그래프 파일 저장 및 자원 정리용
from common.plotting import plt, save_plot

# 공통 경로·상수·입출력·검증·실행 래퍼 불러오기
# - CLASS_BY_ID : 라벨 번호와 클래스명 매핑 검증용
# - BIBER_HASH : 대표 PDF 원천 행 수 대조 기준 해시
# - sources_of : 유형별 필수 원천 목록 필터링용
# - assert_raw : 원천 파일 무결성 확인용
# - read_json, read_jsonl, read_csv : 선행 교시 산출물 로드용
# - write_json, write_jsonl, write_csv : 7교시 검증·청크 결과 저장용
# - standalone : 독립 실행 환경 구성 및 매니페스트 기록용
from common.runtime import *

"""
7교시 문서 청킹 및 통합 품질 검증 모듈
2·3교시 파싱 문서(PDF·HTML)를 고정 길이·중첩 기준으로 분할
원문 역추적·중복 ID·누락 문자·선행 교시 산출물 계약 여부를 일괄 검증
"""


def chunk_id(record, size, overlap, start, end):
    """문서 메타데이터와 구간 설정을 조합한 결정론적 SHA-256 청크 식별자 생성"""
    # 동일 원천·페이지·유형·구간·설정이 항상 같은 ID를 갖도록 구분자 기반 문자열 결합
    value = f"{record['source_sha256']}|{record['page_number']}|{record['content_type']}|{size}|{overlap}|{start}|{end}"
    return hashlib.sha256(value.encode()).hexdigest()


def chunk_text(record, size=350, overlap=50):
    """단일 문서 레코드를 지정 크기·중첩 기준으로 분할해 공백 전용 조각 제외 후 반환"""
    # bool이 int의 하위 타입인 점을 고려해 엄격한 정수 타입과 유효 범위 강제
    if (
        type(size) is not int
        or type(overlap) is not int
        or size <= 0
        or not 0 <= overlap < size
    ):
        raise ValueError("0 <= overlap < size 필요")
    text = record["text"]
    rows = []
    start = 0
    while start < len(text):
        before = start
        # TODO 20261222-A-07-01
        # 원문 끝을 넘지 않는 상한 계산으로 마지막 조각 슬라이스 범위 안전 보장
        end = min(start + size, len(text))
        # 원문 오프셋과 본문 일치 검증을 위해 공백을 포함한 원본 슬라이스 그대로 보존
        value = text[start:end]
        # END TODO 20261222-A-07-01

        # TODO 20261222-A-07-02
        # 판정 시점에만 공백을 제거해 value 원본 훼손 없이 의미 있는 문자 존재 여부 확인
        keep = bool(value.strip())
        # END TODO 20261222-A-07-02

        if keep:
            cid = chunk_id(record, size, overlap, start, end)
            rows.append(
                {
                    "chunk_id": cid,
                    "document_id": record["document_id"],
                    "source_file": record["source_file"],
                    "source_sha256": record["source_sha256"],
                    "page_number": record["page_number"],
                    "content_type": record["content_type"],
                    "parser": record["parser"],
                    "start_char": start,
                    "end_char": end,
                    "chunk_size": size,
                    "overlap": overlap,
                    "text": value,
                }
            )
        # 마지막 문자까지 도달한 경우 중첩 후퇴로 인한 무한 반복 방지
        if end == len(text):
            break

        # TODO 20261222-A-07-03
        # 공백 조각 제외 여부와 무관하게 중첩 폭만큼 되돌아가며 다음 구간 전진
        start = end - overlap
        # END TODO 20261222-A-07-03

        # 비정상 진행으로 인한 무한 루프 또는 범위 이탈 조기 차단
        if start <= before or start > end:
            raise ValueError(
                "20261222-A-07-03 · 다음 시작점이 전진하지 않거나 현재 끝을 넘습니다."
            )
    return rows


def key(r):
    """문서와 청크를 매칭하기 위한 복합 기본 키 튜플 반환"""
    return (r["document_id"], r["page_number"], r["content_type"])


def validate_chunks(documents, chunks, size=350, overlap=50):
    """청크 중복·공백·크기 초과·원문 역추적·ID 재계산·미포함 문자 여부를 전수 검사"""
    lookup = {key(r): r for r in documents}
    ids = set()
    errors = []
    # 문서 키 충돌 시 덮어쓰기로 인한 오검증 방지
    if len(lookup) != len(documents):
        errors.append("duplicate document key")
    covered = {k: np.zeros(len(r["text"]), dtype=bool) for k, r in lookup.items()}
    for c in chunks:
        k = key(c)
        r = lookup.get(k)
        a, b = c["start_char"], c["end_char"]
        t = c["text"]

        # TODO 20261222-A-07-04
        # 중복 ID·공백 전용·크기 초과를 중단 없이 누적 수집해 다중 오류 동시 파악
        if c["chunk_id"] in ids:
            errors.append("duplicate chunk_id")
        ids.add(c["chunk_id"])
        if not t.strip() or len(t) > size:
            errors.append("empty or oversized chunk")
        # END TODO 20261222-A-07-04

        # TODO 20261222-A-07-05
        # 원문 존재·해시 일치·비불리언 정수 인덱스·구간 경계·문자열 일치를 단락 평가로 검증
        valid = (
            r is not None
            and c["source_sha256"] == r["source_sha256"]
            and type(a) is int
            and type(b) is int
            and 0 <= a < b <= len(r["text"])
            and r["text"][a:b] == t
        )
        # END TODO 20261222-A-07-05

        # 역추적 실패 청크는 이후 ID 재계산·커버리지 마킹 시 예외 및 오탐 유발하므로 건너뜀
        if not valid:
            errors.append("source trace mismatch")
            continue

        # TODO 20261222-A-07-06
        # 현재 실행 설정과 원문 메타데이터 기준으로 ID·파서·파일명 변조 여부 재검증
        expected_id = chunk_id(r, size, overlap, a, b)
        if (
            c["chunk_id"] != expected_id
            or c["chunk_size"] != size
            or c["overlap"] != overlap
            or c["source_file"] != r["source_file"]
            or c["parser"] != r["parser"]
        ):
            errors.append("metadata or id mismatch")
        # END TODO 20261222-A-07-06

        covered[k][a:b] = True
    for k, r in lookup.items():
        # TODO 20261222-A-07-07
        # 공백 제외 문자가 단 한 번도 포함되지 않은 경우 문서당 1회만 누락 오류 기록
        if any(
            not seen and not ch.isspace() for seen, ch in zip(covered[k], r["text"])
        ):
            errors.append("uncovered text")
        # END TODO 20261222-A-07-07
    return errors


def plot_lengths(chunks, path, size, overlap):
    """청크 글자 수 분포를 히스토그램으로 시각화해 파일로 저장"""
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.hist(
        [len(c["text"]) for c in chunks],
        bins=np.linspace(0, size, 26),
        edgecolor="white",
    )
    ax.set(
        xlabel="Chunk length (characters)",
        ylabel="Count",
        title=f"Chunk size={size}, overlap={overlap} | n={len(chunks)}",
    )
    ax.grid(axis="y", alpha=0.25)
    save_plot(fig, path)


def validate_all(ctx, docs, chunks, excel, images, labels, table_rows):
    """2~6교시 산출물과 7교시 청크 전체의 스키마·커버리지·계약 조건 통합 검증"""
    cfg = ctx["cfg"]
    errors = validate_chunks(docs, chunks, cfg["chunk_size"], cfg["overlap"])
    sources = {s["sha256"]: s for s in ctx["sources"] if s["required"]}
    # 빈 페이지는 자동 내보내기 대신 OCR·수동 검토 대상으로 격리
    if any(not r["text"].strip() for r in docs):
        errors.append("empty page: OCR/manual review required; not exported")
    expected_docs = {
        s["sha256"] for s in sources.values() if s["kind"] in ("pdf", "html")
    }
    if {r["source_sha256"] for r in docs} != expected_docs:
        errors.append("missing/unknown document source")
    for r in docs:
        s = sources.get(r["source_sha256"])
        if (
            not s
            or r["document_id"] != r["source_sha256"]
            or r["source_file"] != s["path"].name
        ):
            errors.append("document metadata mismatch")
        elif s["kind"] == "pdf" and (
            type(r["page_number"]) is not int or r["page_number"] < 1
        ):
            errors.append("invalid PDF page")
        elif s["kind"] == "html" and r["page_number"] is not None:
            errors.append("invalid HTML page")

    # PDF 실제 페이지 수와 파싱 레코드 페이지 번호의 1:1 대응 검증용
    # - pymupdf : 원천 PDF 실제 페이지 수 직접 조회용
    import pymupdf

    for s in sources_of(ctx, "pdf"):
        with pymupdf.open(s["path"]) as d:
            if sorted(
                r["page_number"] for r in docs if r["source_sha256"] == s["sha256"]
            ) != list(range(1, len(d) + 1)):
                errors.append("PDF page coverage mismatch")
    if expected_docs and not chunks:
        errors.append("no document chunks")
    if {r["source_sha256"] for r in excel} != {
        s["sha256"] for s in sources_of(ctx, "excel")
    }:
        errors.append("Excel source missing or unknown")
    if {r["source_sha256"] for r in images} != {
        s["sha256"] for s in sources_of(ctx, "image")
    }:
        errors.append("image source missing or unknown")
    if len(images) != len(labels) or {r["path"] for r in images} != {
        r["path"] for r in labels
    }:
        errors.append("image-label mismatch")
    by_path = {r["path"]: r for r in images}
    classes = CLASS_BY_ID
    for r in labels:
        # 미승인 후보 라벨 원칙(training_approved is False) 및 클래스 매핑 일관성 강제
        if (
            r["path"] not in by_path
            or r["source_sha256"] != by_path[r["path"]]["source_sha256"]
            or (r["class_id"] is not None and classes.get(r["class_id"]) != r["label"])
            or r["training_approved"] is not False
        ):
            errors.append("invalid label contract")
    for r in images:
        if r["shape"] != [cfg["image_size"]] * 2 + [3] or r["dtype"] != "uint8":
            errors.append("invalid image shape or dtype")
    # 대표 Biber PDF의 알려진 표 행 수(41) 회귀 검증
    if (
        any(s["sha256"] == BIBER_HASH for s in sources_of(ctx, "pdf"))
        and table_rows != 41
    ):
        errors.append("Biber table row count mismatch")
    assert_raw(ctx)
    reviews = [
        "PDF 읽기 순서·표 의미 확인",
        "원천 이용조건 및 활용 승인",
        "라벨/데이터셋 충분성 확인",
        "OCR·합성 신호·DICOM·영상은 별도 시연, 대표 통합 데이터 제외",
    ]
    result = {
        "pdf_pages": sum(r["content_type"] == "page_text" for r in docs),
        "html_documents": sum(r["content_type"] == "html_body" for r in docs),
        "document_records": len(docs),
        "chunks": len(chunks),
        "table_rows": table_rows,
        "excel_rows": len(excel),
        "images": len(images),
        "classes": len(
            {
                r["label"]
                for r in labels
                if r["label"] and r["review_status"] != "excluded"
            }
        ),
        "label_candidates": sum(
            bool(r["label"]) and r["review_status"] != "excluded" for r in labels
        ),
        "empty_chunks": sum(not c["text"].strip() for c in chunks),
        "trace_errors": len(errors),
        "raw_unchanged": True,
        "status": "failed" if errors else "review_required",
        "training_approved": False,
        "chunk_size": cfg["chunk_size"],
        "overlap": cfg["overlap"],
        "errors": errors,
        "review": reviews,
    }
    return result


def run(ctx, out, previous):
    """선행 교시 결과를 통합해 청킹·검증·리포트·시각화·설정 비교 파일 생성"""
    docs = read_jsonl(previous[2] / "pdf_pages.jsonl") + read_jsonl(
        previous[3] / "html_documents.jsonl"
    )
    excel = read_jsonl(previous[3] / "excel_records.jsonl")
    images = read_json(previous[5] / "image_manifest.json")
    labels = read_json(previous[6] / "label_manifest.json")
    table_rows = len(read_csv(previous[2] / "extracted_tables.csv"))
    size = ctx["cfg"]["chunk_size"]
    overlap = ctx["cfg"]["overlap"]
    chunks = [c for r in docs for c in chunk_text(r, size, overlap)]
    result = validate_all(ctx, docs, chunks, excel, images, labels, table_rows)
    result["ocr_demo_status"] = read_json(previous[4] / "ocr.json")["status"]
    write_json(out / "quality_report.json", result)
    checks = [
        (
            "DOC-001",
            "page/document coverage",
            "pass" if not result["errors"] else "review_failure_log",
        ),
        ("DOC-002", "reading order / semantics", "review_required"),
        (
            "META-001",
            "source metadata",
            "pass" if not result["errors"] else "review_failure_log",
        ),
        (
            "CHK-001/002",
            "non-empty, offsets, coverage",
            "pass" if not result["errors"] else "review_failure_log",
        ),
        (
            "IMG-001/LAB-001",
            "image/label contract",
            "pass" if not result["errors"] else "review_failure_log",
        ),
        ("REC-001", "source integrity", "pass"),
        ("APPROVAL", "data suitability & license", "review_required"),
    ]
    write_csv(out / "validation_results.csv", ["rule_id", "check", "status"], checks)
    # 검증 실패 시 불완전한 통합 산출물(documents·chunks)이 하류로 전파되는 것 차단
    if result["errors"]:
        raise ValueError("; ".join(result["errors"][:8]))
    write_jsonl(out / "documents.jsonl", docs)
    write_jsonl(out / "chunks.jsonl", chunks)
    plot_lengths(chunks, out / "figures/chunk_lengths.png", size, overlap)
    # 기본 난이도를 제외한 경우 청크 크기별 개수·길이 분포 비교표 추가 생성
    if ctx["cfg"]["level"] != "basic":
        comparison = []
        for sz, ov in [(200, 50), (350, 50), (500, 50)]:
            cc = [c for r in docs for c in chunk_text(r, sz, ov)]
            err = validate_chunks(docs, cc, sz, ov)
            if err:
                raise ValueError("비교 Chunk 검증 오류")
            comparison.append(
                [
                    sz,
                    ov,
                    len(cc),
                    min((len(c["text"]) for c in cc), default=0),
                    max((len(c["text"]) for c in cc), default=0),
                ]
            )
        write_csv(
            out / "chunk_comparison.csv",
            ["size", "overlap", "count", "min_length", "max_length"],
            comparison,
        )
    return result


if __name__ == "__main__":
    standalone(7)

"""
설계 평가
청킹·역추적·ID 재계산·커버리지 검증을 단일 모듈에 모아 데이터 유실 및 메타데이터 변조를 조기에 차단
검증 실패 시에도 quality_report.json과 validation_results.csv를 먼저 남겨 디버깅 근거를 보존하고 본 산출물 저장만 중단
원본 공백 보존과 공백 전용 조각 제외를 분리해 오프셋 정합성과 RAG 검색 품질을 동시에 확보
"""
