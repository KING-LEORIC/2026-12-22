# 런타임 모듈 탐색 경로 확장
# - sys : 상위 디렉터리를 sys.path에 추가해 공통 모듈 임포트 가능하게 처리
import sys

# OS 독립적 경로 조작
# - Path : 현재 파일 기준 상위 경로 계산 및 출력 경로 조합
from pathlib import Path

# 상위 패키지(common) 모듈 탐색을 위한 실행 경로 최우선 등록
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# 영상 색공간 변환 및 임계값 이진화
# - cv2 : RGB 제목 영상의 그레이스케일 변환 및 Otsu 자동 이진화 수행
import cv2

# 이진 픽셀 버퍼 배열 변환 및 히스토그램 구간 생성
# - numpy (np) : pymupdf pixmap 버퍼의 3차원 RGB 배열 복원 및 0~255 bin 정의
import numpy as np

# PDF 제목 영역 래스터화 및 참조 텍스트 추출
# - pymupdf : 1쪽 지정 영역의 정답 참조문(textbox)과 고해상도 RGB 이미지 동시 생성
import pymupdf

# 시각화 및 그래프 저장 유틸리티
# - plt : 원본·그레이·이진 영상 비교 및 밝기 히스토그램 그림 생성
# - save_plot : 생성된 figure를 경로 생성·서식 정리와 함께 파일로 저장
from common.plotting import plt, save_plot

# 공통 실행·검증·입출력 유틸리티
# - os : Tesseract 환경변수(OMP_THREAD_LIMIT, TESSERACT_CMD) 설정 및 조회
# - BIBER_HASH : 고정 제목 좌표 영역을 허용할 제공 Biber 원천 해시 상수
# - sources_of : 컨텍스트에서 PDF 유형 원천만 필터링
# - write_json : OCR 실행 환경·참조문·임계값·인식 결과를 JSON으로 저장
# - standalone : 단독 실행 시 파이프라인 4단계 컨텍스트 진입
from common.runtime import *

"""
래스터화 PDF 제목 OCR 시연 및 오류율 평가 모듈

텍스트 기반 Biber PDF 1쪽 제목 영역을 래스터화해 교육용 OCR 시연 사본을 생성하고,
그레이스케일·Otsu 이진화 전처리 영상과 밝기 분포 히스토그램을 시각화 저장
Tesseract 및 영문 언어팩(eng) 설치 시에만 인식을 수행해 CER·WER을 산출하며,
결과는 통합 문서 본문 청크에 섞지 않고 독립 시연 산출물(ocr.json)로 분리 관리
"""


def check_tesseract():
    """선택 의존성인 Tesseract 엔진과 eng 언어팩 사용 가능 여부를 예외 안전하게 진단"""
    # 미설치 환경에서도 기본 실습 파이프라인이 중단되지 않도록 예외 포획 후 상태 사전 반환
    try:
        import pytesseract

        # 다중 코어 환경에서 Tesseract의 과도한 병렬 CPU 점유 완화
        os.environ.setdefault("OMP_THREAD_LIMIT", "1")
        pytesseract.pytesseract.tesseract_cmd = (
            os.getenv("TESSERACT_CMD") or "tesseract"
        )
        version = str(pytesseract.get_tesseract_version())
        languages = pytesseract.get_languages(config="")
        # 영문 인식 전제 충족 여부 사전 점검
        if "eng" not in languages:
            return {"available": False, "reason": "eng 언어팩 없음", "engine": version}
        return {"available": True, "engine": version, "language": "eng"}
    except Exception as e:
        return {"available": False, "reason": f"{type(e).__name__}: {e}"}


def edit_distance(a, b):
    """두 시퀀스(문자열 또는 단어 목록) 간 최소 편집 거리(Levenshtein)를 공간 최적화 DP로 계산"""
    prev = list(range(len(b) + 1))
    # 전체 2차원 테이블 대신 직전 행(prev)만 유지해 메모리 사용량 절감
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(cur[-1] + 1, prev[j] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def prepare(path):
    """Biber PDF 1쪽 제목 영역을 래스터화하고 그레이스케일 및 Otsu 이진 영상 생성"""
    # Biber PDF 1쪽 제목이 위치한 고정 좌표 영역
    clip = pymupdf.Rect(175, 83, 478, 128)
    with pymupdf.open(path) as doc:
        page = doc[0]
        # OCR 결과 대비 정답지(ground truth) 확보 및 공백 정규화
        ref = " ".join(page.get_textbox(clip).split())
        # 인식률 확보를 위해 2.5배 확대 해상도로 RGB 래스터화
        pix = page.get_pixmap(
            matrix=pymupdf.Matrix(2.5, 2.5),
            clip=clip,
            colorspace=pymupdf.csRGB,
            alpha=False,
        )
        rgb = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3)
    # pymupdf.csRGB 출력 채널 순서(RGB)에 맞춘 단일 채널 밝기 변환(BGR 혼동 방지)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    # 문서 밝기 편차에 대응해 임계값을 자동 탐색하는 Otsu 이진화 적용
    mode = cv2.THRESH_BINARY | cv2.THRESH_OTSU
    value, binary = cv2.threshold(gray, 0, 255, mode)
    return ref, rgb, gray, value, binary


