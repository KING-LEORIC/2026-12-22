# 런타임 모듈 탐색 경로 확장
# - sys : 상위 디렉터리를 sys.path에 추가해 공통 모듈 임포트 가능하게 처리
import sys

# OS 독립적 경로 조작
# - Path : 입력·출력 경로 계산, 상위 디렉터리 생성 및 이진 바이트 기록
from pathlib import Path

# 상위 패키지(common) 모듈 탐색을 위한 실행 경로 최우선 등록
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# 이미지 디코딩·색공간 변환·크기 변환·PNG 인코딩
# - cv2 : bytes 기반 디코딩(한글 경로 안전), BGR/RGB 변환, 보간 리사이즈 및 PNG 압축 저장
import cv2

# 픽셀 배열 조작·여백 캔버스 생성·무손실 검증
# - numpy (np) : 버퍼 배열 변환, 검정 패딩 캔버스 할당 및 저장 전후 픽셀 완전 일치 검사
import numpy as np

# 시각화 및 비교 이미지 저장 유틸리티
# - plt : 원본·resize·pad·crop 4종 비교 및 RGB 밝기 히스토그램 생성
# - save_plot : 생성된 figure를 경로 생성·서식 정리와 함께 저장
from common.plotting import plt, save_plot

# 공통 실행·검증·입출력 유틸리티
# - CAT_HASH : 대표 이미지 파일명(chelsea.png) 유지 여부를 판별하는 기준 해시 상수
# - sources_of : 컨텍스트에서 image 유형 원천만 필터링
# - sha256 : 원본·산출물 무결성 해시 기록
# - write_json : 이미지 변환 규격·텐서 미리보기 정보 매니페스트 저장
# - standalone : 단독 실행 시 파이프라인 5단계 컨텍스트 진입
from common.runtime import *

"""
모델 입력 후보 이미지 규격 변환 및 무손실 검증 파이프라인 모듈

원본 이미지를 RGB 배열로 안전하게 디코딩한 뒤 설정된 크기·방식(resize/pad/crop)으로 변환해 PNG로 저장
저장 직후 디스크에서 다시 읽어 shape·dtype·픽셀값 완전 일치를 검증하며,
변환 방식 4종 비교 그림, RGB 히스토그램, CHW 텐서 미리보기 메타데이터(image_manifest.json)를 함께 산출
"""


