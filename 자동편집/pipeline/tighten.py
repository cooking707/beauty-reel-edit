"""trim.py가 남긴 '마'(숨소리·말끝 잔향·방 소음이 깔린 틈)를 한 번 더 잘라 낸다.

trim.py의 문턱은 약한 자음과 말끝을 지키려고 잡음 바닥 가까이(p95-34, 약 -64dB) 낮춰 두어서, 숨소리나 잔향은 말소리로 보고
조각 앞뒤에 남긴다. 0929 콧볼 축소에서 결과물에 0.1초 이상 조용한 구간이 117곳·17초 남았고 대부분이 조각 앞뒤였다
("마가 많이 뜬다"). 섬 전사의 단어 구간은 실제 발음보다 길게 잡혀("툭" 한 글자 0.86초) 보호 기준으로 쓸 수 없었다.

여기서는 더 높은 문턱(p95-Q)으로 본다.
1. 조각 앞: 첫 소리가 문턱을 넘기 HEAD_KEEP초 전까지 당긴다.
2. 조각 뒤: 마지막 소리가 문턱 아래로 떨어진 뒤 TAIL_KEEP초까지만 남긴다.
3. 조각 안: MIN_GAP초 넘게 문턱 아래인 틈을 자르고 양쪽에 KEEP초를 남긴다.
말끝이 잘렸는지는 다음 단계 verify_cuts.py(다시 전사해 사라진 글자 검사)로 확인한다.
사용: python tighten.py <작업 폴더>   (trimmed.json을 고쳐 쓰고 원본은 trimmed.before_tighten.json으로 둔다)
"""
import json, os, shutil, sys
import paths  # noqa: E402,F401  (설정·UTF-8)
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
import trim  # noqa: E402

Q = float(os.environ.get("TIGHT_Q", 18))  # 문턱 = 파일 p95 - Q dB
HEAD_KEEP, TAIL_KEEP = float(os.environ.get("TIGHT_HEAD", 0.04)), float(os.environ.get("TIGHT_TAIL", 0.06))  # 2026-10-23 사용자 "마를 아예 없애줘": 0.08/0.10 → 0.04/0.06
# 문장 안 쉼은 0.3초 이상만 자르고 양쪽에 0.1초 숨을 남긴다. 0.5초보다 짧은 조각은 옆 조각과 잇는다
# (2026-10-11 사용자 "느린 부분까지 잘라 말이 뚝뚝 끊기고 발음이 뭉개진다". 예전 0.10/0.03은 최소 0.07초 조각)
# 2026-10-23 사용자 "말마다 완전 타이트하게, 마를 아예 없애줘" → 0.12초 이상 쉼을 자르고 0.04초만 남긴다(10-11 기준 0.30/0.10/0.5를 대체)
# 2026-11-12 면접 「전반적으로 마 뜨는 부분 타이트하게」: 값은 환경 변수로 일감마다 조인다(run_v2.sh). 기본값은 그대로
MIN_GAP, KEEP = float(os.environ.get("TIGHT_MINGAP", 0.12)), float(os.environ.get("TIGHT_KEEP", 0.04))
MIN_PART = float(os.environ.get("TIGHT_MINPART", 0.3))
# 같은 파일에서 이어지는 두 컷 사이 틈이 JOIN_GAP초 이하면 잘라 내지 않고 뒤 컷에 붙인다(2026-11-04 1101 아쿠아퍼).
# 5차에서 자막·덮기·확대 때문에 컷을 단어 경계에서 나눈 다섯 곳(「컨실러」「보호막을」「잡아줘서」「첫 번째」「두 번째」)은 틈이 빠지고
# 첫소리·말꼬리가 깎였다. 3차는 같은 자리를 끝=시작으로 이어 두어 온전했고, 대표 최종본도 그대로였다
JOIN_GAP = float(os.environ.get("TIGHT_JOIN", 0.25))
# 2026-11-20 대표 캡컷 수정본(1116 다이소 스킨팩·1117 박트리안) 대조:
# (1) 이을 때 뒤 컷 머리는 EDL 시작(강제 정렬한 첫 단어 시작) - HEAD_KEEP까지만 당긴다. 앞 컷 끝까지 당기면 앞 문장 끝 숨이 붙어
#     대표가 세 곳(1.mp4 4.98→5.25, 3.mov 10.87→11.15, 4.mp4 14.61→14.84) 모두 잘라 냈다. 11-04에 앞 컷 끝까지 당긴 것은
#     컷 시작이 whisper 값이라 한 음절 늦었기 때문이고, 11-14부터는 align_islands로 단어 시작을 맞춘다.
# (2) 다음 컷과 잇지 않는 컷 끝(문장 끝, 다른 파일로 넘어감, 영상 끝)은 말꼬리를 TAIL_SENT초 더 남긴다.
#     대표가 1114·1116·1117 세 편에서 같은 자리를 +0.12~0.44초(가운데 약 0.16초) 늘렸다.
JOIN_HEAD_EDL = os.environ.get("TIGHT_JOIN_EDL", "1") == "1"
TAIL_SENT = float(os.environ.get("TIGHT_TAIL_SENT", 0.15))
GAP_SOFT = os.environ.get("TIGHT_GAPSOFT") == "1"
DROP_CLICK = os.environ.get("TIGHT_DROPCLICK") == "1"


