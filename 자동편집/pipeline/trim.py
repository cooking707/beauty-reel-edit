"""EDL의 각 컷 경계를 음성 에너지로 다듬는다.

Whisper 단어 시각은 앞뒤 무음을 포함하거나 말 한가운데를 가르는 경우가 많다. 10ms 단위 RMS를 구해
(1) 컷 경계가 말소리 위에 떨어지면 가장 가까운 무음(없으면 음절 사이 가장 조용한 지점)으로 옮기고,
(2) 컷 안에서는 무음만 잘라 낸다. 문턱은 잡음 바닥 가까이 낮춰 약한 자음·말끝을 말소리로 본다.
사용: python trim.py work/edl_0927.py work/trimmed_0927.json [work/caption_split_0927.json]
자막 시작은 컷 시작(여유 포함)이 아니라 실제 말소리가 시작되는 원본 시각으로 적는다(captions).
"""
import json, os, subprocess, sys, importlib.util
import paths  # noqa: E402,F401  (설정·UTF-8)
import numpy as np

SR = 16000
HOP = 160  # 10ms
PRE, POST = 0.05, 0.08  # 말 앞뒤 여유(초)
GAP = 0.08  # 여유를 붙인 뒤에도 남는 공백이 이보다 길면 잘라 낸다(실제 무음 약 0.21초 이상)


