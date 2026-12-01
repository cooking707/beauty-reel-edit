"""EDL을 쓰기 전 준비 세 가지를 한 번에 돈다: 섬 전사 → 단어 시각 정렬 → 얼굴·손 좌표.

사용: python pipeline/prep.py <작업 폴더>        (원본 영상은 <작업 폴더>/src/ 에 둔다)
결과: islands.json(말 덩어리별 받아 적기, 재촬영 후보 표시), islands.whisper.json(정렬 전 원본), points_<파일명>.json
이미 만든 결과는 다시 만들지 않는다. 다시 만들려면 그 파일을 지우고 돌린다.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths  # noqa: E402

PY = sys.executable
ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")


def run(args):
    r = subprocess.run([PY, os.path.join(HERE, args[0])] + args[1:], env=ENV)
    if r.returncode:
        sys.exit(f"멈춤: {args[0]} 실패")


def main(work):
    w = os.path.abspath(work)
    src = paths.src_dir(w)
    vids = sorted(f for f in os.listdir(src) if f.lower().endswith((".mp4", ".mov")))
    if not vids:
        sys.exit(f"원본 영상이 없습니다: {src}")
    print("원본:", ", ".join(vids))
    if not os.path.exists(os.path.join(w, "islands.whisper.json")):
        print("== 1. 섬 전사(말 덩어리마다 받아 적기). 처음에는 음성 인식 모델(약 3GB)을 내려받는다", flush=True)
        run(["islands.py", src, w, "0.2"])
        print("== 2. 단어 시각 강제 정렬(처음에는 한국어 정렬 모델 약 1GB를 내려받는다)", flush=True)
        run(["align_islands.py", w])
    else:
        print("섬 전사·정렬은 이미 있음(islands.whisper.json). 건너뜀")
    print("== 3. 얼굴·손 좌표", flush=True)
    for f in vids:
        out = os.path.join(w, f"points_{os.path.splitext(f)[0]}.json")
        if os.path.exists(out):
            continue
        run(["vision_points.py", src + f, "0.25", out])
    print("준비 끝. islands.json을 보고 edl.py를 쓴다(CLAUDE.md 「EDL 쓰기」).")


if __name__ == "__main__":
    main(sys.argv[1])
