"""사용자가 직접 마감한 캡컷 draft에 노크 강의안 자막 샘플(54~61쪽) 디자인만 입혀 새 draft_info.json으로 쓴다.
컷·확대·효과음·배속은 건드리지 않는다(2026-10-07 사용자: "편집 퀄리티는 내가 한 게 가장 좋다, 자막 디자인만 노크 샘플 참고").

텍스트 종류는 내용으로 가린다.
- 훅 제목(빨강 배경 프리셋)  → 2단 라벨(55·56쪽): 윗줄 흰 글자+분홍 배경, 아랫줄 분홍 글자+흰 배경(색 맞바꿈),
                              조선굴림체 15, 자간 -1, 너비 77%·높이 135%, 배경 너비 36%·높이 0%·각진 모서리
- "N) …" 단계               → 같은 라벨(분홍 배경 흰 글자), 자막 자리
- "(…)" 괄호 안내            → 둥근 라벨(58쪽): 부크크 명조 Light 9, 검정 글자, 연분홍 배경, 둥근 100%·높이 28%·너비 23%, 자간 -3
- CTA("저장하고/…")          → 2단 라벨 두 개로 나눠 색 맞바꿈, 타자기 애니메이션 유지
- BANG_TEXTS                 → 때려박는 자막(54쪽): 장체(너비 68%·높이 182%), 분홍
- 제품명(분홍 박스)          → 그대로
- 나머지 자막                → 얇은 테두리 3 + 그림자(69쪽 검정 90%·거리 2·-26°), 자간 -2
점 색은 영상마다 소품에서 뽑아 하나로 통일한다(55쪽 "소품, 의상, 배경에서 포인트 컬러 추출", 2026-10-07 사용자 결정).
제품명 박스도 점 색으로 바꾼다. 연한 배경(둥근 라벨)은 점 색을 흰색과 75% 섞는다.
사용: python knock_restyle.py <입력 draft_info.json> <출력 draft_info.json> <점 색 #RRGGBB> <훅 제목 아랫줄>
점 색 뽑기: prop_color(src 폴더, [(파일, 초), ...]) — 제품·도구가 크게 보이는 프레임에서 채도 0.65·명도 0.75 넘는 픽셀의
가장 많은 색상(15° 묶음) 중앙값.
"""
import copy, json, os, re, sys, uuid
import paths  # noqa: E402,F401  (설정·UTF-8)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import knock_styles as K  # noqa: E402

PINK, LIGHT_PINK = "#FF6EBD", "#FFD6EC"  # main()에서 점 색으로 바뀐다
# 라벨 글자색. 밝은 점 색(웜톤 버터 크림 #F4E6C8, 2026-10-23 사용자)이면 흰 글자가 안 읽혀 갈색을 쓴다.
# 2단 라벨 아랫줄은 두 색을 뒤집는다(점 색 글자 + 글자색 바탕)
INK = "#FFFFFF"
# 훅 2단 라벨 위치(캡컷 y, 위가 +). 예전 0.60/0.43은 소정님 얼굴(눈·코)을 가렸다 → 턱 아래 가슴 위로(2026-10-23 사용자 "얼굴 보이게")
TITLE_Y = (0.02, -0.15)
# 때려박는 위아래 제목(title_mode "bang2")의 글자 크기와 위치(캡컷 y, 위가 +)
BANG2_SIZE, BANG2_Y = 34, (0.66, -0.53)  # 2026-11-20: 대표 1114·1116·1117 세 편 모두 윗줄 0.66·아랫줄 -0.53(예전 0.78/-0.30)
# EDL STYLE["bang2"]로 작업마다 바꾼다: {"color", "stroke", "y": (위, 아래)}. 2026-11-03 참고 릴스 DfOoq3XJ4nJ식
# 진한 빨강(#B3181B 실측)·외곽선 없음·아랫줄 가슴께
BANG2_DEFAULT = {"color": "#FFFFFF", "stroke": 3, "y": BANG2_Y}
BOOKK_MYUNGJO_LIGHT = K.FONT_DIR + "BookkMyungjo_Light.ttf"
BANG_TEXTS = {"콧볼 작아보임 ㅇㅇ"}
TITLE_SUB = "콧볼 축소 꿀팁"  # 훅 제목 아랫줄. 편집마다 기획안을 보고 쓴다(인자로 받음)


