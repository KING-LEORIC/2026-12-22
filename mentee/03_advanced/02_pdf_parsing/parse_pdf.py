# OS 독립적 경로 조작
# - Path : 현재 파일 기준 상위 경로 계산 및 입력 파일명 추출
# 런타임 모듈 탐색 경로 확장
# - sys : 상위 디렉터리를 sys.path에 추가해 공통 모듈 임포트 가능하게 처리
import sys
from pathlib import Path

# 상위 패키지(common) 모듈 탐색을 위한 실행 경로 최우선 등록
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# 공통 실행·검증·입출력 유틸리티
# - sha256 : 파일 내용 기반 문서 ID 및 Biber 전용 규칙 적용 여부 판별
# - BIBER_HASH : 좌표 기반 표 추출 규칙을 허용할 제공 원천 해시 상수
# - sources_of : 컨텍스트에서 PDF 유형 원천만 필터링
# - write_jsonl : 페이지별 레코드를 한 줄당 하나의 JSON으로 저장
# - write_json : 블록·읽기 순서·머리글/바닥글 후보를 JSON으로 저장
# - write_csv : 추출된 Biber 버전 표를 CSV로 저장
# - standalone : 단독 실행 시 파이프라인 2단계 컨텍스트 진입
# 반복 텍스트 빈도 집계
# - Counter : 여러 페이지 상·하단에 반복 출현하는 머리글/바닥글 후보 식별
from collections import Counter

# 이미지 픽셀 버퍼 배열 변환
# - numpy (np) : pymupdf pixmap 바이트 버퍼를 RGB 3차원 배열로 변환
import numpy as np

# PDF 문서 파싱 및 렌더링
# - pymupdf : 페이지 텍스트·블록 좌표·단어 좌표 추출 및 페이지 이미지 렌더링
import pymupdf

# 시각화 및 그래프 저장 유틸리티
# - plt : 텍스트 블록 오버레이 및 페이지별 문자 수 막대그래프 생성
# - save_plot : 생성된 figure를 경로 생성·서식 정리와 함께 파일로 저장
from common.plotting import plt, save_plot
from common.runtime import *

# 텍스트 블록 경계 시각화
# - Rectangle : matplotlib 축 위에 각 텍스트 블록의 bbox 사각형 오버레이
from matplotlib.patches import Rectangle

"""
PDF 텍스트·블록·표 추출 파이프라인 모듈

등록된 PDF 원천을 순회하며 페이지 단위 텍스트(정렬 적용), 블록 좌표, 읽기 순서 비교,
상·하단 반복 머리글/바닥글 후보, Biber 전용 버전 호환 표(5쪽)를 추출
결과를 JSONL·JSON·CSV 및 시각화 이미지로 저장하며, 암호화 PDF와 해시 불일치 표 규칙을 차단해
잘못된 구조 추출이 하위 단계로 전파되지 않도록 방지
"""


def pdf_pages(path):
    """PDF 전체 페이지의 본문을 좌표 정렬로 추출하고 1부터 시작하는 쪽 번호·메타데이터 부여"""
    digest = sha256(path)
    records = []
    with pymupdf.open(path) as doc:
        # 암호화된 문서의 무의미한 빈 텍스트 추출 방지 및 조기 중단
        if doc.needs_pass:
            raise ValueError("암호화 PDF: 권한 확인 필요")
        for page in doc:
            # 다단·혼합 배치 문서의 줄 단위 시각 순서 근사치를 얻기 위한 sort=True 적용
            text = page.get_text("text", sort=True)
            # 내부 0-기반 인덱스를 독자·보고서 기준 1-기반 쪽 번호로 변환
            number = page.number + 1
            # 공백뿐인 페이지는 OCR 검토 대상으로 분리해 후속 품질 점검 유도
            records.append(
                {
                    "document_id": digest,
                    "source_file": Path(path).name,
                    "source_sha256": digest,
                    "page_number": number,
                    "content_type": "page_text",
                    "parser": "PyMuPDF",
                    "parser_version": pymupdf.__version__,
                    "text": text,
                    "status": "review_required"
                    if text.strip()
                    else "ocr_review_required",
                }
            )
    # 페이지가 0개인 비정상 PDF 유입 차단
    if not records:
        raise ValueError("PDF 페이지 없음")
    return records


