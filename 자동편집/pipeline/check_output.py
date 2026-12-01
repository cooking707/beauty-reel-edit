"""뷰티 작업 출력 검사(2026-11-14). 면접 check_sync.py·재전사 검사를 소정 작업 폴더 구조에 맞춰 옮겼다.

1. 자막 싱크: 편집 데이터(draft)의 자막 시작을 원본 시각으로 바꿔, 강제 정렬한 단어 시작(islands.json) 가운데 가장 가까운 값과 비교한다.
   0.15초 넘게 어긋난 자막만 적는다(+는 자막이 늦음). 컷 시작에 맞춘 자막(말보다 0.3초 안쪽으로 이른 것)은 정상이다.
2. 컷 끝 말 잘림: 조각 끝 30ms 음량이 p95-20dB보다 크면 적는다(같은 파일에서 바로 이어지는 조각은 뺀다).
3. 컷 사이 마: 조각 경계 앞뒤로 p95-30dB 아래가 이어진 길이(배속 반영)가 0.2초를 넘으면 적는다.
4. 다시 받아 적기: 미리보기 소리를 whisper로 다시 전사해 보여 준다. 반복·빠진 말은 사람이(모델이) 대본과 눈으로 대조한다.
사용: python pipeline/check_output.py <작업 폴더>
"""
import json, os, sys
import paths  # noqa: E402,F401  (설정·UTF-8)
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import trim  # noqa: E402

work = os.path.abspath(sys.argv[1])
d = json.load(open(os.path.join(work, "draft", "draft_info.json")))
tr = json.load(open(os.path.join(work, "trimmed.json")))
isl = json.load(open(os.path.join(work, "islands.json")))
M = {m["id"]: (k, m) for k, v in d["materials"].items() if isinstance(v, list) for m in v if isinstance(m, dict) and "id" in m}
vids, caps = [], []
for ti, t in enumerate(d["tracks"]):
    for s in t["segments"]:
        k, m = M.get(s["material_id"], ("?", {}))
        a, du = s["target_timerange"]["start"] / 1e6, s["target_timerange"]["duration"] / 1e6
        if k == "videos" and ti == 0:
            vids.append((a, a + du, os.path.basename(m["path"]), s["source_timerange"]["start"] / 1e6, s.get("speed", 1)))
        if k == "texts":
            try:
                caps.append((a, json.loads(m["content"])["text"]))
            except Exception:
                pass
words = [(x["file"], w[1], w[0]) for x in isl for w in x.get("words", [])]
print("자막 싱크(초, +는 자막이 늦음. 0.15초 넘는 것만):")
n = bad = 0
for a, text in sorted(caps):
    seg = next((v for v in vids if v[0] - 1e-3 <= a + 0.02 < v[1]), None)  # 전환 겹침에서 앞 컷을 잡지 않게 0.02초 뒤로 본다
    if not seg:
        continue
    st = seg[3] + (a - seg[0]) * seg[4]
    near = min((w for w in words if w[0] == seg[2]), key=lambda w: abs(w[1] - st), default=None)
    if not near:
        continue
    n += 1
    df = st - near[1]
    if abs(df) > 0.15:
        bad += 1
        print(f"    {df:+.2f}  {a:5.2f}초 「{text}」 ↔ 「{near[2]}」({near[1]:.2f})")
print(f"  자막 {n}개 중 {bad}개")

dbs = {}
def db_of(f):
    if f not in dbs:
        x = trim.rms_db(tr["src"] + f)
        dbs[f] = (x, np.percentile(x, 95))
    return dbs[f]
speed = 1.2
ep = os.path.join(work, "edl.py")
if os.path.exists(ep):
    import importlib.util
    sp = importlib.util.spec_from_file_location("edl", ep); em = importlib.util.module_from_spec(sp); sp.loader.exec_module(em)
    speed = getattr(em, "SPEED", 1.2)
parts = [(c["file"], a, b, ci, c["caption"]) for ci, c in enumerate(tr["clips"]) for a, b in c["parts"]]
print("컷 끝 말 잘림(끝 30ms 음량, p95 대비 dB):")
for (f, a, b, ci, cap), nx in zip(parts, parts[1:]):
    db, p95 = db_of(f)
    if nx[0] == f and abs(nx[1] - b) < 0.011:
        continue
    e = int(round(b * 100))
    tail = db[max(0, e - 3):e].mean() - p95
    if tail > -20:
        print(f"    컷 {ci} {f} {b:.2f}초 끝 {tail:.0f}dB 「{cap[:16]}」")
print("컷 사이 마(0.2초 넘게 조용한 곳):")
for (f, a, b, ci, cap), (f2, a2, b2, ci2, cap2) in zip(parts, parts[1:]):
    db, p95 = db_of(f); db2, p952 = db_of(f2)
    e, s = int(round(b * 100)), int(round(a2 * 100))
    i = e
    while i > int(a * 100) and db[i - 1] < p95 - 30:
        i -= 1
    j = s
    while j < min(len(db2), int(b2 * 100)) and db2[j] < p952 - 30:
        j += 1
    q = ((e - i) + (j - s)) / 100 / speed
    if q > 0.2 and ci not in set(getattr(em, "KEEP_LONG", [])) and ci2 not in set(getattr(em, "KEEP_LONG", [])):
        print(f"    컷 {ci}→{ci2} {q:.2f}초 「{cap[:12]}」→「{cap2[:12]}」")
pv = os.path.join(work, "미리보기.mp4")
if os.path.exists(pv):
    import asr
    r = asr.transcribe(pv, language="ko")
    print("다시 받아 적기:")
    for s in r["segments"]:
        print(f"    {s['start']:5.1f} {s['text'].strip()}")
