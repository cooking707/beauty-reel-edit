"""마 다듬기(tighten.py) 뒤에 글자가 새로 사라진 컷만 다듬기 전 조각으로 되돌린다.

verify_cuts.py를 다듬기 전(trimmed.before_tighten.json)과 후(trimmed.json)에 각각 돌려, 후에만 사라진 글자가 생긴 컷을 찾는다.
Whisper가 짧은 조각에서 흔들려 생긴 차이도 되돌리게 되지만, 말끝이 잘리는 것보다 낫다.
사용: python repair_cuts.py <작업 폴더>   (verify_before.json, verify.json이 있어야 한다)
"""
import json, os, sys
import paths  # noqa: E402,F401  (설정·UTF-8)

work = os.path.abspath(sys.argv[1])
before = json.load(open(os.path.join(work, "verify_before.json")))
after = json.load(open(os.path.join(work, "verify.json")))
base = json.load(open(os.path.join(work, "trimmed.before_tighten.json")))
cur = json.load(open(os.path.join(work, "trimmed.json")))
fixed = []
for ci, (b, a) in enumerate(zip(before, after)):
    new_lost = "".join(ch for ch in a["lost"] if ch not in b["lost"])
    if new_lost:
        cur["clips"][ci] = base["clips"][ci]
        fixed.append((ci, a["caption"], new_lost))
json.dump(cur, open(os.path.join(work, "trimmed.json"), "w"), ensure_ascii=False, indent=1)
for f in fixed:
    print("되돌림", *f)
print(f"되돌린 컷 {len(fixed)}개, 길이 {sum(e - s for c in cur['clips'] for s, e in c['parts']):.2f}s")
