# 파일·디렉터리 복사 처리용
# - shutil : 일반 파일 메타데이터 보존 복사 및 하위 트리 일괄 복사용
import shutil

# 시스템 경로 조작 및 표준 오류 출력용
# - sys : 상위 디렉터리 모듈 임포트 경로 등록 및 실패 로그 출력용
import sys

# 운영체제 독립 파일 경로 처리용
# - Path : 루트·출력 디렉터리 경로 계산 및 상대 경로 변환용
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 파이프라인 산출물 건수 막대 그래프 저장용
# - plt : 단계별 산출물 건수 그림·축 객체 생성용
# - save_plot : 그래프 파일 저장 및 자원 정리용
from common.plotting import plt, save_plot

# 공통 경로·실행·해시·입출력 유틸리티 불러오기
# - ROOT : 현재 난이도 기준 작업 루트 경로
# - FOLDERS : 1~8교시 디렉터리명 목록
# - tempfile : 실행별 고유 통합 출력 폴더 생성용
# - now : UTC ISO 실행 시각 기록용
# - execute_stage : 선행 교시 함수 동일 조건 재실행 래퍼
# - context : 설정·원천·지문 컨텍스트 구성용
# - source_records : 카탈로그 원천 메타데이터 목록 생성용
# - label_hash : 라벨 검수표 SHA-256 해시 계산용
# - sha256 : 단계별 매니페스트 단일 파일 해시 계산용
# - file_hashes : 출력 폴더 내 파일 전체 상대 경로·해시 수집용
# - assert_raw : 원천 파일 무결성 불변 확인용
# - read_json, write_json : 매니페스트·품질 리포트 입출력용
# - json : 최종 품질 결과 콘솔 출력용
from common.runtime import *

"""
8교시 통합 전처리 파이프라인 모듈
1~7교시 함수를 동일 설정·원천으로 처음부터 재실행해 단계별 증빙 보존
품질검증 통과(review_required, errors=[]) 시에만 최종 산출물과 그래프를 내보내고 해시 매니페스트 기록
"""

EXPORT = {
    2: ["extracted_tables.csv", "text_blocks.json"],
    3: ["excel_records.jsonl", "sheet_profile.json"],
    5: ["images", "image_manifest.json"],
    6: ["labels.csv", "label_manifest.json"],
    7: [
        "documents.jsonl",
        "chunks.jsonl",
        "quality_report.json",
        "validation_results.csv",
    ],
}


def export_results(previous, out):
    """단계별 산출물 중 배포 대상 파일과 이미지 디렉터리를 최종 통합 폴더로 복사"""
    for n, names in EXPORT.items():
        for name in names:
            src = previous[n] / name
            # 이미지 산출물이 없는 경우에도 후속 도구가 경로 오류 없이 동작하도록 빈 폴더 생성
            if not src.exists() and name == "images":
                (out / name).mkdir(exist_ok=True)
                continue
            # TODO 20261222-A-08-01
            # 원본 증빙(stages/) 보존을 위해 이동 대신 복사하고 디렉터리 여부에 따라 복사 함수 분기
            if src.is_dir():
                shutil.copytree(src, out / name)
            else:
                shutil.copy2(src, out / name)
            # END TODO 20261222-A-08-01


