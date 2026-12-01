"""잘라 낸 구간이 모두 무음인지, 원본에서 이어지지 않는 컷 경계가 말소리 위에 있지 않은지 소리 크기로 검사한다.
경계 근처 0.3초 안에 무음이 없어 음절 사이 최저점에서 자른 곳은 따로 센다(말이 쉬지 않고 이어진 곳).
사용: python check_cuts.py <trimmed.json>
"""
import json, sys, os
import paths  # noqa: E402,F401  (설정·UTF-8)
sys.path.insert(0, os.path.dirname(__file__))
import trim


def main(path):
    d = json.load(open(path))
    cl, cache, bad, n, dips = d["clips"], {}, 0, 0, []
    for k, c in enumerate(cl):
        f = c["file"]
        db = cache.setdefault(f, trim.rms_db(d["src"] + f))
        thr = trim.threshold(db)
        a, b = c["span"]
        edges = [a] + [x for p in c["parts"] for x in p] + [b]
        for s, e in zip(edges[0::2], edges[1::2]):
            if e - s > 0.005:
                n += 1
                m = db[int(round(s * 100)):int(round(e * 100))].max()
                if m > thr:
                    bad += 1
                    print("말소리 잘림", c["caption"], s, e, round(float(m), 1))
        pj = k > 0 and cl[k - 1]["file"] == f and abs(cl[k - 1]["span"][1] - a) < 1e-6
        nj = k + 1 < len(cl) and cl[k + 1]["file"] == f and abs(cl[k + 1]["span"][0] - b) < 1e-6
        for t, joined in ((c["parts"][0][0], pj), (c["parts"][-1][1], nj)):
            if not joined and trim.voiced_at(db, t, thr):
                dips.append((c["caption"], t))
    print(f"잘라 낸 구간 {n}곳 중 말소리가 섞인 곳 {bad}곳")
    print(f"무음이 없어 음절 사이 최저점에서 자른 경계 {len(dips)}곳: {dips}")
    return bad


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1]) else 0)