def load_edl(path):
    spec = importlib.util.spec_from_file_location("edl", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def rms_db(path):
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    n = len(x) // HOP
    r = np.sqrt((x[: n * HOP].reshape(n, HOP) ** 2).mean(1) + 1e-10)
    return 20 * np.log10(r)


def threshold(db):
    """말소리 문턱. 잡음 바닥(p20)+10dB와 상위 소리(p95)-34dB 중 큰 값.
    예전 값(p95-25)은 -53dB 안팎이라 ㅎ·ㅅ 같은 약한 자음과 흐려지는 말끝을 공백으로 잘랐다."""
    return max(np.percentile(db, 95) - 34, np.percentile(db, 20) + 10)


def voiced_at(db, t, thr):
    i = int(round(t * 100))
    return db[max(0, i - 2):i + 3].max() > thr


def snap_start(db, a, thr):
    """컷 시작이 말소리 위면 앞쪽으로 가장 가까운 무음까지 당긴다(0.3초 안). 없으면 음절 사이 최저점."""
    if not voiced_at(db, a, thr):
        return a
    ia = int(round(a * 100))
    for i in range(ia, max(0, ia - 30), -1):
        if db[i] <= thr:  # 무음 안쪽으로 PRE만큼 여유를 두되 무음을 넘지 않는다
            j = i
            while j > i - int(PRE * 100) and j > 0 and db[j - 1] <= thr:
                j -= 1
            return j / 100
    lo, hi = max(0, ia - 15), ia + 8
    return (lo + int(np.argmin(db[lo:hi]))) / 100


def snap_end(db, b, thr):
    """컷 끝이 말소리 위면 뒤쪽으로 가장 가까운 무음까지 늘린다(0.3초 안). 없으면 음절 사이 최저점."""
    if not voiced_at(db, b, thr):
        return b
    ib = int(round(b * 100))
    for i in range(ib, min(len(db), ib + 30)):
        if db[i] <= thr:  # 무음 안쪽으로 POST만큼 여유를 두되 무음을 넘지 않는다
            j = i
            while j < i + int(POST * 100) and j + 1 < len(db) and db[j + 1] <= thr:
                j += 1
            return (j + 1) / 100
    lo, hi = max(0, ib - 8), min(len(db), ib + 20)
    return (lo + int(np.argmin(db[lo:hi]))) / 100


def split_voiced(db, a, b):
    """[a,b] 안에서 말소리 구간들을 돌려준다. 앞뒤 여유를 붙인 뒤 GAP보다 짧은 공백은 이어 붙인다."""
    ia, ib = int(round(a * 100)), min(int(round(b * 100)), len(db))
    thr = threshold(db)
    v = db[ia:ib] > thr
    runs, i = [], 0
    while i < len(v):
        if v[i]:
            j = i
            while j < len(v) and v[j]:
                j += 1
            runs.append([i, j])
            i = j
        else:
            i += 1
    # 30ms 미만이고 문턱보다 크게 튀지 않으며 0.3초 안에 다른 말소리가 없는 조각만 잡음(딸깍 소리)으로 보고 버린다.
    # 말 사이에 낀 짧은 조각은 자음일 수 있어 남긴다.
    def isolated(k):
        s, e = runs[k]
        near = [r for j, r in enumerate(runs) if j != k and r[0] - e < 30 and s - r[1] < 30]
        return not near
    runs = [r for k, r in enumerate(runs)
            if (r[1] - r[0]) >= 3 or db[ia + r[0]:ia + r[1]].max() > thr + 12 or not isolated(k)]
    pad = [[max(0, s - int(PRE * 100)), min(ib - ia, e + int(POST * 100))] for s, e in runs]
    merged = []
    for r in pad:
        if merged and (r[0] - merged[-1][1]) / 100 < GAP:
            merged[-1][1] = max(merged[-1][1], r[1])
        else:
            merged.append(r)
    out = [(round((ia + s) / 100, 3), round((ia + e) / 100, 3)) for s, e in merged]
    return out or [(a, b)]


def snap_clips(clips, cache):
    """EDL 컷 경계를 무음 쪽으로 옮긴다. 원본에서 바로 이어지는 경계(같은 파일, 끝=다음 시작)는 소리가
    끊기지 않으므로 그대로 둔다. 옮긴 결과 앞 컷 끝이 다음 컷 시작을 넘으면 두 컷을 이어진 경계로 만든다."""
    out = [list(c) for c in clips]
    for k, c in enumerate(out):
        f, a, b = c[0], c[1], c[2]
        db, thr = cache[f], threshold(cache[f])
        prev_joined = k > 0 and out[k - 1][0] == f and abs(clips[k - 1][2] - a) < 1e-6
        next_joined = k + 1 < len(clips) and clips[k + 1][0] == f and abs(clips[k + 1][1] - b) < 1e-6
        if not prev_joined:
            a = snap_start(db, a, thr)
            if k > 0 and out[k - 1][0] == f and out[k - 1][2] > a:
                a = out[k - 1][2]  # 앞 컷과 겹치지 않게
        if not next_joined:
            b = snap_end(db, b, thr)
            if k + 1 < len(clips) and clips[k + 1][0] == f and b > clips[k + 1][1]:
                b = clips[k + 1][1]  # 다음 컷 시작을 넘으면 거기서 이어 붙인다
        c[1], c[2] = round(a, 3), round(b, 3)
    return out


def onset(db, s, e, thr):
    """[s,e]에서 처음 말소리가 문턱을 넘는 원본 시각"""
    i0 = int(round(s * 100))
    v = np.where(db[i0:int(round(e * 100))] > thr)[0]
    return round((i0 + v[0]) / 100, 3) if len(v) else s


def snap_split(db, t, thr, parts):
    """자막을 나눌 원본 시각 t를 가까운 음절 사이 최저점(±0.12초) 뒤 첫 말소리로 옮긴다.
    t 근처에 잘라 낸 공백이 있으면 그 공백 뒤 조각의 첫 말소리로 한다."""
    for (s0, e0), (s1, e1) in zip(parts, parts[1:]):
        if abs(t - s1) < 0.25 or e0 <= t <= s1:
            return onset(db, s1, e1, thr)
    it = int(round(t * 100))
    lo, hi = it - 12, it + 13
    k = lo + int(np.argmin(db[lo:hi]))
    return round(k / 100, 3)


def main(edl_path, out_path, split_path=None):
    m = load_edl(edl_path)
    splits = {}
    if split_path:
        splits = {int(k): v for k, v in json.load(open(split_path)).items() if not k.startswith("_")}
    src = paths.src_dir(os.path.dirname(os.path.abspath(edl_path)), getattr(m, "SRC", None))
    cache = {}
    for c in m.CLIPS:
        if c[0] not in cache:
            cache[c[0]] = rms_db(src + c[0])
    snapped = snap_clips(m.CLIPS, cache)
    # EDL의 HOLD(컷 번호): 말 없이 바르는 시연 컷은 경계를 옮기거나 무음을 자르지 않고 통째로 둔다(2026-10-23 사용자 "바르는 장면 2초")
    hold = set(getattr(m, "HOLD", []))
    for ci in hold:
        snapped[ci][1], snapped[ci][2] = m.CLIPS[ci][1], m.CLIPS[ci][2]
    # EDL의 FIXED_END {컷: 초}(2026-11-03): 컷 끝을 무음 쪽으로 옮기지 않고 그 시각에 고정한다.
    # 다시 말하기 직전(「없이」 뒤 「깔」)이나 아주 작은 말끝(「먹어요」의 「요」)처럼 음량만으로는 경계를 못 잡는 곳
    fixed_end = {int(k): v for k, v in getattr(m, "FIXED_END", {}).items()}
    for ci, t in fixed_end.items():
        snapped[ci][2] = t
    out = []
    for ci, (orig, (f, a, b, cap, sfx, zoom, trans)) in enumerate(zip(m.CLIPS, snapped)):
        db, thr = cache[f], threshold(cache[f])
        parts = [(a, b)] if ci in hold else split_voiced(db, a, b)
        if ci in fixed_end:
            parts = [p for p in parts if p[0] < b]
            parts[-1] = (parts[-1][0], b)
        first = onset(db, parts[0][0], parts[0][1], thr)
        # 나눔 시각이 "=초" 문자열이면 전사로 확인한 값이라 옮기지 않는다
        caps = [[t, first if at is None else float(at[1:]) if isinstance(at, str) else snap_split(db, at, thr, parts)]
                for t, at in splits.get(ci, [[cap, None]])]
        out.append(dict(file=f, edl=[orig[1], orig[2]], span=[a, b], parts=parts, caption=cap, captions=caps,
                        sfx=sfx, zoom=zoom, transition=trans))
        dur = sum(e - s for s, e in parts)
        moved = "" if (a, b) == (orig[1], orig[2]) else f" (경계 {orig[1]:.2f}-{orig[2]:.2f} → {a:.2f}-{b:.2f})"
        print(f"{f:10} {a:6.2f}-{b:6.2f} -> {len(parts)}조각 {dur:4.2f}s {cap}{moved}")
    json.dump(dict(src=src, clips=out, before_pip=list(m.BEFORE_PIP)), open(out_path, "w"), ensure_ascii=False, indent=1)
    print("total", round(sum(e - s for c in out for s, e in c["parts"]), 2), "s")


if __name__ == "__main__":
    main(*sys.argv[1:4])
