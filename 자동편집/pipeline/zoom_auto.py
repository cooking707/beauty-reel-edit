"""EDL의 확대대상(얼굴 부위 이름)을 얼굴 좌표(points_*.json, vision_points.py)로 바꿔 zoom json을 만든다.

0927에서는 프레임 시트를 보고 컷마다 [x, y, 배율]을 손으로 적었다. 여기서는 컷 구간 프레임들의 얼굴 좌표
중앙값으로 정한다. 검지 끝이 얼굴 근처에서 믿을 만하게 잡히면 부위 좌표와 반씩 섞는다.
사물 확대(product): 손에 든 제품·브러쉬. 손끝 근처의 사각형(vision_rects, 얼굴과 겹치지 않는 것)을 골라 그 중심으로
2배 확대한다. 길쭉한 사각형(브러쉬)은 위쪽 끝(브러쉬 머리)을 잡는다. 0929 사용자 확대 3곳과 11~19px 차이.
가벼운 확대(punch): 화면 가운데 1.15배. 강조 문장용(사용자 0929 "콧볼 경계 풀어줌", "레이어링").
출력 형식은 work/zoom_0927.json과 같다: {컷 번호: [x, y, 배율]}, x·y는 360x640 기준.
사용: python zoom_auto.py <작업 폴더>   (edl.py와 points_<파일명>.json을 읽어 zoom.json을 쓴다)
"""
import importlib.util, json, math, os, statistics as st, subprocess, sys
import paths  # noqa: E402,F401  (설정·UTF-8)

HERE = os.path.dirname(os.path.abspath(__file__))
PART_FILL = 0.62  # 부위 확대: 얼굴 너비가 화면 너비의 이 비율×2가 되게(=얼굴 절반쯤이 화면을 채움)
FACE_FILL = 0.80  # 얼굴 전체 확대: 얼굴 너비가 화면의 80%
PRODUCT_SCALE, PUNCH_SCALE = 2.0, 1.15
# 2026-10-11 사용자: 부정·긍정·강조 대사 컷은 110% 확대(화면이 단조롭지 않게). 확대 지정이 없는 컷에만.
MOOD_KEYS, MOOD_SCALE = {"negative", "positive", "result", "hook2", "surprise", "funny"}, 1.10


def product_point(fr, rects):
    """손끝 근처, 얼굴과 겹치지 않는 사각형의 중심(길쭉하면 위쪽 끝). 없으면 손끝 평균. 0~1 좌표."""
    tips = [h[k][:2] for h in fr.get("hands", []) for k in ("indexTip", "thumbTip", "middleTip")
            if k in h and h[k][2] > 0.5]
    if not tips:
        return None
    g = (st.mean(t[0] for t in tips), st.mean(t[1] for t in tips))
    face = fr.get("face", {}).get("box")
    best = None
    for x, y, w, h in rects:
        area = w * h
        if not 0.004 < area < 0.15:
            continue
        if face:
            fx, fy, fw, fh = face
            ov = max(0, min(x + w, fx + fw) - max(x, fx)) * max(0, min(y + h, fy + fh) - max(y, fy))
            if ov > 0.3 * area:
                continue
        ex, ey = max(x - g[0], 0, g[0] - x - w) * 360, max(y - g[1], 0, g[1] - y - h) * 640
        score = math.hypot(ex, ey) - 0.3 * math.sqrt(area * 360 * 640)
        cy = y + 0.1 * h if h * 640 > 3 * w * 360 else y + h / 2
        if best is None or score < best[0]:
            best = (score, x + w / 2, cy)
    return best[1:] if best else g


