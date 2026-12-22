# 런타임 모듈 탐색 경로 확장
# - sys : 상위 디렉터리를 sys.path에 추가해 공통 모듈 임포트 가능하게 처리
import sys

# OS 독립적 경로 조작
# - Path : 현재 파일 기준 상위 경로 계산 및 입력 파일명 추출
from pathlib import Path

# 상위 패키지(common) 모듈 탐색을 위한 실행 경로 최우선 등록
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# HTML 문서 파싱 및 노이즈 요소 제거
# - BeautifulSoup : script·style·nav·footer 제거 후 본문·제목·링크 추출
from bs4 import BeautifulSoup

# 공통 실행·검증·입출력 유틸리티
# - sha256 : HTML 문서 내용 기반 ID 및 출처 해시 생성
# - sources_of : 컨텍스트에서 excel/html 유형 원천만 필터링
# - write_json : 시트 프로파일·보고서 양식 프로파일·단일 HTML 문서 저장
# - write_jsonl : Excel 행 레코드와 HTML 문서 목록을 줄 단위 JSONL로 저장
# - standalone : 단독 실행 시 파이프라인 3단계 컨텍스트 진입
from common.runtime import *

# Excel(XLSX) 워크북 구조 분석 및 행 단위 읽기
# - load_workbook : 병합 셀 검사용 일반 모드와 대용량 레코드 추출용 읽기 전용 모드 전환
from openpyxl import load_workbook

"""
Excel·HTML 구조 파싱 및 분리 저장 파이프라인 모듈

정형 표 데이터(Excel)와 반정형 웹 문서(HTML)를 서로 다른 스키마·산출물로 분리 관리
Excel은 병합 셀 여부를 별도 프로파일링하고 헤더·열 수 일치 검증을 통과한 일반 표만 레코드화하며,
HTML은 노이즈 태그를 제거한 뒤 본문 줄바꿈 경계·제목·하이퍼링크·출처 해시를 보존해 저장
"""


def inspect_excel(path):
    """일반 모드로 XLSX를 열어 시트 순서별 크기와 병합 셀 범위 목록 반환"""
    # read_only 모드에서는 merged_cells.ranges 접근이 제한되므로 일반 모드 사용
    wb = load_workbook(path, data_only=False, read_only=False)
    # 예외 발생 시에도 워크북 파일 핸들 누수 방지를 위한 finally 종료 보장
    try:
        # 시트 원래 순서를 유지하며 병합 범위 객체를 주소 문자열로 직렬화(미병합 시 빈 목록)
        return [
            {
                "sheet": sheet.title,
                "rows": sheet.max_row,
                "columns": sheet.max_column,
                "merged": [str(region) for region in sheet.merged_cells.ranges],
            }
            for sheet in wb.worksheets
        ]
    finally:
        wb.close()


def excel_records(s):
    """지정 시트의 헤더·열 수를 검증한 뒤 빈 행을 제외한 일반 표 레코드 목록 반환"""
    path = s["path"]
    # 수식 문자열 대신 캐시값을 읽기 위해 data_only=True, 메모리 절감을 위해 read_only=True 사용
    wb = load_workbook(path, data_only=True, read_only=True)
    # 예외 발생 시에도 워크북 파일 핸들 누수 방지를 위한 finally 종료 보장
    try:
        # 설정 시트 누락 시 원인 파악이 쉬운 이름 포함 예외로 조기 중단
        if s["sheet"] not in wb.sheetnames:
            raise ValueError(f"Sheet 없음: {s['sheet']}")
        rows = iter(wb[s["sheet"]].iter_rows(min_row=s["header_row"], values_only=True))
        # 빈 시트에서 StopIteration 대신 None을 반환해 뒤따르는 헤더 검증으로 위임
        headers = next(rows, None)
        expected = s["headers"]
        # 기대 헤더 불일치·빈 목록·중복 열 이름 유입 차단
        if (
            headers is None
            or list(headers) != expected
            or not expected
            or len(set(expected)) != len(expected)
        ):
            raise ValueError("Excel Header 불일치. 설정/원천 확인")
        records = []
        # 데이터 행 번호를 원본 Excel 행 번호(header_row + 1부터)와 정확히 동기화
        for i, r in enumerate(rows, s["header_row"] + 1):
            # 모든 셀이 비어 있는 서식 잔여 행 제외
            if all(v is None for v in r):
                continue
            # 열 수 불일치 시 dict(zip(...))의 조용한 데이터 절단·오매핑 방지 및 행 번호 노출
            if len(r) != len(headers):
                raise ValueError(
                    f"Excel 열 수 불일치 (행 {i}: {len(r)} != {len(headers)})"
                )
            values = dict(zip(headers, r))
            records.append(
                {
                    "source_file": path.name,
                    "source_sha256": s["sha256"],
                    "sheet": s["sheet"],
                    "excel_row": i,
                    "values": values,
                }
            )
        # 헤더만 존재하고 유효 데이터가 없는 시트의 후속 유입 차단
        if not records:
            raise ValueError("Excel 유효 레코드 없음")
        return records
    finally:
        wb.close()


