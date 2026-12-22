# OS 독립적 경로 조작
# - Path : 입력 연습 파일 경로 및 별도 출력 폴더(practice_outputs) 지정
# JSON·JSONL 직렬화 및 런타임 경로 설정
# - sys : 현재 폴더·상위 폴더를 탐색 경로에 추가해 parse_documents·common 모듈 재사용
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

# 기존 3교시 파서 함수 재사용
# - inspect_excel : XLSX 시트별 크기 및 병합 셀 범위 프로파일링
# - parse_html : 노이즈 태그 제거 후 본문·제목·링크·해시 추출
# 공통 저장 유틸리티
# - sha256 : review.xlsx 출처 추적용 파일 해시 생성
# - write_json : 시트 프로파일 및 HTML 파싱 결과 JSON 저장
# - write_jsonl : 시트별 행 레코드 줄 단위 JSONL 저장
from common.runtime import sha256, write_json, write_jsonl

# Excel(XLSX) 읽기 전용 로드
# - load_workbook : 수식 캐시값 기준 행 단위 추출
from openpyxl import load_workbook
from parse_documents import inspect_excel, parse_html

"""
연습용 문서(bulletin.html, review.xlsx) 별도 파싱 스크립트

기존 파이프라인(outputs/)과 분리된 practice_outputs/ 폴더에 결과 저장
review.xlsx는 시트 구조(병합 셀 포함)를 먼저 기록하고, 시트별 1행을 헤더 후보로 삼아 레코드화
"""


def dump_excel_generic(path):
    """시트명·헤더를 고정하지 않고 XLSX 전체 시트의 1행 기준 레코드를 추출"""
    digest = sha256(path)
    wb = load_workbook(path, data_only=True, read_only=True)
    records = []
    try:
        for sheet_name in wb.sheetnames:
            rows = iter(wb[sheet_name].iter_rows(values_only=True))
            headers = next(rows, None)
            if not headers:
                continue
            # 빈 헤더 셀은 col_번호로 보정해 키 충돌 방지
            keys = [
                str(h).strip() if h is not None and str(h).strip() else f"col_{idx}"
                for idx, h in enumerate(headers, 1)
            ]
            for row_idx, row in enumerate(rows, 2):
                if all(v is None for v in row):
                    continue
                values = dict(zip(keys, row))
                records.append(
                    {
                        "source_file": path.name,
                        "source_sha256": digest,
                        "sheet": sheet_name,
                        "excel_row": row_idx,
                        "values": values,
                    }
                )
    finally:
        wb.close()
    return records


def main():
    docs_dir = Path(r"C:\workspace\2026-12\2026-12-22\practice_data\documents")
    out_dir = HERE / "practice_outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    html_path = docs_dir / "bulletin.html"
    xlsx_path = docs_dir / "review.xlsx"

    if html_path.is_file():
        write_json(out_dir / "bulletin_document.json", parse_html(html_path))
        print(f"HTML 저장 완료: {out_dir / 'bulletin_document.json'}")
    else:
        print(f"파일 없음: {html_path}")

    if xlsx_path.is_file():
        write_json(out_dir / "review_sheet_profile.json", inspect_excel(xlsx_path))
        records = dump_excel_generic(xlsx_path)
        write_jsonl(out_dir / "review_records.jsonl", records)
        print(
            f"Excel 저장 완료: {len(records)}행 -> {out_dir / 'review_records.jsonl'}"
        )
    else:
        print(f"파일 없음: {xlsx_path}")


if __name__ == "__main__":
    main()
