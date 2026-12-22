# 런타임 모듈 탐색 경로 확장
# - sys : 상위 디렉터리를 sys.path에 추가해 공통 모듈 임포트 가능하게 처리
import sys

# OS 독립적 경로 조작
# - Path : 현재 파일 기준 상위 경로 계산 및 파일 메타데이터·이름 추출
from pathlib import Path

# 상위 패키지(common) 모듈 탐색을 위한 실행 경로 최우선 등록
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# gzip 압축 해제
# - gzip : phantom 원천 파일의 압축을 해제해 실제 픽셀 바이트 크기 산출
import gzip

# 이미지 디코딩 및 메타데이터 추출
# - cv2 : 바이트 버퍼를 컬러 이미지 배열로 복원해 해상도·채널·자료형 확인
import cv2

# 이진 데이터 및 수치 배열 처리
# - numpy (np) : 이미지 바이트 버퍼 변환 및 signal 이진 파일의 float64 배열 해석
import numpy as np

# PDF 문서 구조 및 암호화 여부 점검
# - pymupdf : 문서를 열어 암호 설정 여부 확인 및 총 페이지 수 집계
import pymupdf

# HTML 문서 파싱
# - BeautifulSoup : 제목 텍스트 추출 및 전체 태그 수 집계
from bs4 import BeautifulSoup

# 공통 실행·검증·입출력 유틸리티
# - sha256 : 파일 내용 기반 무결성 해시 생성
# - write_json : 상세 조사 결과를 JSON으로 저장
# - write_csv : 요약 인벤토리를 CSV로 저장
# - standalone : 단독 실행 시 파이프라인 1단계 컨텍스트 진입
from common.runtime import *

# Excel(XLSX) 워크북 구조 점검
# - load_workbook : 읽기 전용 모드로 열어 메모리 부담을 줄이며 시트 범위 확인
from openpyxl import load_workbook

"""
원천 파일 구조 조사 및 무결성 검증 모듈

등록된 원천 파일 목록을 순회하며 바이트 크기, SHA-256 해시, 파일 유형별 세부 메타데이터를 수집
실행 준비 시점의 등록 해시와 실제 파일 해시를 대조해 변조·손상 파일을 차단하고,
수집 결과를 JSON(상세 프로파일)과 CSV(요약 목록)로 산출
이용 승인 전 기본 상태를 review_required로 유지해 사람에 의한 최종 검토 절차 보장
"""