def prop_color(src, shots):
    """제품·도구 프레임에서 점 색을 뽑는다. 채도 기준을 0.65→0.4→0.25로 낮춰 가며 찾고, 피부색(색상 5~45°, 채도 0.6 미만)은 뺀다.
    파스텔 제품(메디큐브 분홍 튜브)은 0.65를 넘는 픽셀이 없었다(2026-10-09)."""
    import collections, colorsys, subprocess
    import numpy as np
    px_all = []
    for f, t in shots:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", os.path.join(src, f), "-frames:v", "1",
                              "-vf", "scale=180:320", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True, stdin=subprocess.DEVNULL).stdout
        px_all.append(np.frombuffer(raw, np.uint8).reshape(-1, 3) / 255)
    px_all = np.concatenate(px_all)
    for smin in (0.65, 0.4, 0.25):
        hist, samples = collections.Counter(), collections.defaultdict(list)
        for r, g, b in px_all:
            h, s, v = colorsys.rgb_to_hsv(r, g, b)
            if s > smin and v > 0.6 and not (5 / 360 < h < 45 / 360 and s < 0.6):
                k = int(h * 360) // 15
                hist[k] += 1
                samples[k].append((r, g, b))
        if sum(hist.values()) > 300:
            break
    top = hist.most_common(2)
    px = np.array([c for k, _ in top for c in samples[k]])
    return "#" + "".join(f"{int(x * 255):02X}" for x in np.median(px, axis=0))


def shade(hexc, k=0.75):
    """큰 글씨용: 밝은 점 색은 피부 위에서 안 읽혀서(메디큐브 #BD676E) 명도를 낮춘다."""
    c = K.rgb(hexc)
    lum = 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
    f = k if lum > 0.35 else 1.0
    return "#" + "".join(f"{int(x * f * 255):02X}" for x in c)


def tint(hexc, w=0.75):
    c = K.rgb(hexc)
    return "#" + "".join(f"{int((x * (1 - w) + w) * 255):02X}" for x in c)


def uid():
    return str(uuid.uuid4()).upper()


def label(mat, text, fg, bg, size=15):
    """2단 라벨 한 줄: 조선굴림체, 각진 배경, 배경 너비 36%·높이 0%."""
    return K.style(mat, [(text, fg, K.CHOSUN)], size, shadow=None, bg=bg, spacing_ui=-1, bg_w=0.36, bg_h=0.0)


PAPERLOGY_EB = K.FONT_DIR + "Paperlogy-8ExtraBold.ttf"


HI_COLORS = {"y": "#FFE14D", "r": "#FF5A5A"}  # 핵심 단어 색(2026-11-30 대표 「다 흰색이라 강조가 안 된다」): 노랑 긍정·핵심, 빨강 부정


def colored_runs(text, base_col, font, kws=()):
    """자막 안의 핵심 단어만 색을 바꾼다. kws = [(단어, "y"|"r"|hex)]. 나머지는 base_col."""
    cols = [base_col] * len(text)
    for w, c in kws or ():
        i = text.find(w)
        if i >= 0:
            cols[i:i + len(w)] = [HI_COLORS.get(c, c)] * len(w)
    runs = []
    for ch, c in zip(text, cols):
        if runs and runs[-1][1] == c:
            runs[-1][0] += ch
        else:
            runs.append([ch, c])
    return [(t, c, font) for t, c in runs]


def white_bang(m, text, size, font=None, kws=()):
    """견본 17번(2026-10-11 사용자 선택): 흰 큰 장체 + 검정 외곽선 2 + 그림자. 자간 0(-3은 글자가 붙어 보인다는 피드백)."""
    K.style(m, colored_runs(text, "#FFFFFF", font or PAPERLOGY_EB, kws), size, stroke_ui=2, shadow=(K.CAP_SHADOW, -45.0), spacing_ui=0)  # 큰 강조 글자 자간 0(2026-10-11 사용자)
    m["background_style"], m["background_color"] = 0, ""