def read_rgb(path):
    """한글·공백 경로에서도 안전하게 이미지를 디코딩해 RGB 채널 순서 배열 반환"""
    # Windows 비ASCII 경로에서 cv2.imread가 실패하는 문제를 피하기 위해 바이트 버퍼 디코딩 사용
    bgr = cv2.imdecode(
        np.frombuffer(Path(path).read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR
    )
    # 손상 파일 또는 미지원 이미지 포맷 조기 차단
    if bgr is None:
        raise ValueError("이미지 디코딩 실패")
    # OpenCV 기본 채널 순서(BGR)를 표준 시각화·학습 텐서 순서(RGB)로 정렬
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    return rgb


def image_transform(rgb, size=224, mode="pad"):
    """RGB 이미지를 지정 정사각형 크기(size)와 방식(resize/crop/pad)으로 변환"""
    h, w = rgb.shape[:2]
    # 0 이하 크기 입력에 따른 리사이즈 예외·나눗셈 오류 사전 방지
    if size <= 0 or min(h, w) <= 0:
        raise ValueError("크기 오류")
    # 종횡비 무시 직접 크기 변환 분기
    if mode == "resize":
        # 축소 시 모아레·계단 현상 방지를 위한 INTER_AREA, 확대 시 부드러운 INTER_LINEAR 선택
        method = cv2.INTER_AREA if size < min(h, w) else cv2.INTER_LINEAR
        return cv2.resize(rgb, (size, size), interpolation=method)
    # 종횡비를 보존하며 중앙 정사각형을 절단하는 분기
    if mode == "crop":
        n = min(h, w)
        y = (h - n) // 2
        x = (w - n) // 2
        square = rgb[y : y + n, x : x + n]
        method = cv2.INTER_AREA if size < n else cv2.INTER_LINEAR
        return cv2.resize(square, (size, size), interpolation=method)
    # 미지원 변환 모드 유입 차단
    if mode != "pad":
        raise ValueError("지원하지 않는 방식")
    # 두 축 모두 캔버스(size) 안에 들어오도록 허용 배율 중 작은 값으로 비율 유지
    scale = min(size / w, size / h)
    # 극단적 종횡비에서 반올림 결과가 0이 되는 오류 방지를 위한 최소 1픽셀 보장
    nw = max(1, round(w * scale))
    nh = max(1, round(h * scale))
    resized = cv2.resize(
        rgb, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    )
    # 검정(0) 정사각형 캔버스 중앙에 축소 이미지를 배치해 좌우/상하 여백 확보
    canvas = np.zeros((size, size, 3), dtype=np.uint8)
    x = (size - nw) // 2
    y = (size - nh) // 2
    canvas[y : y + nh, x : x + nw] = resized
    return canvas


def save_rgb(path, rgb):
    """RGB 배열을 BGR로 되돌려 PNG로 인코딩한 뒤 바이트열을 디스크에 기록"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # OpenCV 인코더 입력 규격(BGR)에 맞춰 채널 순서 복원 후 무손실 PNG 인코딩
    ok, buf = cv2.imencode(".png", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    if not ok:
        raise ValueError("PNG 인코딩 실패")
    # 원시 배열 덤프 대신 인코딩된 PNG 바이너리 스트림 기록
    path.write_bytes(buf.tobytes())


def compare(rgb, size, out, prefix):
    """원본과 resize·pad·crop 변환 비교 그림 및 RGB 채널 히스토그램 저장"""
    fig, axes = plt.subplots(1, 4, figsize=(12, 3.3))
    for ax, (key, a) in zip(
        axes,
        [("Original", rgb)]
        + [(m, image_transform(rgb, size, m)) for m in ("resize", "pad", "crop")],
    ):
        ax.imshow(a)
        ax.set_title(f"{key}\n{a.shape[1]} x {a.shape[0]}")
        ax.axis("off")
    save_plot(fig, out / "figures" / f"{prefix}resize_comparison.png")
    fig, ax = plt.subplots(figsize=(9, 3.6))
    for i, label in enumerate("RGB"):
        ax.hist(
            rgb[:, :, i].ravel(), bins=64, range=(0, 256), histtype="step", label=label
        )
    ax.set(
        xlabel="Pixel intensity", ylabel="Pixel count", title="RGB intensity histogram"
    )
    ax.legend()
    save_plot(fig, out / "figures" / f"{prefix}image_hist.png")


def run(ctx, out, previous):
    """전체 이미지 원천을 변환·PNG 저장·무손실 재검증하고 매니페스트 및 비교 그림 생성"""
    images = []
    size = ctx["cfg"]["image_size"]
    mode = ctx["cfg"]["image_mode"]
    for s in sources_of(ctx, "image"):
        rgb = read_rgb(s["path"])
        processed = image_transform(rgb, size, mode)
        # 대표 고양이 원천만 고정 파일명 유지, 추가 이미지는 해시 접두어로 충돌 방지
        name = (
            "chelsea.png"
            if s["sha256"] == CAT_HASH
            else f"{s['id']}_{s['sha256'][:12]}.png"
        )
        dest = out / "images" / name
        save_rgb(dest, processed)
        # 저장 직후 재디코딩해 규격(shape·dtype)과 픽셀 무손실 일치 여부 강제 검증
        restored = read_rgb(dest)
        if (
            restored.shape != (size, size, 3)
            or restored.dtype != np.uint8
            or not np.array_equal(restored, processed)
        ):
            raise ValueError("PNG 저장 규격/복원 오류")
        # 딥러닝 프레임워크 표준 입력 형태(CHW, 0~1 float32) 미리보기 통계 산출
        tensor = processed.astype("float32") / 255.0
        chw = tensor.transpose(2, 0, 1)
        images.append(
            {
                "source_file": s["path"].name,
                "source_sha256": s["sha256"],
                "path": dest.relative_to(out).as_posix(),
                "output_sha256": sha256(dest),
                "original_shape": list(rgb.shape),
                "shape": list(processed.shape),
                "dtype": str(processed.dtype),
                "color_space": "RGB after decode",
                "mode": mode,
                "size": size,
                "tensor_preview_shape": list(chw.shape),
                "tensor_preview_range": [float(chw.min()), float(chw.max())],
            }
        )
        # 단일 이미지일 때는 접두어 생략, 다중 이미지일 때는 id 접두어로 덮어쓰기 방지
        compare(
            rgb, size, out, "" if len(sources_of(ctx, "image")) == 1 else s["id"] + "_"
        )
    write_json(out / "image_manifest.json", images)
    return {"images": len(images), "size": size, "mode": mode}


# 스크립트 직접 실행 시 5교시 파이프라인 진입점 호출
if __name__ == "__main__":
    standalone(5)

"""
설계 평가 및 강점 요약

- 색공간 일관성 확보: 디코딩 직후 RGB로 정규화하고 저장 시점에만 BGR로 복원해 채널 뒤바뀜 사고 방지
- 적응형 보간 선택: 축소(INTER_AREA)와 확대(INTER_LINEAR)를 분기해 리사이즈 화질 저하 최소화
- 왕복 무손실 검증: PNG 저장 직후 재디코딩해 shape·dtype·픽셀값 완전 일치 여부를 강제 확인
- 재현성 및 충돌 방지: 입출력 SHA-256·CHW 텐서 미리보기 기록 및 다중 이미지 접두어 분리
"""