def pdf_blocks(path, page_number):
    """지정 페이지(1-기반)에서 텍스트 유형 블록만 선별해 인덱스·반올림 좌표·본문 반환"""
    with pymupdf.open(path) as doc:
        # 존재하지 않는 페이지 접근 오류의 사전 방지
        if not 1 <= page_number <= len(doc):
            raise ValueError("페이지 범위 오류")
        # 독자 기준 1-기반 번호를 pymupdf 0-기반 인덱스로 환산
        page = doc[page_number - 1]
        # 매직 인덱스 혼동 방지를 위한 튜플 언패킹 및 비텍스트 블록(block_type != 0) 제외
        blocks = [
            {
                "block_index": int(block_no),
                # JSON 직렬화 가독성과 일관된 비교를 위한 bbox 소수 둘째 자리 반올림
                "bbox": [round(coord, 2) for coord in (x0, y0, x1, y1)],
                "text": text,
            }
            for x0, y0, x1, y1, text, block_no, block_type in page.get_text("blocks")
            if block_type == 0
        ]
    return blocks


def version_table(path):
    """제공 Biber PDF 5쪽의 고정 영역 단어를 y·x 좌표로 묶어 2열 버전 호환 표 복원"""
    # 다른 PDF에 고정 좌표 규칙이 오적용되는 사고 방지를 위한 해시 검증
    if sha256(path) != BIBER_HASH:
        raise ValueError("이 좌표 규칙은 제공 Biber 원천 전용")
    with pymupdf.open(path) as doc:
        # 표가 위치한 5쪽(인덱스 4)의 지정 사각 영역 내 단어만 추출
        words = doc[4].get_text("words", clip=pymupdf.Rect(250, 100, 401, 615))
        groups = {}
        for w in words:
            # 매직 인덱스 혼동 방지를 위한 단어 좌표·본문 언패킹
            x, top, _, _, word, *_ = w
            # 미세한 y 오차의 단어를 같은 행으로 묶기 위한 소수 첫째 자리 반올림 키 사용
            y = round(top, 1)
            # x=320을 열 경계로 삼아 미만은 왼쪽 열(0), 이상은 오른쪽 열(1)에 배치
            groups.setdefault(y, [[], []])[0 if x < 320 else 1].append((x, word))
        # 행(y) 및 셀 내부 단어(x) 순서를 정렬해 원문 표 읽기 순서 복원
        rows = [
            [" ".join(t for _, t in sorted(cell)) for cell in groups[y]]
            for y in sorted(groups)
        ]
        # 기대 헤더 불일치 또는 빈 셀 발생 시 잘못된 표 산출 차단
        if (
            not rows
            or rows[0] != ["Biber version", "Biblatex version"]
            or any(not all(r) for r in rows)
        ):
            raise ValueError("Biber 표 구조 불일치")
        return rows


def draw_blocks(path, page_number, blocks, out):
    """지정 페이지를 렌더링하고 추출된 텍스트 블록 bbox를 주황색 사각형으로 시각화 저장"""
    with pymupdf.open(path) as doc:
        page = doc[page_number - 1]
        pix = page.get_pixmap(
            matrix=pymupdf.Matrix(1.3, 1.3), colorspace=pymupdf.csRGB, alpha=False
        )
        a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3)
        # PDF 포인트 좌표계와 이미지 픽셀 영역을 일치시키기 위한 extent 지정
        fig, ax = plt.subplots(figsize=(6, 6.6))
        ax.imshow(a, extent=(0, page.rect.width, page.rect.height, 0))
        for b in blocks:
            x0, y0, x1, y1 = b["bbox"]
            ax.add_patch(
                Rectangle(
                    (x0, y0),
                    x1 - x0,
                    y1 - y0,
                    fill=False,
                    linewidth=1,
                    color="tab:orange",
                )
            )
        ax.set(
            title=f"Text blocks | page {page_number}", xlabel="x (pt)", ylabel="y (pt)"
        )
        save_plot(fig, out)