def main(src, out, color=None, title_sub=None, title_mode="label2", bang_texts=None, small_texts=(),
         base_font=None, base_size=None, bang_style="point", emph_texts=(), emph_font=None, ink=None, pain_texts=(), bang2=None, hi=None, box_texts=()):
    """title_mode: "label2"(2단 라벨) 또는 "bang"(때려박는 큰 자막). bang_texts·small_texts·emph_texts: 자막 문구 정확히 일치.
    base_font: 기본 자막 글꼴 경로(없으면 조선굴림체). bang_style: "point"(점색 장체) 또는 "white"(견본 17번).
    emph_texts: 강조 자막을 견본 17번으로 조금 작게.
    hi: {자막 문구: [(단어, "y"|"r")]} 핵심 단어만 노랑·빨강(2026-11-30). box_texts: 크림색 상자 자막(제품명 박스와 같은 웜톤)."""
    hi = hi or {}
    global PINK, LIGHT_PINK, TITLE_SUB, BANG_TEXTS, INK
    if ink:
        INK = ink
    if bang_texts is not None:
        BANG_TEXTS = set(bang_texts)
    if color:
        PINK, LIGHT_PINK = color, tint(color)
    if title_sub:
        TITLE_SUB = title_sub
    j = json.load(open(src))
    M = j["materials"]
    byid = {x["id"]: (k, x) for k, v in M.items() if isinstance(v, list) for x in v if isinstance(x, dict) and "id" in x}
    text_tracks = [t for t in j["tracks"] if t["type"] == "text"]

    def clone_seg(seg):
        """세그먼트와 그 재료(텍스트·애니메이션 등)를 새 ID로 복제한다."""
        s = copy.deepcopy(seg)
        s["id"] = uid()
        kind, m = byid[seg["material_id"]]
        m = copy.deepcopy(m)
        m["id"] = uid()
        M[kind].append(m)
        s["material_id"] = m["id"]
        refs = []
        for r in seg.get("extra_material_refs", []):
            k2, m2 = byid[r]
            m2 = copy.deepcopy(m2)
            m2["id"] = uid()
            M[k2].append(m2)
            refs.append(m2["id"])
        s["extra_material_refs"] = refs
        return s, m

    def place(seg, y, sx=1.0, sy=1.0, x=0.0):
        seg["clip"]["scale"], seg["clip"]["transform"] = {"x": sx, "y": sy}, {"x": x, "y": y}

    new_track_segs, log = [], []
    for tr in text_tracks:
        for seg in tr["segments"]:
            kind, m = byid[seg["material_id"]]
            text = json.loads(m["content"])["text"]
            if m.get("background_color", "").lower() == "#ff0000" and title_mode == "bang":  # 훅 제목을 큰 자막으로
                K.style(m, [(text, shade(PINK), K.BOOKK_GOTHIC)], 22, shadow=None, spacing_ui=-3)
                m["background_style"], m["background_color"] = 0, ""
                place(seg, 0.45, 0.68, 1.82)
                log.append(("훅 제목 때려박기", text))
            elif m.get("background_color", "").lower() == "#ff0000" and title_mode == "bang2":
                # 때려박는 자막 위아래 두 줄(노크 캡컷 강의안 54쪽 「노크는 / 뭘 샀을까..」: 너비 68%·높이 182% 장체).
                # 강의안의 빨간 글자를 흰색 + 검정 외곽선 3으로(2026-10-23 사용자). 윗줄은 머리 위, 아랫줄은 턱 아래 가슴께
                b2 = {**BANG2_DEFAULT, **(bang2 or {})}
                K.style(m, [(text, b2["color"], K.BOOKK_GOTHIC)], BANG2_SIZE, stroke_ui=b2["stroke"], shadow=None, spacing_ui=-3)
                m["background_style"], m["background_color"] = 0, ""
                place(seg, b2["y"][0], 0.68, 1.82)
                s2, m2 = clone_seg(seg)
                K.style(m2, [(TITLE_SUB, b2["color"], K.BOOKK_GOTHIC)], BANG2_SIZE, stroke_ui=b2["stroke"], shadow=None, spacing_ui=-3)
                m2["background_style"], m2["background_color"] = 0, ""
                place(s2, b2["y"][1], 0.68, 1.82)
                new_track_segs.append(s2)
                log.append(("훅 제목 때려박기 위아래", text, TITLE_SUB))
            elif m.get("background_color", "").lower() == "#ff0000":  # 훅 제목
                label(m, text, INK, PINK)
                place(seg, TITLE_Y[0], 0.77, 1.35, -0.08)
                s2, m2 = clone_seg(seg)
                label(m2, TITLE_SUB, PINK, INK)
                place(s2, TITLE_Y[1], 0.77, 1.35, 0.08)
                new_track_segs.append(s2)
                log.append(("훅 제목 2단 라벨", text, TITLE_SUB))
            elif m.get("background_color", "").lower() == "#ff6ebd" and not text.startswith("("):
                m["background_color"] = PINK  # 제품명 박스도 점 색(스타일·타자기는 그대로)
                c = json.loads(m["content"])  # 글자는 라벨 글자색(밝은 점 색 위 흰 글자는 안 읽힌다)
                for st in c["styles"]:
                    st["fill"] = {"content": {"solid": {"color": K.rgb(INK)}, "render_type": "solid"}}
                    st.pop("shadows", None)  # 제품명 박스 뒤 그림자 없앰(다른 라벨에는 없다, 2026-10-23 사용자)
                    st.pop("strokes", None)  # 제품명 박스 글자 외곽선도 없앰(2026-11-03 사용자 "항상 이 형식의 자막은 외곽선 없애")
                m["content"] = json.dumps(c, ensure_ascii=False)
                if "base_content" in m:
                    m["base_content"] = m["content"]
                m["text_color"] = INK
                m["has_shadow"] = False
                m["border_width"] = 0.0
                m["check_flag"] = m.get("check_flag", 15) & ~32
                log.append(("제품명 박스 점 색", text, PINK))
            elif text in pain_texts:  # 페인 포인트 키워드: 대표 편집본(0927) 빨간 자막을 그대로 복제, 인트로 1번(2026-10-23 사용자)
                tp = paths.load_json(os.path.join(os.path.dirname(os.path.abspath(__file__)), "styles", "pain_text.json"))
                c = json.loads(tp["material"]["content"])
                for st in c["styles"]:
                    st["range"] = [0, len(text)]
                c["text"] = text
                keep = {k: m[k] for k in ("id",)}
                m.clear()
                m.update(copy.deepcopy(tp["material"]), **keep)
                m["content"] = json.dumps(c, ensure_ascii=False)
                seg["clip"] = copy.deepcopy(tp["clip"])
                log.append(("페인 포인트 빨간 자막(0927 템플릿)", text))
            elif text in small_texts:
                K.style(m, [(text, "#000000", BOOKK_MYUNGJO_LIGHT)], 11, shadow=None, bg=LIGHT_PINK, spacing_ui=-3,
                        bg_round=1.0, bg_w=0.23, bg_h=0.28)
                log.append(("둥근 라벨(작은 정보)", text))
            elif text.startswith("("):
                K.style(m, [(text, "#000000", BOOKK_MYUNGJO_LIGHT)], 9, shadow=None, bg=LIGHT_PINK, spacing_ui=-3,
                        bg_round=1.0, bg_w=0.23, bg_h=0.28)
                log.append(("둥근 라벨", text))
            elif "저장하고" in text:
                top, bottom = text.split("\n", 1) if "\n" in text else (text, "")
                label(m, top, INK, PINK, 13)
                place(seg, -0.26, 0.85, 1.25)
                if bottom:
                    s2, m2 = clone_seg(seg)
                    label(m2, bottom, PINK, INK, 13)
                    place(s2, -0.42, 0.85, 1.25)
                    new_track_segs.append(s2)
                log.append(("CTA 2단 라벨", top, bottom))
            elif re.match(r"^\d+\)", text):
                label(m, text, INK, PINK, 12)
                place(seg, -0.33, 0.85, 1.2)
                log.append(("단계 라벨", text))
            elif text in BANG_TEXTS:
                if bang_style == "white":
                    white_bang(m, text, 24, emph_font, hi.get(text))
                else:
                    K.style(m, [(text, shade(PINK), K.BOOKK_GOTHIC)], 26, shadow=None, spacing_ui=-3)
                place(seg, -0.18, 0.68, 1.82)
                log.append(("때려박는 자막", text))
            elif text in emph_texts:
                white_bang(m, text, 18, emph_font, hi.get(text))
                place(seg, -0.26, 0.75, 1.5)
                log.append(("강조 자막", text))
            elif text in box_texts:  # 크림색 상자(2026-11-30): 흰 자막 사이에 모양을 바꿔 주는 정보 한 줄
                size = base_size or json.loads(m["content"])["styles"][0]["size"]
                K.style(m, colored_runs(text, INK, base_font or PAPERLOGY_EB, hi.get(text)), size, shadow=None, bg=PINK,
                        spacing_ui=-2, bg_round=0.35, bg_w=0.16, bg_h=0.16)
                log.append(("크림색 상자 자막", text))
            elif base_font:
                size = base_size or json.loads(m["content"])["styles"][0]["size"]
                K.style(m, colored_runs(text, "#FFFFFF", base_font, hi.get(text)), size, stroke_ui=K.CAP_STROKE, shadow=(K.CAP_SHADOW, -45.0), spacing_ui=-2)  # 기본 자막 자간 -2는 사용자 확정 규칙(2026-10-11)
                if hi.get(text):
                    log.append(("핵심 단어 색", text, hi[text]))
            else:
                K.caption(m, text)
    if new_track_segs:  # 같은 시간에 겹치므로 새 텍스트 트랙에 넣는다
        tr = copy.deepcopy({k: v for k, v in text_tracks[0].items() if k != "segments"})
        tr["id"], tr["segments"] = uid(), sorted(new_track_segs, key=lambda s: s["target_timerange"]["start"])
        j["tracks"].append(tr)
    open(out, "w").write(json.dumps(j, ensure_ascii=False, separators=(",", ":")))
    for row in log:
        print(*row)


if __name__ == "__main__":
    main(*sys.argv[1:5])