def run_pipeline(root=ROOT, output_root=None):
    """1~7교시 전 과정을 재실행하고 검증 통과 시 최종 산출물·그래프·매니페스트 생성"""
    root = Path(root).resolve()
    parent = Path(output_root or root / FOLDERS[7] / "outputs")
    parent.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="preprocess_", dir=parent))
    m = {
        "status": "failed",
        "started_at": now(),
        "stages": {},
        "errors": [],
        "training_approved": False,
    }
    # 실패한 실행이 최신 성공 포인터로 남아 verify_outputs·후속 단계에 노출되는 것 방지
    (parent / "latest.json").unlink(missing_ok=True)
    try:
        # 과제 코드·검수표 무결성 사전 검증용
        # - code_signature : 실행 전후 과제 코드 변조 여부 대조용 해시 생성
        # - require_code : 미완성 TODO 잔존 여부 사전 차단
        # - require_review : 6교시 라벨 검수표 필수 입력 완료 확인
        from common.course_checks import code_signature, require_code, require_review

        require_code(root=root)
        m["practice_code_sha256"] = code_signature(root)
        ctx = context(root)
        m["fingerprint"] = ctx["fingerprint"]
        m["sources"] = source_records(ctx)
        m["label_review_sha256"] = label_hash(ctx)
        m["config"] = ctx["cfg"]
        previous = {}
        require_review(ctx)
        print("=== Multi-format Data Preprocessing Pipeline ===")
        for n in range(1, 8):
            stage_out = out / "stages" / FOLDERS[n - 1]
            print(f"[{n:02}] {FOLDERS[n - 1]}", flush=True)
            # TODO 20261222-A-08-02
            # 각 교시 결과를 stages/ 하위에 격리 저장해 재현성과 감사 추적성 확보
            result = execute_stage(ctx, n, stage_out, previous)
            # END TODO 20261222-A-08-02
            previous[n] = stage_out
            m["stages"][str(n)] = {
                "folder": stage_out.relative_to(out).as_posix(),
                "status": "completed",
                "manifest_sha256": sha256(stage_out / "stage_manifest.json"),
            }
        result = read_json(previous[7] / "quality_report.json")
        # TODO 20261222-A-08-03
        # 검토 필요 상태이면서 오류 목록이 정확히 비어 있을 때만 내보내기 허용(엄격 비교)
        if result["status"] != "review_required" or result["errors"] != []:
            raise ValueError(
                f"품질검증 실패(status={result['status']}, errors={len(result['errors'])}): export 금지"
            )
        # END TODO 20261222-A-08-03
        # 실행 도중 코드·원천·검수표 변경 시 불일치 산출물 배포 차단
        if code_signature(root) != m["practice_code_sha256"]:
            raise ValueError("실행 중 과제 코드 변경 · 8교시 재실행 필요")
        assert_raw(ctx)
        if label_hash(ctx) != m["label_review_sha256"]:
            raise ValueError("검수표 변경 감지")
        export_results(previous, out)
        fig, ax = plt.subplots(figsize=(9, 3.7))
        ax.bar(
            ["PDF pages", "HTML docs", "Excel records", "Image files", "Chunks"],
            [
                result[k]
                for k in [
                    "pdf_pages",
                    "html_documents",
                    "excel_rows",
                    "images",
                    "chunks",
                ]
            ],
        )
        ax.set(ylabel="Count (different units)", title="Day03 pipeline outputs")
        ax.bar_label(ax.containers[0])
        save_plot(fig, out / "figures/pipeline_counts.png")
        shutil.copy2(
            previous[7] / "figures/chunk_lengths.png", out / "figures/chunk_lengths.png"
        )
        # TODO 20261222-A-08-04
        # stages/ 증빙은 교시별 매니페스트로 별도 검증하므로 최종 배포 산출물 해시만 분리 기록
        m["outputs"] = {
            relative: digest
            for relative, digest in file_hashes(out).items()
            if not relative.startswith("stages/")
        }
        # END TODO 20261222-A-08-04
        m.update(
            status=result["status"],
            quality=result,
            export_policy="review candidates only; not approved for training or production",
        )
        print("[08] validation & export")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        print("OUTPUT:", out)
    except Exception as e:
        m["errors"].append(f"{type(e).__name__}: {e}")
        print("FAILED:", out, file=sys.stderr)
        raise
    finally:
        # 성공·실패 여부와 무관하게 감사 로그용 최종 매니페스트 항상 기록
        m["finished_at"] = now()
        write_json(out / "preprocessing_manifest.json", m)
    # 모든 검증·매니페스트 기록이 끝난 뒤에만 latest.json 갱신
    write_json(parent / "latest.json", {"run": out.name})
    return out, result


"""
설계 평가
실행 전 latest.json을 제거하고 성공 시에만 갱신해 실패 산출물이 하류로 유입되는 위험 차단
실행 중 코드·원천·검수표 해시 불변성을 재검사해 결과와 증빙의 시점 불일치 방지
단계별 증빙(stages/)과 최종 배포 해시(outputs)를 분리 관리해 verify_outputs.py의 다층 검증 구조 지원
"""