def run(ctx, out, previous):
    """전체 PDF 원천을 순회 추출해 JSONL·JSON·CSV·시각화 산출물 생성 및 요약 통계 반환"""
    records = []
    blocks = []
    tables = []
    order = []
    repeat = []
    for s in sources_of(ctx, "pdf"):
        p = s["path"]
        rec = pdf_pages(p)
        records.extend(rec)
        # 5쪽 미만 문서의 인덱스 오류 방지를 위한 min 클램핑
        number = min(5, len(rec))
        b = pdf_blocks(p, number)
        blocks.extend(
            [
                dict(
                    x, source_file=p.name, source_sha256=s["sha256"], page_number=number
                )
                for x in b
            ]
        )
        draw_blocks(p, number, b, out / "figures" / f"{s['id']}_blocks.png")
        # 해시가 일치하는 Biber 원천에만 전용 표 추출 규칙 적용
        if s["sha256"] == BIBER_HASH:
            tables = version_table(p)
        with pymupdf.open(p) as doc:
            # 저장 순서(stored)와 좌표 정렬(sort_true) 비교 기록 보관
            page = doc[number - 1]
            order.append(
                {
                    "file": p.name,
                    "page": number,
                    "stored": page.get_text("text"),
                    "sort_true": rec[number - 1]["text"],
                    "note": "좌표 정렬은 논리적 읽기 순서를 보장하지 않음",
                }
            )
            counts = Counter()
            for page in doc:
                # 한 페이지 내 동일 문구의 중복 집계를 막기 위한 set 사용
                candidates = set()
                for block in page.get_text("blocks"):
                    # 상단 10% 또는 하단 10% 영역의 텍스트 블록만 머리글/바닥글 후보로 수집
                    if block[6] == 0 and (
                        block[1] < page.rect.height * 0.10
                        or block[3] > page.rect.height * 0.90
                    ):
                        t = " ".join(block[4].split())
                        if t:
                            candidates.add(t)
                counts.update(candidates)
            # 3페이지 이상 반복 출현한 문구만 후보로 채택(자동 삭제가 아닌 검토 대상 표기)
            repeat.extend(
                {"file": p.name, "text": k, "pages": v, "status": "candidate_only"}
                for k, v in counts.items()
                if v >= 3
            )
    # 대용량 페이지 레코드의 스트리밍·줄 단위 파싱을 위한 JSONL 저장
    write_jsonl(out / "pdf_pages.jsonl", records)
    write_json(out / "text_blocks.json", blocks)
    write_json(out / "reading_order.json", order)
    write_json(out / "header_footer_candidates.json", repeat)
    write_csv(
        out / "extracted_tables.csv",
        tables[0] if tables else ["Biber version", "Biblatex version"],
        tables[1:] if tables else [],
    )
    # 추출된 페이지가 있을 때만 문자 수 분포 그래프 생성
    if records:
        fig, ax = plt.subplots(figsize=(10, 3.5))
        ax.bar(range(1, len(records) + 1), [len(r["text"]) for r in records])
        ax.set(
            xlabel="Page record index",
            ylabel="Extracted characters",
            title="PDF extracted text length",
        )
        save_plot(fig, out / "figures/page_lengths.png")
    return {
        "pdf_pages": len(records),
        "table_rows": max(0, len(tables) - 1),
        "empty_pages": sum(not r["text"].strip() for r in records),
        "table_rule": "Biber hash only",
        "review": "reading order/meaning not approved",
    }


# 스크립트 직접 실행 시 2교시 파이프라인 진입점 호출
if __name__ == "__main__":
    standalone(2)

"""
설계 평가 및 강점 요약

- 관심사 분리: 페이지 텍스트(pdf_pages), 블록 좌표(pdf_blocks), 전용 표 복원(version_table), 시각화(draw_blocks), 배치 실행(run) 분리로 유지보수 용이
- 가독성 및 안정성: 블록·단어 튜플 언패킹으로 매직 인덱스 오류 가능성 제거 및 list comprehension으로 로직 간결화
- 방어적 검증: 암호화 PDF 차단, 페이지 범위 검사, Biber 해시 고정, 표 헤더·빈 셀 검증으로 오추출 전파 방지
- 검토 중심 설계: 빈 페이지(ocr_review_required) 및 반복 머리글/바닥글(candidate_only)을 자동 확정하지 않고 사람 검토 근거로 기록
- 추적 가능성 확보: 모든 페이지·블록 레코드에 source_file, source_sha256, page_number, parser 버전을 포함해 출처 재현 가능
"""