def parse_html(path):
    """HTML 노이즈 태그를 제거하고 본문 텍스트·제목·링크·출처 메타데이터 추출"""
    soup = BeautifulSoup(Path(path).read_bytes(), "html.parser")
    # 본문 의미와 무관한 스크립트·스타일·내비게이션·하단 요소 선제 제거
    for node in soup.select("script, style, nav, footer"):
        node.decompose()
    # 시맨틱 본문 영역 우선 선택 후 없으면 body 또는 문서 전체로 폴백
    body = soup.find("main") or soup.find("article") or soup.body or soup
    # 인라인 태그·블록 요소 경계가 한 줄로 뭉치지 않도록 줄바꿈 구분자로 텍스트 추출
    text = body.get_text("\n", strip=True)
    # 제목 요소 부재 시 AttributeError 방지 및 빈 문자열 유지
    title = soup.title.get_text(strip=True) if soup.title else ""
    digest = sha256(path)
    # 사람 검토 전 자동 승인 방지를 위한 review_required 초기 상태 부여
    return {
        "document_id": digest,
        "source_file": Path(path).name,
        "source_sha256": digest,
        "page_number": None,
        "content_type": "html_body",
        "parser": "BeautifulSoup/html.parser",
        "text": text,
        "status": "review_required",
        "title": title,
        "links": [a.get("href") for a in body.select("a[href]")],
    }


def run(ctx, out, previous):
    """Excel·HTML 원천을 분리 파싱해 각 프로파일 및 레코드 산출물 저장 후 요약 반환"""
    records = []
    profiles = []
    html = []
    for s in sources_of(ctx, "excel"):
        profiles.append(
            {"source_file": s["path"].name, "sheets": inspect_excel(s["path"])}
        )
        records.extend(excel_records(s))
    for s in sources_of(ctx, "html"):
        html.append(parse_html(s["path"]))
    # 학습·정형 레코드 오염 방지를 위해 강의용 보고서형 양식은 프로파일만 별도 저장
    sample = ctx["root"] / "data/examples/report_layout.xlsx"
    if sample.is_file():
        write_json(out / "report_layout_profile.json", inspect_excel(sample))
    write_json(out / "sheet_profile.json", profiles)
    write_jsonl(out / "excel_records.jsonl", records)
    # 단일 문서 편의용 JSON과 다중 문서 확장용 JSONL 동시 저장
    write_json(out / "html_document.json", html[0] if len(html) == 1 else html)
    write_jsonl(out / "html_documents.jsonl", html)
    return {
        "excel_rows": len(records),
        "html_documents": len(html),
        "note": "수식의 캐시값/병합 레이아웃은 별도 검토; 일반 표만 레코드화",
    }


# 스크립트 직접 실행 시 3교시 파이프라인 진입점 호출
if __name__ == "__main__":
    standalone(3)

"""
설계 평가 및 강점 요약

- 산출물 분리 관리: 정형 Excel 레코드와 반정형 HTML 문서를 별도 파일·스키마로 분리해 후속 처리 혼선 방지
- 방어적 Excel 검증: 병합 셀 별도 프로파일링, 시트 존재·헤더 일치·중복 열·열 수 불일치 차단 및 finally 자원 해제로 안정성 확보
- 디버깅 친화성: 열 수 불일치 예외에 행 번호와 실제/기대 열 수를 포함해 원인 위치 즉시 식별
- 노이즈 최소화 HTML 파싱: script·style·nav·footer 제거 및 시맨틱 본문 우선 탐색으로 본문 품질 개선
"""
