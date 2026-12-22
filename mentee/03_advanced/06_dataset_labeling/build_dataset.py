# 런타임 모듈 탐색 경로 확장
# - sys : 상위 디렉터리를 sys.path에 추가해 공통 모듈 임포트 가능하게 처리
import sys

# OS 독립적 경로 조작
# - Path : 현재 파일 기준 상위 경로 계산 및 입출력 경로 조합
from pathlib import Path

# 상위 패키지(common) 모듈 탐색을 위한 실행 경로 최우선 등록
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# 클래스별 후보 이미지 개수 집계
# - Counter : 제외 항목을 뺀 라벨 후보 분포를 막대그래프로 집계
from collections import Counter

# 시각화 및 그래프 저장 유틸리티
# - plt : 후보 라벨 분포 막대그래프 생성
# - save_plot : 생성된 figure를 경로 생성·서식 정리와 함께 저장
from common.plotting import plt, save_plot

# 공통 실행·검증·입출력 유틸리티
# - CLASS_BY_ID : 허용된 분류 번호(class_id)와 이름(label) 매핑 상수
# - CAT_HASH : 대표 원천(chelsea.png) 판별용 해시 상수
# - read_json : 5교시 image_manifest.json 로드
# - safe_child : 상위 디렉터리 탈출을 막으며 산출물 상대 경로 결합
# - sha256 : 정제 이미지 파일의 무결성 검증
# - write_csv / write_json : 후보 라벨 표(labels.csv) 및 매니페스트 저장
# - standalone : 단독 실행 시 파이프라인 6단계 컨텍스트 진입
from common.runtime import *

# Excel(XLSX) 검수표 읽기
# - load_workbook : 수식 캐시값 기준 읽기 전용 모드로 라벨 검수표 로드
from openpyxl import load_workbook

CLASSES = CLASS_BY_ID

"""
Excel 라벨 검수표 검증 및 후보 라벨셋 생성 모듈

사람이 작성한 label_review.xlsx를 읽어 중복 파일, 잘못된 검수 상태, class_id/label 짝 불일치를 차단
5교시 정제 이미지의 무결성(SHA-256)과 원천 중복 여부를 점검한 뒤 labels.csv·label_manifest.json·분포 그림을 생성하며,
모든 항목에 training_approved=False를 유지해 승인된 학습셋과 후보 라벨셋을 명확히 분리
"""


def read_review(path, known_names):
    """label_review.xlsx 7행 헤더·중복·상태·분류 짝을 검증하고 파일명별 검수 판정 사전 반환"""
    wb = load_workbook(path, data_only=True, read_only=True)
    # 예외 발생 시에도 워크북 핸들 누수 방지를 위한 finally 종료 보장
    try:
        rows = list(wb.active.iter_rows(min_row=7, max_col=4, values_only=True))
        # 검수표 양식 훼손 또는 열 이동으로 인한 오매핑 사전 차단
        if not rows or tuple(rows[0]) != (
            "파일",
            "class_id / label",
            "판단 근거",
            "검수 상태",
        ):
            raise ValueError("label_review.xlsx: 제공 양식의 7행 헤더를 보존하세요.")
        reviews = {}
        for name, pair, reason, status in rows[1:]:
            if name is None:
                continue
            if name not in known_names:
                # 양식 하단 안내 문구는 무시하되 미등록 파일명은 즉시 차단
                if str(name).startswith("Excel에서 이미지와"):
                    continue
                raise ValueError(f"라벨 검수표에 등록되지 않은 파일: {name}")
            # 동일 파일에 상충되는 중복 판정이 덮어써지는 사고 방지 및 대상 파일명 노출
            if name in reviews:
                raise ValueError(f"검수표 파일 중복: {name}")
            state = str(status or "").split("·")[0].strip()
            if state in ("", "[작성]"):
                state = "not_reviewed"
            if state not in ("review_required", "not_reviewed", "reviewed", "excluded"):
                raise ValueError(
                    f"{name}: 검수 상태 확인 (review_required/reviewed/excluded)"
                )
            # 라벨 미기입 행은 reviewed 승격 차단 후 미검수 또는 제외 상태로 기록
            if pair in (None, "", "[작성]"):
                if state == "reviewed":
                    raise ValueError("reviewed 상태에는 라벨 필요")
                reviews[name] = {
                    "class_id": None,
                    "label": "",
                    "review_status": state if state == "excluded" else "not_reviewed",
                    "reason": "" if reason in (None, "[작성]") else str(reason),
                }
                continue
            # 'class_id / label' 복합 셀을 슬래시 기준 분리 및 양끝 공백 제거
            parts = [x.strip() for x in str(pair).split("/")]
            if len(parts) != 2:
                raise ValueError(f"{name}: class_id / label 형식으로 작성하세요.")
            cid = int(parts[0])
            label = parts[1]
            # 미등록 번호이거나 번호-이름 조합이 어긋난 오기재 차단
            if CLASSES.get(cid) != label:
                raise ValueError(f"{name}: 정의되지 않은 Class 또는 불일치")
            # 대표 고양이 원천의 오분류 방지용 안전장치
            if name == "chelsea.png" and state != "excluded" and cid != 2:
                raise ValueError(
                    "공통 이미지의 분류가 다릅니다. 5교시 원본과 검수표 B8을 대조하세요."
                )
            # 검수 완료(reviewed) 판정 시 판단 근거 누락 방지
            if state == "reviewed" and reason in (None, "", "[작성]"):
                raise ValueError("reviewed 상태에는 판단 근거 필요")
            reviews[name] = {
                "class_id": cid,
                "label": label,
                "review_status": state,
                "reason": "" if reason in (None, "[작성]") else str(reason),
            }
        return reviews
    finally:
        wb.close()


