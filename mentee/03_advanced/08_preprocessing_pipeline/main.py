# 운영체제 독립 파일 경로 처리용
# - Path : 루트 디렉터리 탐색 경로 계산용
# 시스템 모듈 탐색 경로 추가 및 종료 코드 반환용
# - sys : 상위 디렉터리 임포트 경로 등록 및 표준 오류 출력용
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 8교시 파이프라인 모듈 동적 로드용
# - load_stage : 번호 기반 스테이지 모듈 로드용
from common.runtime import load_stage

"""
8교시 통합 파이프라인 진입점
파일 위치 기준으로 루트 경로를 등록해 실행 디렉터리와 무관하게 통합 파이프라인 구동
"""

if __name__ == "__main__":
    # 최상위 예외를 포착해 트레이스백 대신 원인 메시지와 비정상 종료 코드 반환
    try:
        load_stage(8).run_pipeline()
    except Exception as e:
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        raise SystemExit(1)

"""
설계 평가
실행 로직을 pipeline.py에 위임하고 진입점 책임을 경로 등록과 예외 종료 코드 변환으로 최소화
"""