def merge_short(parts, min_len=MIN_PART):
    """min_len보다 짧은 조각을 가까운 옆 조각과 이어 붙인다(사이 틈도 살린다)."""
    ps = [list(p) for p in parts]
    while len(ps) > 1:
        k = min(range(len(ps)), key=lambda i: ps[i][1] - ps[i][0])
        if ps[k][1] - ps[k][0] >= min_len:
            break
        if k == 0:
            j = 1
        elif k == len(ps) - 1:
            j = k - 1
        else:
            j = k - 1 if ps[k][0] - ps[k - 1][1] <= ps[k + 1][0] - ps[k][1] else k + 1
        a, b = min(k, j), max(k, j)
        ps[a:b + 1] = [[ps[a][0], ps[b][1]]]
    return [tuple(p) for p in ps]


QT = float(os.environ.get("TIGHT_QT", 0))  # 말끝 문턱 = p95 - QT dB(0이면 Q와 같다). 2026-11-03 면접 「컷 끝마다 말이 씹힌다」 → 26


def soft_end(db, thr_t, i, i1):
    """i 프레임부터 말끝 문턱 위가 이어지는 동안 앞으로 민다(약한 말끝 「-다」를 지킨다)."""
    while i < i1 and db[i] >= thr_t:
        i += 1
    return i


def tighten_part(db, thr, s, e):
    i0, i1 = int(round(s * 100)), int(round(e * 100))
    v = np.where(db[i0:i1] >= thr)[0]
    if not len(v):
        return [(s, e)]  # 문턱을 넘는 소리가 없으면 손대지 않는다
    thr_t = thr - (QT - Q) if QT > Q else thr
    a = max(s, (i0 + v[0]) / 100 - HEAD_KEEP)
    b = min(e, soft_end(db, thr_t, i0 + v[-1] + 1, i1) / 100 + TAIL_KEEP)
    out, cur = [], a
    # 2026-11-12 면접 5일차 「있습니다」의 약한 「습니」(-19~-22dB)가 쉼으로 잘렸다. 말끝 문턱(QT)을 쓰는 일감은
    # 문장 안 쉼도 그 문턱 아래로 떨어진 곳만 쉼으로 본다
    loud = db[int(round(a * 100)):int(round(b * 100))] >= (thr_t if GAP_SOFT else thr)
    k = 0
    while k < len(loud):
        if not loud[k]:
            j = k
            while j < len(loud) and not loud[j]:
                j += 1
            if (j - k) / 100 >= MIN_GAP and k > 0 and j < len(loud):
                ia = int(round(a * 100))
                k2 = soft_end(db, thr_t, ia + k, ia + j) - ia  # 쉼 앞 말끝도 약한 소리까지 남긴다
                if (j - k2) / 100 < MIN_GAP:
                    k = j
                    continue
                t0 = a + k2 / 100
                t1 = a + j / 100
                out.append((round(cur, 3), round(t0 + KEEP, 3)))
                cur = t1 - KEEP
            k = j
        else:
            k += 1
    out.append((round(cur, 3), round(b, 3)))
    return [(x, y) for x, y in out if y - x > 0.001]