def run(ctx, out, previous):
    """5교시 이미지 무결성·원천 중복과 검수표를 결합해 후보 라벨 CSV·JSON·분포 그래프 생성"""
    # 검수표 사전 작성 여부 검증
    from common.course_checks import require_review

    require_review(ctx)
    images = read_json(previous[5] / "image_manifest.json")
    known = {r["source_file"] for r in images}
    reviews = read_review(
        ctx["root"] / "reports/label_review.xlsx", known | {"chelsea.png"}
    )
    labels = []
    digests = []
    for r in images:
        path = safe_child(previous[5], r["path"])
        # 5교시 저장 이후 파일 누락·변조 여부 강제 확인
        if not path.is_file() or sha256(path) != r["output_sha256"]:
            raise ValueError("이미지 산출물 무결성 오류")
        # 현재 원천 해시를 등록하기 전에 이전 등장 여부를 판정해 중복 여부 식별
        duplicate = r["source_sha256"] in digests
        digests.append(r["source_sha256"])
        review = reviews.get(
            r["source_file"],
            {
                "class_id": None,
                "label": "",
                "review_status": "not_reviewed",
                "reason": "",
            },
        )
        # 해시로 확인된 Chelsea 원천에만 Cat 후보 자동 제안(검수 완료 상태와 명확히 구분)
        candidate = "Cat" if r["source_sha256"] == CAT_HASH else ""
        class_id = review["class_id"]
        label = review["label"]
        status = review["review_status"]
        if class_id is None and candidate and status != "excluded":
            class_id = 2
            label = candidate
            status = "not_reviewed"
        # 중복 원천 이미지는 제외 상태가 아닌 한 검토 필요(review_required)로 강등
        if duplicate and status != "excluded":
            status = "review_required"
        labels.append(
            {
                "path": r["path"],
                "class_id": class_id,
                "label": label,
                "source_sha256": r["source_sha256"],
                "review_status": status,
                "source_file": r["source_file"],
                "reason": review["reason"],
                "training_approved": False,
            }
        )
    keys = [
        "path",
        "class_id",
        "label",
        "source_sha256",
        "review_status",
        "source_file",
        "reason",
        "training_approved",
    ]
    write_csv(
        out / "labels.csv",
        keys,
        [[r[k] if r[k] is not None else "" for k in keys] for r in labels],
    )
    write_json(out / "label_manifest.json", labels)
    # 제외 항목을 뺀 라벨 후보 수 시각화
    c = Counter(
        r["label"] or "unlabeled" for r in labels if r["review_status"] != "excluded"
    )
    fig, ax = plt.subplots(figsize=(6, 3.3))
    ax.bar(list(c), list(c.values()))
    ax.set(ylabel="Image count", title="Label candidates (not training-approved)")
    save_plot(fig, out / "figures/labels.png")
    return {
        "images": len(images),
        "label_candidates": sum(
            bool(r["label"]) and r["review_status"] != "excluded" for r in labels
        ),
        "classes": len([k for k in c if k != "unlabeled"]),
        "not_reviewed": sum(r["review_status"] == "not_reviewed" for r in labels),
        "training_approved": False,
    }


# 스크립트 직접 실행 시 6교시 파이프라인 진입점 호출
if __name__ == "__main__":
    standalone(6)

"""
설계 평가 및 강점 요약

- 다중 입력 검증: 검수표 헤더·파일명 중복·상태값·class_id/label 짝·판단 근거 누락을 단계적으로 차단
- 무결성 및 중복 관리: 5교시 정제 이미지 해시를 재검증하고 원천 해시 중복 시 자동으로 review_required로 전환
- 승인 절차 분리: 해시 기반 자동 제안과 사람 검수를 구분하고 training_approved=False를 고정해 오승인 방지
- 디버깅 친화성: 중복 파일 예외에 대상 파일명을 포함해 문제 행 즉시 식별 가능
"""
