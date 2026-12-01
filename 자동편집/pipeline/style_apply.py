"""EDL의 STYLE 설정대로 build.py 결과(draft/draft_info.json)에 자막 스타일을 입힌다. make.sh가 build 뒤에 부른다(2026-10-11 확정).
STYLE = dict(
    base_font="Pretendard-Bold.otf",   # 기본 자막 글꼴(캡컷 글꼴 폴더 파일명). 견본 research/2026-10-11_자막견본 A
    color="warm",                     # 점 색. 기본 "warm"(버터 크림 #F4E6C8 + 갈색 글자, 2026-10-23 고정). "auto"는 소품 색
    pain={"입술 각질"},                 # 페인 포인트 키워드(2단어 이내): 빨간 박스, 인트로 1번
    title_sub="화장 안 뜨게 덮기",       # 훅 2단 라벨 아랫줄(기획안을 보고 쓴다)
    bang={"티 1도 안남"},               # 결과 한마디: 견본 17(흰 큰 장체, 외곽선 2, 자간 0), 영상당 1회
    emph={"여기서 꿀팁"},               # 강조: 견본 17을 조금 작게
    emph_font="SCDream8.otf",         # 강조 글꼴(없으면 페이퍼로지 ExtraBold)
    small={"3분 정도 ㄱㄷ"},            # 작은 정보: 견본 14 둥근 라벨
)
단계("N) …")는 견본 11 라벨 한 줄, 훅·CTA는 견본 12 2단 라벨, 제품명은 점 색 박스로 자동이다.
사용: python style_apply.py <작업 폴더>
"""
import importlib.util, json, os, shutil, sys
import paths  # noqa: E402,F401  (설정·UTF-8)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import knock_restyle as R  # noqa: E402

# 캡컷은 샌드박스라 자기 글꼴 폴더만 읽는다. ~/Library/Fonts를 가리키면 기본 글꼴로 대체되고 띄어쓰기까지 사라진다(2026-10-11)
FONTS = R.K.FONT_DIR
# 웜톤 라벨 색(2026-10-23 사용자 확정, 견본 research/2026-10-23_웜톤라벨 6번). 밝은 바탕이라 글자는 갈색
WARM_BG, WARM_INK = "#F4E6C8", "#5A3E2B"


