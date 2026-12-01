"""작업 폴더의 edl.py로 컷 다듬기 → 검사 → 확대 → 편집 데이터 → 자막 스타일 → 미리보기까지 한 번에 돈다.

대표님 Mac의 make.sh를 Windows에서도 돌게 파이썬으로 옮겼다. 순서와 기본값은 같다.
사용: python pipeline/make.py <작업 폴더>
     빠른 검토 회차: set FAST=1 (PowerShell은 $env:FAST="1") 뒤 실행. 다시 받아 적어 말 잘림을 되돌리는 검사(약 3분)를 건너뛴다.
환경 변수 기본값: TIGHT_QT=26 TIGHT_GAPSOFT=1 TIGHT_DROPCLICK=1(약한 말끝 보호), PRE/POST/GAP=0.05/0.06/0.05(컷 앞뒤 여유).
빠진 단계(대표님 Mac 전용): 피드백 페이지 수동 수정 덧씌우기, 판 기록, earshot 효과음 듣기 검사.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths  # noqa: E402,F401

PY = sys.executable


def step(args, keep=None, drop=None, tail=None, log=None):
    """파이프라인 파일 하나를 돌리고 출력을 거른다. 실패하면 멈춘다."""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([PY, os.path.join(HERE, args[0])] + args[1:], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, env=env)
    out = r.stdout
    if log:
        open(log, "w").write(out + r.stderr)
    lines = out.splitlines()
    if keep:
        lines = [l for l in lines if any(k in l for k in keep)]
    if drop:
        lines = [l for l in lines if not l.startswith(drop)]
    if tail:
        lines = lines[-tail:]
    if lines and not log:
        print("\n".join(lines), flush=True)
    elif log and tail:
        print("\n".join(lines), flush=True)
    if r.returncode:
        print(r.stderr[-3000:], file=sys.stderr)
        sys.exit(f"멈춤: {args[0]} 실패(코드 {r.returncode})")


def main(work):
    w = os.path.abspath(work)
    for k, v in dict(TIGHT_QT="26", TIGHT_GAPSOFT="1", TIGHT_DROPCLICK="1").items():
        os.environ.setdefault(k, v)
    fast = bool(os.environ.get("FAST"))
    os.chdir(w)
    spec = importlib.util.spec_from_file_location("e", "edl.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    # 자막 나누기(세 번째 값 효과음 키는 build.py만 쓴다)
    json.dump({str(k): [x[:2] for x in v] for k, v in getattr(m, "CAPTION_SPLIT", {}).items()},
              open("caption_split.json", "w"), ensure_ascii=False, indent=1)
    print("== 1. 대사 검사(자막에 빠진 구절, 컷 끝에서 잘린 말)", flush=True)
    step(["check_script.py", w], tail=25)
    print("== 2. 컷 다듬기", flush=True)
    code = ("import sys; sys.path.insert(0, %r); import trim; "
            "trim.PRE, trim.POST, trim.GAP = %s, %s, %s; trim.main('edl.py', 'trimmed.json', 'caption_split.json')"
            % (HERE, os.environ.get("PRE", "0.05"), os.environ.get("POST", "0.06"), os.environ.get("GAP", "0.05")))
    r = subprocess.run([PY, "-c", code], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONUTF8="1"))
    open("trim.log", "w").write(r.stdout + r.stderr)
    if r.returncode:
        print(r.stderr[-3000:], file=sys.stderr)
        sys.exit("멈춤: 컷 다듬기(trim) 실패")
    print(r.stdout.strip().splitlines()[-1], flush=True)
    shutil.copy("trimmed.json", "trimmed.before_tighten.json")
    if not fast:
        print("== 3. 다듬기 전 받아 적기(말 잘림 비교용, 몇 분 걸림)", flush=True)
        step(["verify_cuts.py", "trimmed.json", "verify_before.json"], log="verify_before.log")
    print("== 4. 마 다듬기", flush=True)
    step(["tighten.py", w], tail=3)
    if not fast:
        print("== 5. 다듬은 뒤 받아 적기 → 글자를 잃은 컷 되돌리기", flush=True)
        step(["verify_cuts.py", "trimmed.json", "verify.json"], log="verify.log")
        step(["repair_cuts.py", w], tail=1)
    step(["check_cuts.py", "trimmed.before_tighten.json"], tail=2)
    print("== 6. 확대", flush=True)
    step(["zoom_auto.py", w], keep=["묶음", "없음"])
    print("== 7. 캡컷 편집 데이터", flush=True)
    step(["build.py", w], drop="효과음")
    print("== 8. 자막 스타일", flush=True)
    step(["style_apply.py", w], keep=["점 색", "STYLE 없음"])
    print("== 9. 미리보기 렌더링", flush=True)
    step(["render.py", w], tail=2)
    print("끝. 다음: python pipeline/check_output.py", w)


if __name__ == "__main__":
    main(sys.argv[1])