def recognize(ref, arr, method):
    """단일 영상에 영문 OCR(--psm 6)을 수행하고 참조문 대비 CER·WER 및 상태 반환"""
    import pytesseract

    # 제목 단일 블록 가정(--psm 6) 및 무한 대기 방지를 위한 30초 제한 설정
    raw = pytesseract.image_to_string(arr, lang="eng", config="--psm 6", timeout=30)
    # 연속 공백·줄바꿈 차이에 따른 허위 오류율 상승 방지
    text = " ".join(raw.split())
    ref_words = ref.split()
    # 빈 참조문 입력 시 ZeroDivisionError 방지를 위한 조건부 분모 처리
    cer = edit_distance(ref, text) / len(ref) if ref else None
    wer = edit_distance(ref_words, text.split()) / len(ref_words) if ref_words else None
    return {
        "method": method,
        "text": text,
        "cer": cer,
        "wer": wer,
        "status": "recognized_review_required" if text else "empty_result",
    }


def run(ctx, out, previous):
    """Biber 제목 영역 전처리 시각화 및 조건부 OCR 시연 수행 후 ocr.json 저장·검증"""
    # 고정 제목 좌표가 유효한 Biber 원천 PDF만 선택
    s = next((s for s in sources_of(ctx, "pdf") if s["sha256"] == BIBER_HASH), None)
    # 대상 원천 부재 시 오동작 방지를 위한 not_run 정상 종료 처리
    if s is None:
        result = {
            "status": "not_run",
            "reason": "Biber 전용 제목 영역 없음",
            "pipeline_included": False,
        }
        write_json(out / "ocr.json", result)
        return result
    ref, rgb, gray, value, binary = prepare(s["path"])
    # 원본·그레이스케일·Otsu 이진화 결과를 상하 비교 이미지로 저장
    fig, axes = plt.subplots(3, 1, figsize=(9, 5.4))
    for ax, arr, title in zip(
        axes,
        [rgb, gray, binary],
        ["Rasterized PDF title", "Grayscale", f"Otsu binary | threshold={value:.0f}"],
    ):
        ax.imshow(arr, cmap="gray", vmin=0, vmax=255)
        ax.set_title(title)
        ax.axis("off")
    save_plot(fig, out / "figures/ocr_images.png")
    # Otsu 자동 임계값의 적정성을 눈으로 검증하기 위한 밝기 히스토그램 저장
    fig, ax = plt.subplots(figsize=(9, 3.4))
    bins = np.arange(257)
    ax.hist(gray.ravel(), bins=bins, alpha=0.7, label="Gray")
    ax.hist(binary.ravel(), bins=bins, alpha=0.55, label="Binary")
    ax.axvline(value, ls="--", label=f"Otsu={value:.0f}")
    ax.set(
        xlabel="Intensity (0-255)",
        ylabel="Pixel count",
        title="Brightness distribution",
    )
    ax.legend()
    save_plot(fig, out / "figures/ocr_hist.png")
    # 스캔본이 아닌 래스터화 교육용 사본임을 명시하고 대표 파이프라인 편입 차단
    result = {
        "status": "not_run",
        "reference": ref,
        "threshold": float(value),
        "source_sha256": s["sha256"],
        "page_number": 1,
        "crop_pt": [175, 83, 478, 128],
        "origin": "rasterized_from_text_pdf_not_scan",
        "pipeline_included": False,
        "results": [],
    }
    # Basic 기본 설정(off)에서는 엔진 호출 생략
    if ctx["cfg"]["ocr_mode"] == "off":
        result["reason"] = "OCR off (Basic 전처리만 필수)"
    else:
        env = check_tesseract()
        result["environment"] = env
        # 엔진 또는 언어팩 미설치 시 실패가 아닌 not_run으로 기록
        if not env["available"]:
            result["reason"] = env["reason"]
        else:
            try:
                result["results"] = [
                    recognize(ref, a, key)
                    for key, a in [("gray", gray), ("otsu", binary)]
                ]
                result["status"] = (
                    "review_required"
                    if all(r["text"] for r in result["results"])
                    else "empty_result"
                )
            # 미완성 TODO 예외가 failed 상태로 숨겨지지 않도록 즉시 재전파
            except NotImplementedError:
                raise
            except Exception as e:
                result.update(status="failed", reason=f"{type(e).__name__}: {e}")
    write_json(out / "ocr.json", result)
    # 강의 기준 OCR 스키마·상태 계약 검증
    from common.course_checks import check_ocr

    check_ocr(result)
    return {
        "status": result["status"],
        "threshold": float(value),
        "note": "OCR 시연만 수행; 문서 Chunk에 합치지 않음",
        "reason": result.get("reason", ""),
    }


# 스크립트 직접 실행 시 4교시 파이프라인 진입점 호출
if __name__ == "__main__":
    standalone(4)

"""
설계 평가 및 강점 요약

- 본문 오염 방지: pipeline_included=False 및 origin 명시를 통해 교육용 래스터화 사본이 대표 문서 청크에 섞이는 사고 차단
- 점진적 실패 대응: Tesseract·언어팩 미설치나 Basic(off) 설정 시 예외 중단 대신 not_run 사유를 구조화해 기록
- 전처리 검증 시각화: 원본·그레이·이진 비교 영상과 Otsu 기준선 히스토그램을 함께 저장해 임계값 적정성 육안 확인 가능
- 방어적 평가 지표: edit_distance 기반 CER·WER 계산 시 빈 참조문 분모 0 오류를 방지하고 미완성 예외 은폐 차단
"""
