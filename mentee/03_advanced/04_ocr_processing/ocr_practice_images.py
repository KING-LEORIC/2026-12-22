# OS 독립적 경로 조작
# - Path : 연습용 OCR 이미지 폴더 탐색 및 별도 출력 폴더(practice_outputs) 생성
# 런타임 모듈 탐색 경로 확장
# - sys : 현재 폴더·상위 폴더를 탐색 경로에 추가해 preprocess_ocr·common 모듈 재사용
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

# 이미지 디코딩·색공간 변환·이진화
# - cv2 : imdecode로 BGR 컬러 복원 후 그레이스케일 변환 및 Otsu 자동 이진화 수행
import cv2

# 바이트 버퍼 배열 변환
# - numpy (np) : Windows 한글 경로 대응용 fromfile 버퍼를 OpenCV 입력 배열로 변환
import numpy as np

# 시각화 및 비교 이미지 저장 유틸리티
# - plt : 원본·그레이스케일·Otsu 이진화 3단 비교 그림 생성
# - save_plot : 생성된 figure를 경로 생성·서식 정리와 함께 저장
from common.plotting import plt, save_plot

# 공통 실행·저장 유틸리티
# - sha256 : 각 원본 이미지의 무결성·출처 해시 기록
# - write_json : 각 이미지별 OCR 처리 결과를 개별 JSON 파일로 저장
from common.runtime import sha256, write_json

# 기존 4교시 Tesseract 환경 진단 함수 재사용
# - check_tesseract : pytesseract 및 eng 언어팩 설치 여부를 예외 안전하게 확인
from preprocess_ocr import check_tesseract

"""
연습용 이미지 폴더(practice_data/documents/ocr) 이미지별 개별 OCR 스크립트

지정 폴더의 모든 .jpg/.jpeg/.png 이미지를 읽어 그레이스케일·Otsu 이진화 비교 이미지와
이미지별 개별 JSON(<이미지명>.json)을 practice_outputs/에 분리 저장
기존 4교시 정규 파이프라인(outputs/)을 건드리지 않도록 출력 경로를 완전 분리
"""


def run_practice_ocr(src_dir, out_dir):
    """src_dir 내 모든 jpg·png 이미지를 전처리·선택 OCR 처리하고 이미지별 JSON 개별 저장"""
    targets = sorted(
        p
        for p in src_dir.iterdir()
        if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}
    )
    if not targets:
        print(f"대상 이미지 없음: {src_dir}")
        return []

    # 확장자만 다른 동명 파일(예: a.jpg, a.png) 덮어쓰기 방지
    stem_counts = {}
    for p in targets:
        stem_counts[p.stem] = stem_counts.get(p.stem, 0) + 1

    env = check_tesseract()
    fig_dir = out_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    saved = []

    for img_path in targets:
        base_name = (
            f"{img_path.stem}_{img_path.suffix.lstrip('.').lower()}"
            if stem_counts[img_path.stem] > 1
            else img_path.stem
        )
        json_path = out_dir / f"{base_name}.json"

        # Windows 비ASCII·한글 경로에서 cv2.imread가 실패하는 문제를 피하기 위해 바이트 버퍼 디코딩 사용
        bgr = cv2.imdecode(np.fromfile(str(img_path), dtype=np.uint8), cv2.IMREAD_COLOR)
        if bgr is None:
            payload = {
                "file": img_path.name,
                "source_dir": str(src_dir),
                "environment": env,
                "status": "failed",
                "reason": "이미지 디코딩 실패",
            }
            write_json(json_path, payload)
            saved.append(json_path)
            continue

        # cv2.imdecode는 BGR 순서를 반환하므로 BGR2GRAY로 밝기 변환
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        # 문서 밝기 편차에 맞춰 임계값을 자동 결정하는 Otsu 이진화 적용
        threshold, binary = cv2.threshold(
            gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU
        )
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)

        # 원본·그레이스케일·Otsu 이진화 3단 비교 이미지 저장
        fig, axes = plt.subplots(1, 3, figsize=(12, 3.6))
        for ax, arr, title in zip(
            axes,
            [rgb, gray, binary],
            ["Original", "Grayscale", f"Otsu | T={threshold:.0f}"],
        ):
            ax.imshow(arr, cmap="gray", vmin=0, vmax=255)
            ax.set_title(title)
            ax.axis("off")
        save_plot(fig, fig_dir / f"{base_name}_ocr_prep.png")

        payload = {
            "file": img_path.name,
            "source_dir": str(src_dir),
            "source_sha256": sha256(img_path),
            "shape": list(bgr.shape),
            "threshold": float(threshold),
            "environment": env,
            "status": "not_run",
            "results": [],
        }

        # Tesseract·언어팩 미설치 시 중단 없이 not_run 사유만 기록
        if not env["available"]:
            payload["reason"] = env["reason"]
        else:
            import pytesseract

            for method, arr in [("gray", gray), ("otsu", binary)]:
                try:
                    raw = pytesseract.image_to_string(
                        arr, lang="eng", config="--psm 6", timeout=30
                    )
                    text = " ".join(raw.split())
                    payload["results"].append(
                        {
                            "method": method,
                            "text": text,
                            "status": "recognized_review_required"
                            if text
                            else "empty_result",
                        }
                    )
                except Exception as e:
                    payload["results"].append(
                        {
                            "method": method,
                            "text": "",
                            "status": "failed",
                            "reason": f"{type(e).__name__}: {e}",
                        }
                    )
            payload["status"] = (
                "review_required"
                if all(r["text"] for r in payload["results"])
                else "empty_or_failed"
            )

        # 이미지 1건당 개별 JSON 파일로 저장
        write_json(json_path, payload)
        saved.append(json_path)

    print(f"개별 JSON 저장 완료: {len(saved)}개 -> {out_dir}")
    return saved


# 스크립트 직접 실행 시 mentee/03_advanced/04_ocr_processing/practice_outputs로 분리 저장
if __name__ == "__main__":
    src = Path(r"C:\workspace\2026-12\2026-12-22\practice_data\documents\ocr")
    out = HERE / "practice_outputs"
    out.mkdir(parents=True, exist_ok=True)
    run_practice_ocr(src, out)

"""
설계 평가 및 강점 요약

- 개별 산출물 분리: 통합 JSON 대신 이미지당 1개 JSON(<파일명>.json)으로 생성해 단건 확인·검수 용이
- 파일명 충돌 방지: 확장자만 다른 동명 파일 존재 시 _jpg/_png 접미사를 붙여 덮어쓰기 차단
- 경로 분리 및 호환성: outputs/와 완전 분리하고 cv2.imdecode + np.fromfile로 Windows 한글 경로 안정 지원
- 점진적 실행: pytesseract 미설치 환경에서도 비교 이미지·Otsu 임계값·해시·not_run 사유를 이미지별로 정상 기록
"""