def main(work):
    spec = importlib.util.spec_from_file_location("edl", os.path.join(work, "edl.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    st = getattr(m, "STYLE", None)
    if not st:
        print("STYLE 없음: 기본 스타일 그대로")
        return
    color = st.get("color", "warm")
    ink = st.get("ink")
    if color == "warm":  # 라벨 바탕색 고정(2026-10-23 사용자: 파란 점 색은 소정님 톤과 안 맞음, 견본 6번 버터 크림)
        color, ink = WARM_BG, ink or WARM_INK
        print("점 색(웜톤 고정):", color, "글자", ink)
    if color == "auto":
        clips = [c for c in m.CLIPS]
        idx = [ci for ci, _ in getattr(m, "PRODUCT", [])] + [ci for ci, c in enumerate(clips) if c[5] == "product"]
        shots = []
        for ci in idx[:6]:
            f, a, b = clips[ci][0], clips[ci][1], clips[ci][2]
            shots += [(f, a + (b - a) * k / 4) for k in (1, 2, 3)]
        color = R.prop_color(os.path.join(work, "src"), shots) if shots else "#FF6EBD"
        print("점 색(소품):", color)
    d = os.path.join(work, "draft")
    cur, base = os.path.join(d, "draft_info.json"), os.path.join(d, "draft_info.base.json")
    # 항상 build 원본에서 입힌다. 입힌 직후 draft_info의 수정 시각을 .styled에 남겨 두고,
    # 지금 draft_info가 그때 그대로면(이미 입힌 상태) base에서 다시 시작한다(두 번 입히기 방지).
    mark = os.path.join(d, ".styled")
    styled = os.path.exists(mark) and os.path.exists(base) and open(mark).read().strip() == str(os.path.getmtime(cur))
    if not styled:
        shutil.copy(cur, base)
    R.main(os.path.join(d, "draft_info.base.json"), os.path.join(d, "draft_info.json"), color, st.get("title_sub"),
           title_mode=st.get("title_mode", "label2"), bang_texts=set(st.get("bang", ())), small_texts=set(st.get("small", ())),
           base_font=FONTS + st["base_font"] if st.get("base_font") else None, base_size=st.get("base_size", 11),
           bang_style="white", emph_texts=set(st.get("emph", ())),
           emph_font=FONTS + st["emph_font"] if st.get("emph_font") else None,
           ink=ink, pain_texts=set(st.get("pain", ())), bang2=st.get("bang2"),
           hi=st.get("hi"), box_texts=set(st.get("box", ())))
    fit_one_line(cur)
    if st.get("caption_y") is not None:  # 자막 높이 옮기기(2026-11-01 공멘토식 가슴 높이). transform y, 위가 +
        j = json.load(open(cur))
        for tr in j["tracks"]:
            if tr["type"] == "text":
                for s in tr["segments"]:  # 기본 자막 높이(-0.332)와의 차이만큼 모두 옮겨 2단 라벨 간격을 지킨다
                    s["clip"]["transform"]["y"] += st["caption_y"] + 0.332
        open(cur, "w").write(json.dumps(j, ensure_ascii=False, separators=(",", ":")))
    open(mark, "w").write(str(os.path.getmtime(cur)))


# 캡컷은 글자 폭이 한 줄 폭을 넘으면 저절로 줄을 바꾼다("일단 평평하게 ㄱ / ㄱ", 2026-10-11).
# 보이는 크기(글자 크기 × 배율)는 그대로 두고 글자 크기를 줄이고 배율을 키워 한 줄에 넣는다.
# 폭 = 글꼴 em 폭 × 글자 크기 × WIDTH_PER_SIZE(캡컷 화면에서 잰 값). 줄바꿈은 0.69에서 안 생기고 0.79에서 생겼다.
WIDTH_PER_SIZE, MAX_LINE = 0.00584, 0.62


def fit_one_line(path):
    from PIL import ImageFont
    j = json.load(open(path))
    segs = {s["material_id"]: s for tr in j["tracks"] if tr["type"] == "text" for s in tr["segments"]}
    fonts, n = {}, 0
    for m in j["materials"]["texts"]:
        c = json.loads(m["content"])
        st = c["styles"]
        size = st[0].get("size", m.get("font_size", 11))
        lines, cur = [], 0.0  # 줄마다 run별 글꼴·크기로 폭을 더한다
        for s in st:
            a, b = s["range"]
            f = s["font"]["path"]
            if f not in fonts:
                fonts[f] = ImageFont.truetype(f, 100)
            parts = c["text"][a:b].split("\n")
            for i, part in enumerate(parts):
                if i:
                    lines.append(cur)
                    cur = 0.0
                cur += fonts[f].getlength(part) / 100 * s.get("size", size)
        lines.append(cur)
        w = max(lines) * WIDTH_PER_SIZE
        if w <= MAX_LINE or m["id"] not in segs:
            continue
        k = MAX_LINE / w
        for s in st:
            s["size"] = round(s.get("size", size) * k, 2)
        m["content"] = json.dumps(c, ensure_ascii=False)
        if "base_content" in m:
            m["base_content"] = m["content"]
        m["font_size"] = st[0]["size"]
        sc = segs[m["id"]]["clip"]["scale"]
        sc["x"], sc["y"] = sc["x"] / k, sc["y"] / k
        n += 1
        print(f"한 줄 맞춤: {c['text']!r} 폭 {w:.2f} → 글자 {size}→{st[0]['size']}, 배율 ×{1/k:.2f}")
    open(path, "w").write(json.dumps(j, ensure_ascii=False, separators=(",", ":")))
    return n


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
