# 운영체제 독립 파일 경로 처리용
# - Path : 출력 폴더 및 매니페스트 경로 계산용
# 명령행 실행 인자 파싱용
# - argparse : --run 선택 인자 처리용
import argparse

# 표준 오류 출력 및 종료 코드 제어용
# - sys : 검증 실패 원인 출력 및 비정상 종료 처리용
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 공통 경로·해시·검증·입출력 유틸리티 불러오기
# - ROOT : 현재 난이도 기준 작업 루트 경로
# - FOLDERS : 1~8교시 디렉터리명 목록
# - context : 현재 원천·설정·지문 조회용
# - source_records : 카탈로그 원천 메타데이터 대조용
# - assert_raw : 원천 파일 무결성 확인용
# - label_hash : 검수표 버전 해시 대조용
# - sha256 : 단계별 매니페스트 단일 해시 검증용
# - file_hashes : 출력 폴더 전체 상대 경로·해시 계산용
# - safe_child : 경로 이탈 방지용 하위 경로 조합
# - read_json, read_jsonl : 매니페스트·품질 리포트·결과 건수 조회용
# - json : 검증 완료 요약 JSON 콘솔 출력용
from common.runtime import *

"""
8교시 통합 파이프라인 사후 검증 모듈
최종 산출물·원천 파일·과제 코드·검수표·1~7교시 단계 증빙의 해시를 교차 대조
품질 보고서와 실제 파일 건수가 일치하는지 확인해 변조 및 누락 탐지
"""


def verify(out):
    """지정 통합 실행 폴더의 산출물·원천·코드·검수표·선행 증빙 무결성 전수 검증"""
    # 과제 코드 완성·검수표·OCR 상태 검증용
    # - require_code : 미완성 TODO 잔존 여부 확인
    # - require_review : 6교시 검수표 입력 완료 확인
    # - code_signature : 실행 시점 과제 코드 해시 대조
    # - check_ocr : OCR 시연 상태 정책 적합성 확인
    from common.course_checks import (
        check_ocr,
        code_signature,
        require_code,
        require_review,
    )

    require_code()
    out = Path(out).resolve()
    m = read_json(out / "preprocessing_manifest.json")
    # 실패 상태이거나 오류가 기록된 실행 폴더의 배포 오용 방지
    if m["status"] != "review_required" or m["errors"]:
        raise ValueError("실패한 실행 또는 알 수 없는 상태")
    # stages/ 및 자기 자신(preprocessing_manifest.json)을 제외한 배포 파일 변조·누락 탐지
    if {
        k: v
        for k, v in file_hashes(out, ("preprocessing_manifest.json",)).items()
        if not k.startswith("stages/")
    } != m["outputs"]:
        raise ValueError("최종 산출물 변조/누락")
    ctx = context()
    # 절대 경로 대신 카탈로그 상대 경로·해시 기준으로 원천 변경 감지
    if m["sources"] != source_records(ctx):
        raise ValueError("원천 또는 경로 변경 감지")
    assert_raw(ctx)
    require_review(ctx)
    # 실행 이후 코드가 수정된 경우 이전 결과와의 불일치 경고 및 차단
    if m.get("practice_code_sha256") != code_signature():
        raise ValueError("과제 코드가 달라졌습니다. main.py를 다시 실행하세요.")
    if set(m["stages"]) != set("1234567"):
        raise ValueError("교시별 증빙이 누락됐습니다.")
    if ctx["fingerprint"] != m["fingerprint"]:
        raise ValueError("현재 원천/설정과 실행 결과가 다릅니다. 재실행 필요")
    if label_hash(ctx) != m["label_review_sha256"]:
        raise ValueError("현재 검수표와 결과의 검수표 버전이 다릅니다. 재실행 필요")
    # 1~7교시 각 매니페스트 및 내부 산출물 해시를 단계별로 재검증
    for k, s in m["stages"].items():
        p = safe_child(out, s["folder"])
        mf = p / "stage_manifest.json"
        stage = read_json(mf)
        if (
            sha256(mf) != s["manifest_sha256"]
            or file_hashes(p, ("stage_manifest.json",)) != stage["outputs"]
        ):
            raise ValueError(f"{k}교시 증빙 변경")
    q = read_json(out / "quality_report.json")
    # 매니페스트 기록과 실제 품질 리포트·JSONL 레코드 수 일치 여부 확인
    if (
        q != m["quality"]
        or q["errors"]
        or len(read_jsonl(out / "documents.jsonl")) != q["document_records"]
        or len(read_jsonl(out / "chunks.jsonl")) != q["chunks"]
    ):
        raise ValueError("품질/건수 불일치")
    check_ocr({"status": q.get("ocr_demo_status")})
    if q["status"] != "review_required" or q["training_approved"] is not False:
        raise ValueError("최종 검토 상태를 확인하세요.")
    return {
        "status": "verified_review_required",
        "documents": q["document_records"],
        "chunks": q["chunks"],
        "images": q["images"],
        "production_approved": False,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run", help="실행 폴더 경로(생략 시 최신 성공 실행)")
    a = p.parse_args()
    # 실행 폴더 미존재와 검증 실패를 구분해 명확한 안내 메시지 및 종료 코드 반환
    try:
        # TODO 완료 여부 사전 확인용
        # - require_code : 미완성 코드로 인한 오검증 차단
        from common.course_checks import require_code

        require_code()
        parent = ROOT / FOLDERS[7] / "outputs"
        run = (
            Path(a.run)
            if a.run
            else safe_child(parent, read_json(parent / "latest.json")["run"])
        )
        print(json.dumps(verify(run), ensure_ascii=False, indent=2))
    except FileNotFoundError as e:
        print(
            f"검증할 결과를 찾지 못했습니다. main.py를 먼저 실행하세요. {e}",
            file=sys.stderr,
        )
        raise SystemExit(1)
    except Exception as e:
        print(f"검증 실패: {e}", file=sys.stderr)
        raise SystemExit(1)

"""
설계 평가
최종 산출물·원천·코드·검수표·단계별 증빙을 다층 해시로 대조해 파이프라인 무결성을 독립적으로 보증
--run 옵션과 latest.json 기본 조회를 모두 지원해 최신 결과뿐 아니라 과거 실행 이력 감사에도 재사용 가능
"""