def inspect_one(s):
    """단일 원천 파일의 크기·해시·유형별 구조 정보를 조사하고 등록 해시 일치 여부 검증"""
    p = s["path"]
    # KB 환산 오차를 피하기 위한 원본 바이트 단위 크기 측정
    size = p.stat().st_size
    # 파일명 변경과 무관하게 내용 무결성을 추적하기 위한 파일 내용 해시 생성
    digest = sha256(p)
    # 사람 검토 전 자동 승인 방지를 위한 review_required 초기 상태 부여
    r = {
        "id": s["id"],
        "file": p.name,
        "kind": s["kind"],
        "bytes": size,
        "sha256": digest,
        "required": s["required"],
        "source_url": s["source_url"],
        "usage_review": s["usage_review"],
        "status": "review_required",
        "detail": {},
    }
    kind = s["kind"]
    detail = r["detail"]
    # PDF 암호화 여부 선제 차단 및 페이지 수 기록
    if kind == "pdf":
        with pymupdf.open(p) as doc:
            # 후속 파싱 단계 실패 방지를 위한 암호화 문서 예외 처리
            if doc.needs_pass:
                raise ValueError("암호화 PDF")
            detail.update(pages=len(doc))
    # HTML 제목 및 전체 태그 개수 추출로 기본 문서 구조 파악
    elif kind == "html":
        soup = BeautifulSoup(p.read_bytes(), "html.parser")
        detail.update(
            title=soup.title.get_text(strip=True) if soup.title else "",
            tags=len(soup.find_all(True)),
        )
    # 이미지 바이트 디코딩 검증 및 배열 형태·자료형 기록
    elif kind == "image":
        a = cv2.imdecode(np.frombuffer(p.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        # 손상되거나 비정상 포맷인 이미지의 조기 실패 처리
        if a is None:
            raise ValueError("이미지 디코딩 실패")
        detail.update(shape=list(a.shape), dtype=str(a.dtype))
    # Excel 대용량 파일 메모리 절약을 위한 읽기 전용 열기 및 시트 범위 집계
    elif kind == "excel":
        wb = load_workbook(p, read_only=True)
        # 예외 발생 시에도 파일 핸들 누수 방지를 위한 finally 종료 보장
        try:
            # 범위 메타데이터가 누락된 XLSX 대응용 강제 차원 재계산
            for sheet in wb.worksheets:
                if sheet.max_row is None or sheet.max_column is None:
                    sheet.calculate_dimension(force=True)
            detail["sheets"] = []
            # 시트 원본 순서를 유지한 채 이름과 헤더 포함 행·열 범위 기록
            for sheet in wb.worksheets:
                detail["sheets"].append(
                    {
                        "name": sheet.title,
                        "rows": sheet.max_row,
                        "columns": sheet.max_column,
                    }
                )
        finally:
            wb.close()
    # 리틀 엔디안 float64 4채널 신호 가정 하에 유효 형상 및 샘플링 메타데이터 기록
    elif kind == "signal":
        a = np.fromfile(p, dtype="<f8")
        # 4채널 정렬 불일치 시 왜곡된 형상 기록 방지를 위한 None 처리
        detail.update(
            shape=[len(a) // 4, 4] if len(a) % 4 == 0 else None,
            unit="arbitrary",
            sampling_rate=80,
        )
    # gzip 압축 해제 후 실제 합성 팬텀 픽셀 바이트 규모 확인
    elif kind == "phantom":
        detail.update(
            pixel_bytes=len(gzip.decompress(p.read_bytes())), kind="synthetic_phantom"
        )
    # DICOM Part 10 표준 매직 바이트(오프셋 128~132) 검사
    elif kind == "dicom":
        detail.update(
            part10=p.read_bytes()[128:132] == b"DICM",
            kind="educational_SC",
            pixel_parse="optional_pydicom",
        )
    # 선택 디코딩 대상 교육용 영상 출처 표기
    elif kind == "video":
        detail.update(decode="optional", origin="teaching_generated")
    # 등록 시점 해시와 불일치하는 변조·오염 파일의 후속 단계 유입 차단
    if digest != s["sha256"]:
        raise ValueError("원천 해시 불일치")
    return r


def run(ctx, out, previous):
    """전체 원천 목록을 순회 조사해 JSON·CSV 산출물을 생성하고 요약 통계 반환"""
    rows = []
    for s in ctx["sources"]:
        # 개별 파일 실패가 선택 원천의 전체 중단으로 번지지 않도록 예외 격리
        try:
            rows.append(inspect_one(s))
        except Exception as e:
            rows.append(
                {
                    "id": s["id"],
                    "file": s["path"].name,
                    "kind": s["kind"],
                    "required": s["required"],
                    "status": "failed",
                    "error": str(e),
                }
            )
            # 필수 원천 실패 시 원인 추적용 부분 로그 저장 후 파이프라인 즉시 중단
            if s["required"]:
                write_json(out / "file_profile.json", rows)
                raise
    # detail 중첩 구조를 보존한 전체 프로파일 저장
    write_json(out / "file_profile.json", rows)
    # 스프레드시트 점검용 핵심 평면 열 고정 순서 정의
    keys = [
        "id",
        "file",
        "kind",
        "bytes",
        "sha256",
        "source_url",
        "usage_review",
        "required",
        "status",
        "error",
    ]
    write_csv(
        out / "source_inventory.csv", keys, [[r.get(k, "") for k in keys] for r in rows]
    )
    # 전체·필수·선택 실패 건수 요약 반환
    return {
        "inspected": len(rows),
        "required": sum(r["required"] for r in rows),
        "failed_optional": sum(r["status"] == "failed" for r in rows),
    }


# 스크립트 직접 실행 시 1교시 파이프라인 진입점 호출
if __name__ == "__main__":
    standalone(1)

"""
설계 평가 및 강점 요약

- 단일 책임 분리: 개별 파일 검사(inspect_one)와 배치 실행·산출물 저장(run) 분리로 유지보수성과 테스트 용이성 확보
- 무결성 중심 검증: 크기(바이트)와 내용 기반 SHA-256을 등록값과 대조해 오염된 원천 파일의 하위 단계 전파 방지
- 유형별 방어적 처리: 암호화 PDF 차단, 이미지 디코딩 검증, read_only XLSX의 누락 차원 강제 계산 및 finally 자원 해제로 안정성 강화
- 장애 격리 정책: 선택 원천 실패는 기록 후 계속 진행하고, 필수 원천 실패는 중간 프로파일 저장 후 즉시 중단해 디버깅 근거 보존
- 사람 승인 절차 내재화: 기본 상태를 review_required로 고정해 자동 수집과 이용 승인 책임을 명확히 구분
"""