def main(work):
    work = os.path.abspath(work)
    tp = os.path.join(work, "trimmed.json")
    d = json.load(open(tp))
    cache, before, after = {}, 0.0, 0.0
    # EDL의 KEEP_LONG(컷 번호): 제품이 나오는 컷 등은 마를 자르지 않고 길게 둔다(2026-10-11 사용자)
    keep, fixed_end = set(), {}
    ep = os.path.join(work, "edl.py")
    if os.path.exists(ep):
        import importlib.util
        spec = importlib.util.spec_from_file_location("edl", ep)
        em = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(em)
        keep = set(getattr(em, "KEEP_LONG", []))
        fixed_end = {int(k): v for k, v in getattr(em, "FIXED_END", {}).items()}  # 컷 끝 고정(trim.py와 같은 값)
    orig_head = [c["parts"][0][0] for c in d["clips"]]  # EDL 시작(다듬기 전)
    for ci, c in enumerate(d["clips"]):
        if ci in keep:
            c["parts"] = [list(p) for p in merge_short(c["parts"])]
            continue
        path = d["src"] + c["file"]
        if path not in cache:
            db = trim.rms_db(path)
            cache[path] = (db, np.percentile(db, 95) - Q)
        db, thr = cache[path]
        parts = [list(p) for p in c["parts"]]
        if QT:
            # 컷 맨 앞·맨 뒤 조각이 말끝 문턱도 한 번 넘지 않으면 숨소리다. 남기면 merge_short가 옆 조각과 이으면서
            # 사이 무음까지 살린다(2026-11-03 면접 「이렇게요→이건 너무 기본인데」 사이 0.49초 마)
            thr_t = thr - (QT - Q) if QT > Q else thr
            quiet = lambda p: db[int(round(p[0] * 100)):int(round(p[1] * 100))].max(initial=-200) < thr_t
            while len(parts) > 1 and quiet(parts[0]):
                parts.pop(0)
            while len(parts) > 1 and quiet(parts[-1]):
                parts.pop()
        new = []
        for s, e in parts:
            before += e - s
            new += tighten_part(db, thr, s, e)
        if DROP_CLICK and len(new) > 1:
            # 문턱을 넘는 소리가 0.03초 이하인 짧은 조각은 입소리·딸깍이다. 남기면 merge_short가 옆 조각과 이으며 사이 무음을 되살린다
            # (2026-11-12 면접 6일차 「은근히」 뒤 0.41초 마)
            keepers = [p for p in new if p[1] - p[0] >= 0.15 or (db[int(round(p[0] * 100)):int(round(p[1] * 100))] >= thr).sum() > 3]
            new = keepers or new
        new = merge_short(new)
        if ci in fixed_end:
            new[-1] = (new[-1][0], fixed_end[ci])
        c["parts"] = [list(p) for p in new]
        after += sum(b - a for a, b in new)
        # 자막 시작이 잘려 나간 앞부분에 있으면 첫 조각 시작으로 옮긴다
        for cap in c.get("captions", []):
            if cap[1] < new[0][0]:
                cap[1] = new[0][0]
    # 같은 파일에서 이어지는 컷 사이 짧은 틈은 살려 뒤 컷 앞에 붙인다(JOIN_GAP). 앞 컷 끝을 고정한 컷(FIXED_END)은 다시 말한 부분을 자른 자리라 제외
    joined = 0
    for ci in range(1, len(d["clips"])):
        p, c = d["clips"][ci - 1], d["clips"][ci]
        if p["file"] != c["file"] or (ci - 1) in fixed_end:
            continue
        gap = c["parts"][0][0] - p["parts"][-1][1]
        db, thr = cache.get(d["src"] + c["file"], (None, None))
        # 틈 안에 문턱(p95-Q)을 넘는 소리가 있으면 일부러 뺀 군말(「음」)일 수 있어 잇지 않는다. 숨·약한 첫 자음(-22~-44dB)만 있는 틈만 잇는다
        loud = db is not None and db[int(round(p["parts"][-1][1] * 100)):int(round(c["parts"][0][0] * 100))].max(initial=-200) >= thr
        if 0 < gap <= JOIN_GAP and not loud:
            new_head = p["parts"][-1][1]
            if JOIN_HEAD_EDL:
                new_head = max(new_head, orig_head[ci] - HEAD_KEEP)
            if new_head < c["parts"][0][0]:
                after += c["parts"][0][0] - new_head
                c["parts"][0][0] = round(new_head, 3)
            c["_joined"] = True
            joined += 1
    if joined:
        print(f"컷 사이 짧은 틈 {joined}곳을 살렸다(JOIN_GAP {JOIN_GAP}초 이하, 머리는 EDL 시작-{HEAD_KEEP}초까지)")
    # 잇지 않는 컷 끝은 말꼬리를 TAIL_SENT초 더 남긴다(다음 같은 파일 컷 시작 0.02초 앞, 파일 끝을 넘지 않는다)
    tailed = 0
    if TAIL_SENT > 0:
        clips = d["clips"]
        for ci, c in enumerate(clips):
            if ci in fixed_end:  # KEEP_LONG 컷도 말꼬리는 늘린다(1117 「가라앉았지?」 6.12→6.41)
                continue
            nx = clips[ci + 1] if ci + 1 < len(clips) else None
            if nx is not None and nx.get("_joined"):
                continue
            end = c["parts"][-1][1]
            lim = end + TAIL_SENT
            db, _ = cache.get(d["src"] + c["file"], (None, None))
            if db is not None:
                lim = min(lim, len(db) / 100)
            if nx is not None and nx["file"] == c["file"] and nx["parts"][0][0] >= end:
                lim = min(lim, nx["parts"][0][0] - 0.02)
            if lim > end + 0.01:
                after += lim - end
                c["parts"][-1][1] = round(lim, 3)
                tailed += 1
        print(f"잇지 않는 컷 끝 {tailed}곳에 말꼬리 {TAIL_SENT}초를 더 남겼다")
    for c in d["clips"]:
        c.pop("_joined", None)
    json.dump(d, open(tp, "w"), ensure_ascii=False, indent=1)
    print(f"마 다듬기(p95-{Q:g}dB): {before:.2f}s → {after:.2f}s")


if __name__ == "__main__":
    main(sys.argv[1])