def load(path):
    spec = importlib.util.spec_from_file_location("edl", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def target(face, hands, label):
    """부위 이름 → (x, y, 배율). 좌표는 0~1, 원점 왼쪽 위."""
    e1, e2, n, l = face["leftEye"], face["rightEye"], face["nose"], face["outerLips"]
    bx, by, bw, bh = face["box"]
    eyes = [(e1[0] + e2[0]) / 2, (e1[1] + e2[1]) / 2]
    ed = abs(e1[0] - e2[0])
    # 바르는 쪽: 얼굴 근처 손가락 끝이 코보다 오른쪽이면 화면 오른쪽 볼
    tips = [h[k][:2] for h in hands for k in ("indexTip", "middleTip") if k in h and h[k][2] > 0.5
            and bx - 0.1 < h[k][0] < bx + bw + 0.1 and by - 0.1 < h[k][1] < by + bh + 0.1]
    side = 1 if not tips or st.mean(t[0] for t in tips) >= n[0] else -1
    eye = max(e1, e2, key=lambda e: e[0] * side)
    if label == "face":
        return bx + bw / 2, by + bh / 2, FACE_FILL / bw
    if label == "nose":  # 코 전체(콧볼 양쪽)가 들어오게 부위 확대보다 조금 덜 당긴다
        return n[0], n[1], 0.85 * PART_FILL / (bw / 2)
    if label == "cheek":
        p = [eye[0] + side * 0.15 * ed, eye[1] + 0.45 * (l[1] - eye[1])]
    elif label == "under_eye":
        p = [eye[0], eye[1] + 0.30 * (l[1] - eye[1])]
    elif label == "nose_side":
        p = [n[0] + side * 0.30 * ed, n[1]]
    elif label == "lips":  # 입술 바르기 시연(2026-10-23 바세린 입술). 손가락이 입을 가리면 outerLips가 위로 잡혀
        p = [l[0], l[1] + 2.0 * (l[1] - n[1])]  # 그대로 쓰면 입술이 화면 아래 3/4에 걸려 자막에 가렸다
        return p[0], p[1], 0.9 * PART_FILL / (bw / 2)
    elif label == "jaw":
        p = [l[0], l[1] + 0.4 * (l[1] - n[1])]
    elif label == "forehead":
        b1, b2 = face.get("leftEyebrow", e1), face.get("rightEyebrow", e2)
        brow = [(b1[0] + b2[0]) / 2, (b1[1] + b2[1]) / 2]
        p = [brow[0], brow[1] - 0.6 * (n[1] - brow[1])]
    else:
        raise ValueError(label)
    near = [t for t in tips if abs(t[0] - p[0]) < 0.6 * bw and abs(t[1] - p[1]) < 0.6 * bh]
    if near and label in ("cheek", "under_eye", "nose_side"):
        p = [(p[0] + st.mean(t[0] for t in near)) / 2, (p[1] + st.mean(t[1] for t in near)) / 2]
    return p[0], p[1], PART_FILL / (bw / 2)


def main(work):
    m = load(os.path.join(work, "edl.py"))
    out_path = os.path.join(work, "zoom.json")
    pts = {}
    out = {"_설명": "컷 번호: [x, y, 배율]. zoom_auto.py가 Vision 얼굴 좌표로 계산. 360x640 기준."}
    cap_keys = {ci: {x[2].split("@")[0] for x in v if len(x) > 2 and x[2]} for ci, v in getattr(m, "CAPTION_SPLIT", {}).items()}
    for ci, (f, a, b, cap, sfx, zoom, trans) in enumerate(m.CLIPS):
        if not zoom and getattr(m, "MOOD_ZOOM", True) and ({(sfx or "").split("@")[0]} | cap_keys.get(ci, set())) & MOOD_KEYS:
            if out.get(str(ci - 1)) == [180, 320, MOOD_SCALE]:  # 연달아 나오면 100%↔110% 번갈아(같은 확대가 길게 이어지면 단조롭다)
                continue
            out[str(ci)] = [180, 320, MOOD_SCALE]
            print(f"컷 {ci:2} 감정 확대 가운데 {MOOD_SCALE}배  {cap}")
            continue
        if not zoom:
            continue
        if f not in pts:
            pts[f] = json.load(open(os.path.join(work, f"points_{os.path.splitext(f)[0]}.json")))["frames"]
        if zoom == "punch":
            out[str(ci)] = [180, 320, PUNCH_SCALE]
            print(f"컷 {ci:2} punch      가운데 {PUNCH_SCALE}배  {cap}")
            continue
        if zoom == "product":
            fr_in = [fr for fr in pts[f] if a <= fr["t"] <= b]
            import vision_rects  # Mac Vision 대신 OpenCV(2026-12 Windows 키트)
            res = vision_rects.detect(paths.src_dir(work, getattr(m, "SRC", None)) + f, [fr["t"] for fr in fr_in])
            rect_by_t = {round(x["t"], 2): x["rects"] for x in res}
            got = [p for fr in fr_in if (p := product_point(fr, rect_by_t.get(round(fr["t"], 2), [])))]
            # 대상이 컷 안에서 크게 움직이면(그릇이 갑자기 들어오는 등) 2배로는 벗어난다(2026-10-11 사용자).
            # 키프레임 대신 모든 위치가 들어오게 배율을 낮춘다(최소 1.15). 중심은 위치 범위의 가운데.
            if got:
                xs, ys = sorted(p[0] for p in got), sorted(p[1] for p in got)
                q = lambda v, f: v[min(len(v) - 1, max(0, int(round(f * (len(v) - 1)))))]
                x0, x1, y0, y1 = q(xs, 0.1), q(xs, 0.9), q(ys, 0.1), q(ys, 0.9)  # 튀는 검출값(상하위 10%)은 뺀다
                sw, sh = (x1 - x0) * 360 + 140, (y1 - y0) * 640 + 180
                fit = min(PRODUCT_SCALE, 360 / sw, 640 / sh)
                if fit < PRODUCT_SCALE:
                    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                    s_fit = round(max(1.15, fit), 2)
                    out[str(ci)] = [round(cx * 360), round(cy * 640), s_fit]
                    print(f"컷 {ci:2} product    움직임이 커서 한 화면에 담음 x={cx*360:.0f} y={cy*640:.0f} 배율 {s_fit}  {cap}")
                    continue
            got = [(x, y, PRODUCT_SCALE) for x, y in got]
        else:
            got = [target(fr["face"], fr.get("hands", []), zoom) for fr in pts[f]
                   if a <= fr["t"] <= b and "face" in fr and "nose" in fr["face"] and "outerLips" in fr["face"]]
        if not got:
            print(f"컷 {ci} {cap}: 얼굴 좌표 없음 → 확대 생략")
            continue
        x, y, s = (st.median(v[i] for v in got) for i in range(3))
        s = round(min(2.4, max(1.25, s)), 2)
        spread = max(v[0] for v in got) - min(v[0] for v in got), max(v[1] for v in got) - min(v[1] for v in got)
        out[str(ci)] = [round(x * 360), round(y * 640), s]
        print(f"컷 {ci:2} {zoom:10} x={x * 360:5.0f} y={y * 640:5.0f} 배율 {s}  프레임 {len(got)}  흔들림 {spread[0] * 360:.0f}px/{spread[1] * 640:.0f}px  {cap}")
    # 같은 부위를 잇달아 확대하는 컷들은 위치·배율을 하나로 맞춘다(편집규칙 5절: 같은 동작이면 같은 배율·위치 유지).
    # 컷마다 조금씩 다르면 화면이 컷마다 튄다.
    ids = [ci for ci, c in enumerate(m.CLIPS) if str(ci) in out]
    groups = []
    for ci in ids:
        if groups and groups[-1][-1] == ci - 1 and m.CLIPS[ci][5] == m.CLIPS[ci - 1][5] \
                and m.CLIPS[ci][5] not in ("product", "punch") and m.CLIPS[ci][0] == m.CLIPS[ci - 1][0]:  # 사물은 컷마다 다르다
            groups[-1].append(ci)
        else:
            groups.append([ci])
    for g in groups:
        if len(g) > 1:
            v = [round(st.median(out[str(ci)][i] for ci in g), 2) for i in range(3)]
            for ci in g:
                out[str(ci)] = [round(v[0]), round(v[1]), v[2]]
            print(f"컷 {g[0]}~{g[-1]} 묶음 → {out[str(g[0])]}")
    for ci, v in getattr(m, "ZOOM_SET", {}).items():  # 손으로 정한 확대 [x, y, 배율](360x640 기준, 2026-11-30)
        out[str(ci)] = list(v)
        print(f"컷 {ci:2} 지정 확대 {list(v)}")
    json.dump(out, open(out_path, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
