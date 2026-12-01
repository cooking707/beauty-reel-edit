"""다듬은 EDL로 캡컷 편집 데이터(draft_info.json)를 만들어 <작업 폴더>/draft/ 아래에만 쓴다.

scripts/build_draft.py와 같은 방식이지만 네 가지가 다르다.
1. 캡컷 프로젝트 목록(root_meta_info.json)에 등록하지 않는다. 미리보기 렌더링·검수용이다(등록은 해야할일 목록).
2. 영상 재료는 템플릿 재료에 경로·길이·크기만 바꿔 만든다.
   자막·효과음·전환 틀은 완성본(0927)에서 가져온다.
3. 훅 제목을 EDL에서 받는다.
4. 효과음은 사용자가 직접 편집한 프로젝트 12편에서 자주 쓴 파일(SFX_FAVS)을 성격 키별로 돌려 쓰고, 볼륨도 그때 값을 쓴다.
   같은 파일을 연달아 쓰지 않고, 앞 효과음과 SFX_MIN_GAP초 안이면 건너뛴다(2026-10-05 "효과음 줄여줘").
5. EDL의 PRODUCT [(컷 번호, 제품명)]은 그 컷의 자막 대신 분홍 배경 제품명 텍스트(styles/product_text.json, 타자기)와
   타자 효과음으로 띄운다.
6. 자막이 3단어를 넘으면 경고한다(켈시 기준 2~3단어). 기계적으로 나누면 "얇게 여러 / 번 레이어링"처럼 어색하게 끊겨서
   EDL을 쓸 때 줄이거나 CAPTION_SPLIT으로 나눈다.
8. 텍스트 스타일은 knock_styles.py(노크 강의안·템플릿, 2026-10-06). 기본 자막 얇은 테두리+그림자, "N) …" 자막은
   템플릿 2번 step 표기, CTA는 50번, TITLE이 "질문/답"이면 12번(흰 질문 + 핑크 박스 답), LABELS [(컷, "Before")]는
   사용자 0912 (1) 라벨. KNOCK=0이면 예전 스타일.
7. 템플릿에 딸려 오는 음성 보정(vocal_beautifys)은 0927 영상용 파일을 가리켜서 뺀다.
9. (대표님 Mac 전용) KNOCK_OVERLAYS·PNG_OVERLAYS(프리미어로 뽑은 노크 자막 덮기)는 이 키트에서 건너뛴다.
사용: python build.py <작업 폴더>   (edl.py, trimmed.json, zoom.json을 읽는다)
"""
import copy, importlib.util, json, math, os, re, subprocess, sys, uuid
import paths  # noqa: E402,F401  (설정·UTF-8)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import knock_styles as K  # noqa: E402
from build_draft import (VOICE_VOL, Draft, check_overlaps, probe_dur, set_text, uid, us,  # noqa: E402
                         zoom_clip)

STYLE_TPL = "0927"
# 틀(템플릿)은 키트의 템플릿/draft_template.json(대표님 0927 완성본에서 개인 경로를 지운 정리본)
TPL_DIR = str(paths.TEMPLATE_JSON.parent)
# 효과음 성격 키 → [(효과음_상황별 폴더 안 상대 경로, 볼륨, 최대 길이초)]. styles/sfx_map.json에 있다.
# 볼륨은 대표님 편집본에서 쓴 값의 중앙값. 키 뜻: CLAUDE.md 「효과음 키」 표.
# 순서가 곧 우선순위다(앞 파일을 먼저 쓰고 돌려 쓴다). 캡컷 내장 효과음도 모두 [캡컷] 파일로 바꿔 넣었다.
SFX_FAVS = {k: [tuple(x) for x in v] for k, v in json.load(open(paths.SFX_MAP)).items()}
# 효과음 밀도(2026-10-11 사용자): 전체 약 3초에 1개, 부정·긍정은 각각 5초 안에 1번(연속 부정 문구에도 반복 금지),
# 인트로에 몰아 넣지 않는다. 제품명·CTA·인트로 첫 소리는 예외.
SFX_MIN_GAP = 3.0
SFX_CAT_GAP = {"negative": 5.0, "positive": 5.0, "result": 5.0}
SFX_MIN_GAP = 1.5           # 인트로 뒤 일반 간격(평균 약 2초에 1개, 2026-10-11 사용자 최종본 기준)
INTRO_SEC, INTRO_GAP = 5.0, 1.0  # 인트로는 필요한 만큼(2026-10-11 사용자 "인트로에는 필요하면 넣어도 된다")
# 2026-10-11 사용자: "효과음이 목소리보다 많이 크다, 목소리를 키우고 효과음을 낮춰라".
VOICE_GAIN = 3.2   # 원본 음성 배율(이전 2.30 = +7.2dB → 3.2 = +10.1dB)
SFX_GAIN = 0.6     # 효과음 볼륨 일괄 배율(-4.4dB)
SFX_MIN_DUR = 0.15
SHORT_FULL = 1.5   # 이 길이 이하 효과음은 자르지 않고 끝까지 재생
CUT_AT_CLIP = {"product", "cta", "typing", "asmr"}  # 컷 끝에서 끊는 이어지는 소리(타자기·보글보글)  # 앞 효과음 시작과 이 초 안이면 건너뛴다. step·product·cta는 예외
SFX_KEEP = {"product", "cta", "opening", "shock", "pain", "boom", "step"}  # boom: 새 항목 「둥」은 간격 규칙 예외(2026-11-03)
TYPING_IN = 500000  # 타자기 등장 효과 길이(us)
MAX_WORDS = 3
SPEED = 1.0
SPEED_HINT = 1.0
SPEED_CLIP = {}  # 컷별 배속(2026-10-25 사용자 "인트로가 너무 속도감 있다, 페인포인트 인지할 시간"). 없으면 SPEED


def spd(ci):
    return float(SPEED_CLIP.get(ci, SPEED))
# 자막 외곽선·그림자(2026-10-09 사용자 "그림자는 아주 작게 3, 외곽선도 4 정도"). 캡컷 화면 값이다.
# [추정] 외곽선 화면 1 = border_width 0.002(knock_styles.STROKE_PER_UI), 그림자 화면 값 = shadow_distance.
CAP_STROKE_UI, CAP_SHADOW = 2, 1.5  # 2026-10-11 사용자: 외곽선 2, 그림자 거리 1~2


def finish_caption(mat):
    """배경 없는 자막의 외곽선·그림자를 CAP_STROKE_UI·CAP_SHADOW로 맞춘다."""
    c = json.loads(mat["content"])
    w = CAP_STROKE_UI * K.STROKE_PER_UI
    for st in c.get("styles", []):
        for sk in st.get("strokes", []):
            sk["width"] = w
        for sh in st.get("shadows", []):
            sh["distance"] = CAP_SHADOW
    mat["content"] = json.dumps(c, ensure_ascii=False)
    if "base_content" in mat:
        mat["base_content"] = mat["content"]
    mat["border_width"] = w
    if mat.get("has_shadow"):
        a = math.radians(mat.get("shadow_angle", -45.0))
        r = CAP_SHADOW * K.SHADOW_POINT_PER_DIST
        mat.update(shadow_distance=CAP_SHADOW, shadow_point={"x": r * math.cos(a), "y": r * math.sin(a)})
KNOCK = os.environ.get("KNOCK", "0") == "1"  # 2026-10-07 사용자: 노크 스타일은 기본값으로 쓰지 않는다
STYLES = os.path.join(HERE, "styles")


ZOOM_GAP = 5.0  # 확대가 새로 시작되는 시점끼리 최소 간격(초, 타임라인). 2026-10-11 사용자 "확대가 너무 많아 정신없다, 5초에 한 번"
MOOD_ZOOM = [180, 320, 1.1]
ZOOM_FORCE = set()


def limit_zooms(zooms, d):
    """확대를 5초에 한 번으로 줄인다. 같은 값이 바로 이어지는 컷은 한 번의 확대로 친다.
    제품·얼굴 부위 확대를 먼저 살리고, 감정 확대(가운데 110%)는 남는 자리에만."""
    starts, t = [], 0.0
    for ci, c in enumerate(d["clips"]):
        starts.append(t)
        t += sum(b - a for a, b in c["parts"]) / spd(ci)
    events, prev = [], None  # (시작 컷, 값)
    for ci in sorted(zooms):
        if prev is not None and prev[1] == zooms[ci] and prev[2] == ci - 1:
            prev = (prev[0], zooms[ci], ci)
            events[-1][2].append(ci)
            continue
        events.append([ci, zooms[ci], [ci]])
        prev = (ci, zooms[ci], ci)
    keep = []
    for ev in sorted(events, key=lambda e: (not set(e[2]) & ZOOM_FORCE, e[1] == MOOD_ZOOM, e[0])):
        if set(ev[2]) & ZOOM_FORCE or all(abs(starts[ev[0]] - starts[k[0]]) >= ZOOM_GAP for k in keep):
            keep.append(ev)
    out = {ci: v for ev in keep for ci in ev[2] for v in [ev[1]]}
    print(f"확대 {len(events)}번 → 5초 간격으로 {len(keep)}번")
    return out


def island_of(islands, f, t):
    for x in islands:
        if x["file"] == f and x["start"] - 0.05 <= t <= x["end"] + 0.05:
            return x["id"]
    return None


SENT_END = re.compile(r"([?.!]|다|요|지|야|죠|네|까|거든|잖아|어|아|게|래|려|해|워|와)[?.!~]*$")


def last_word(islands, f, t):
    """원본 시각 t 직전에 끝난 단어."""
    best = None
    for x in islands:
        if x["file"] != f:
            continue
        for w in x.get("words", []):
            if w[1] < t - 0.02 and (best is None or w[1] > best[1]):
                best = w
    return best[0].strip() if best else None


SYNC_Q, SYNC_TAIL = 18, 0.05
CAP_MIN = 0.8  # 일반 자막 최소 표시 시간(초, 타임라인)
CAP_TAIL = 0.15  # 말 끝(이미 SYNC_TAIL 0.05 포함) 뒤 자막을 더 보여 주는 시간. 합쳐 약 0.2초(2026-11-24)
_DB = {}


def speech_span(path, parts, x, nxt):
    """원본 구간 [x, nxt] 안에서, 남은 조각(parts)에 실제로 들어간 말소리의 첫 시각과 끝 시각(+SYNC_TAIL).
    말소리를 못 찾으면 (x, nxt)."""
    import numpy as np
    import trim
    if path not in _DB:
        db = trim.rms_db(path)
        _DB[path] = (db, np.percentile(db, 95) - SYNC_Q)
    db, thr = _DB[path]
    loud = []
    for a, b in parts:
        lo, hi = max(a, x - 0.03), min(b, nxt)
        if hi <= lo:
            continue
        i0, i1 = int(round(lo * 100)), int(round(hi * 100))
        v = np.where(db[i0:i1] >= thr)[0]
        if len(v):
            loud.append(((i0 + v[0]) / 100, (i0 + v[-1] + 1) / 100, b))
    if not loud:
        return x, nxt
    on = loud[0][0]
    off = min(loud[-1][1] + SYNC_TAIL, loud[-1][2])
    return on, off


def keep_zoom_in_sentence(zooms, d, islands, products=()):
    """한 문장(쉬지 않고 이어 말한 섬) 안에서는 확대가 바뀌지 않게, 앞 컷의 확대 상태를 이어 간다(2026-10-11 사용자
    "대본 하나 칠 때는 화면 확대가 없어야 돼, 다른 대본으로 갔을 때 확대").
    제품명 컷(PRODUCT)의 확대는 문장이 이어져도 다음 컷으로 넘기지 않는다(2026-11-03 사용자 "제품명 얘기할 때만 확대")."""
    out = dict(zooms)
    for ci in range(1, len(d["clips"])):
        if ci - 1 in products or ci in ZOOM_FORCE or ci - 1 in ZOOM_FORCE:
            continue
        p, c = d["clips"][ci - 1], d["clips"][ci]
        if p["file"] != c["file"] or not p["parts"] or not c["parts"]:  # 대표가 페이지에서 뺀 컷(parts 빈 목록, 2026-11-24)
            continue
        pe, cs = max(b for a, b in p["parts"]), min(a for a, b in c["parts"])
        ip, ic = island_of(islands, p["file"], pe), island_of(islands, c["file"], cs)
        last = last_word(islands, p["file"], pe)
        ended = bool(last and SENT_END.search(last))  # 앞 컷이 문장 끝("있다?", "뜨지", "만들어야지")이면 확대를 바꿔도 된다
        if ip is not None and ip == ic and not ended and out.get(ci) != out.get(ci - 1):
            if ci - 1 in out:
                out[ci] = out[ci - 1]
            else:
                out.pop(ci, None)
            print(f"문장 이어짐: 컷 {ci - 1}→{ci} 확대 상태 유지")
    return out


def word_time(islands, f, a, b, anchor):
    """컷 원본 구간 [a, b] 안에서 anchor가 들어간 단어의 시작 시각(원본 초). 없으면 None."""
    for x in islands:
        if x["file"] != f:
            continue
        for w in x.get("words", []):
            if a - 0.05 <= w[1] <= b and anchor in w[0]:
                return w[1]
    return None


def load(path):
    spec = importlib.util.spec_from_file_location("edl", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def video_mat(path, media, tpl_mat):
    """원본 영상 재료. 원본을 넣어 둔 캡컷 프로젝트에 있으면 그 재료를, 없으면 템플릿 재료에 경로·길이·크기만 바꿔 쓴다."""
    for m in media:
        if m["path"] == path:
            return m
    m = copy.deepcopy(tpl_mat)
    w, h = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height",
                           "-of", "csv=p=0", path], capture_output=True, text=True).stdout.split()[0].split(",")[:2]  # 부가 정보가 붙으면 「1090,1604,」처럼 끝에 쉼표가 온다(2026-11-14)
    m.update(path=path, material_name=os.path.basename(path), duration=us(probe_dur(path)), width=int(w), height=int(h),
             local_material_id=str(uuid.uuid4()))
    return m


def main(work):
    work = os.path.abspath(work)
    d = json.load(open(os.path.join(work, "trimmed.json")))
    edl = load(os.path.join(work, "edl.py"))
    zooms = {int(k): v for k, v in json.load(open(os.path.join(work, "zoom.json"))).items() if not k.startswith("_")}
    tpl = paths.load_json(paths.TEMPLATE_JSON)
    if getattr(edl, "MEDIA_PROJECT", None):
        print("알림: MEDIA_PROJECT는 이 키트에서 쓰지 않는다(무시)")
    media = []
    products = dict(getattr(edl, "PRODUCT", []))
    global SPEED
    SPEED = float(getattr(edl, "SPEED", 1.0))
    global VOICE_GAIN
    VOICE_GAIN = float(getattr(edl, "VOICE_GAIN", VOICE_GAIN))  # 마이크 음량이 다른 원본(2026-11-01 DJI)
    SFX_FAVS.update({k: list(v) for k, v in getattr(edl, "SFX_FAVS", {}).items()})  # 작업별 효과음 바꾸기(2026-11-02 면접 띠링·삐빅)
    global SPEED_HINT
    SPEED_HINT = SPEED
    global SPEED_CLIP
    SPEED_CLIP = {int(k): v for k, v in getattr(edl, "SPEED_CLIP", {}).items()}
    global ZOOM_FORCE
    ZOOM_FORCE = set(getattr(edl, "ZOOM_FORCE", [])) | {ci for ci, _ in getattr(edl, "PRODUCT", [])}  # 대표가 콕 집은 확대(2026-11-03): 5초 간격·문장 유지 규칙에서 빼고 다음 컷으로 넘기지 않는다
    zooms = limit_zooms(zooms, d)  # 배속을 정한 뒤 타임라인 기준 5초 간격으로
    ip = os.path.join(work, "islands.json")
    islands = json.load(open(ip)) if os.path.exists(ip) else []
    zooms = keep_zoom_in_sentence(zooms, d, islands, products)
    for ci in products:
        d["clips"][ci]["sfx"] = "product"
    D = Draft(tpl)
    T = tpl["tracks"]
    vt = [t for t in T if t["type"] == "video"]
    tt = [t for t in T if t["type"] == "text"]
    at = [t for t in T if t["type"] == "audio"]
    seg_video, seg_sub = vt[0]["segments"][3], tt[0]["segments"][0]
    seg_title, seg_cta = tt[1]["segments"][0], tt[1]["segments"][1]
    seg_sfx = at[0]["segments"][2]
    trans_tpl, fade_tpl = tpl["materials"]["transitions"][0], tpl["materials"]["audio_fades"][0]
    vmat_by_path = {}
    for c in d["clips"]:
        p = d["src"] + c["file"]
        if p not in vmat_by_path:
            vmat_by_path[p] = video_mat(p, media, seg_video and D.M[seg_video["material_id"]][1])
    capcut_audio = {m["name"]: m for m in tpl["materials"]["audios"] if m["type"] in ("music", "sound")}
    pstyle = paths.load_json(os.path.join(STYLES, "product_text.json"))
    for kind, m in pstyle["materials"]:
        D.M[m["id"]] = (kind, m)
    local_audio_tpl = next(m for m in tpl["materials"]["audios"] if m["type"] == "extract_music")

    main_segs, sub_segs, extra_segs, sfx_segs = [], [], [], []
    t, sfx_log, clip_spans, part_map = 0, [], [], []
    src = d["src"]
    for ci, c in enumerate(d["clips"]):
        c_start = t
        part_map.append([])
        for a, b in c["parts"]:
            dt = us((us(b) - us(a)) / 1e6 / spd(ci))  # 타임라인 길이(프레임 경계). 원본 길이 = dt × 배속
            part_map[-1].append((a, b, t, dt))
            s = copy.deepcopy(seg_video)
            s["id"] = uid()
            vm = copy.deepcopy(vmat_by_path[src + c["file"]])
            vm["id"] = uid()
            s["material_id"] = D.add_mat("videos", vm)
            s["extra_material_refs"] = D.clone_refs(seg_video)
            s["source_timerange"] = {"start": us(a), "duration": int(round(dt * spd(ci)))}
            s["target_timerange"] = {"start": t, "duration": dt}
            s["volume"] = s["last_nonzero_volume"] = VOICE_GAIN
            if ci in set(getattr(edl, "MUTE", [])):  # 화면만 쓰고 목소리는 끈다(2026-11-03 「애프터 애프터」 음소거, 효과음만)
                s["volume"] = 0.0
            s["speed"] = spd(ci)
            sm = D.mat_of(s["extra_material_refs"], "speeds")
            if sm is not None:
                sm["speed"] = spd(ci)
            sc, tr = zoom_clip(zooms[ci]) if ci in zooms else ({"x": 1.0, "y": 1.0}, {"x": 0.0, "y": 0.0})
            s["clip"]["scale"], s["clip"]["transform"] = sc, tr
            main_segs.append(s)
            t += dt
        clip_spans.append((c_start, t))
        if ci + 1 < len(d["clips"]) and d["clips"][ci + 1]["transition"]:
            tm = copy.deepcopy(trans_tpl)
            tm["id"] = uid()
            main_segs[-1]["extra_material_refs"].append(D.add_mat("transitions", tm))

    def to_tl(ci, x):
        """원본 시각 → 타임라인 시각(배속 반영)."""
        for a, b, ts, dt in part_map[ci]:
            if x < a:
                return ts
            if x <= b:
                return ts + min(dt, int(round((us(x) - us(a)) / spd(ci))))
        a, b, ts, dt = part_map[ci][-1]
        return ts + dt

    last = len(d["clips"]) - 1
    hold = set(getattr(edl, "HOLD", []))
    events = []
    # 피드백 페이지에서 대표가 뺀 컷(apply_manual.py가 parts를 비운다, 2026-11-24)은 자막·효과음·덮기를 만들지 않는다
    dropped = {ci for ci, c in enumerate(d["clips"]) if not c["parts"]}
    for ci, c in enumerate(d["clips"]):
        if ci in dropped:
            continue
        if ci in products:
            events.append((ci, None, clip_spans[ci][0], None))  # 자막 대신 제품명 텍스트
            continue
        caps = c.get("captions") or [[c["caption"], c["parts"][0][0]]]
        for j, (text, x) in enumerate(caps):
            if not text and ci != last:  # 빈 자막: 자막 없이 앞 자막이 이어진다(말 없는 시연 컷 등)
                continue
            if ci == last:
                events.append((ci, text, clip_spans[ci][0], None))
                continue
            # 자막 싱크(2026-10-23 사용자 "말하자마자 자막이 탁 뜨고, 말이 끝나자마자 없어져야 한다"):
            # 시작은 x 뒤 첫 말소리(높은 문턱), 끝은 다음 자막 전 마지막 말소리 + SYNC_TAIL. 말 없는 시연 컷(HOLD)은 컷 전체
            nxt = caps[j + 1][1] if j + 1 < len(caps) else max(bb for aa, bb in c["parts"])
            if ci in hold:
                events.append((ci, text, to_tl(ci, x), None))
                continue
            on, off = speech_span(src + c["file"], c["parts"], x, nxt)
            events.append((ci, text, to_tl(ci, on), to_tl(ci, off)))
    long_caps = [(ci, text) for ci, text, _, _ in events if text and ci != last and len(re.sub(r"^\d+\)\s*", "", text).split()) > MAX_WORDS]
    prod_segs, sfx_files, last_sfx = [], {}, -10**9
    cap_sfx, cap_sfx_clips, cands = {}, {}, []
    for ci, lst in getattr(edl, "CAPTION_SPLIT", {}).items():
        for it in lst:
            if len(it) > 2 and it[2]:
                cap_sfx[(ci, it[0])] = it[2]
                cap_sfx_clips[ci] = True
    # 자막이 모두 빈 컷(인트로 큰 제목 컷 등)도 컷 효과음은 컷 시작에 후보로 넣는다(2026-10-25, 제목 컷 opening이 빠졌다)
    has_ev = {ci for ci, _, _, _ in events}
    for ci, c in enumerate(d["clips"]):
        if ci not in has_ev and ci not in dropped and c.get("sfx") and "@" not in c["sfx"]:
            cands.append((clip_spans[ci][0], c["sfx"], ci))
    for k, (ci, text, a, a_end) in enumerate(events):
        c = d["clips"][ci]
        if text is None:
            a, b = clip_spans[ci]
            s, (_, mat), tgt = copy.deepcopy(pstyle["segment"]), D.M[pstyle["segment"]["material_id"]], prod_segs
            text = products[ci]
        elif ci == last:
            a, b = clip_spans[ci]
            s, (_, mat), tgt = copy.deepcopy(seg_cta), D.M[seg_cta["material_id"]], extra_segs
        else:
            b = events[k + 1][2] if k + 1 < len(events) else clip_spans[ci][1]
            # 중요한 자막(강조·결과 한마디·단계)은 다음 자막까지 그대로 둔다. 나머지는 말 끝에서 끄되 최소 CAP_MIN초는 보인다
            # (2026-10-23 사용자 "중요한 부분은 자막을 인식할 수 있게 시간을 줘야 한다")
            st_ = getattr(edl, "STYLE", {}) or {}
            important = text in set(st_.get("emph", ())) | set(st_.get("bang", ())) or re.match(r"^\d+\)", text)
            # 2026-11-24 대표 결정 「말이 끝나면 사라지게」: 수정본 6편에서 자막 끝을 23번 줄였다(중앙값 0.37초,
            # 「품절 대란 난리」 3.30→1.57초). 강조·단계 자막도 다음 자막까지 끌지 않고 말 끝 + CAP_TAIL에 끈다(최소 CAP_MIN은 유지)
            if a_end is not None:
                b = min(b, max(a + us(CAP_MIN), a_end + us(CAP_TAIL)))
            if b - a < us(CAP_MIN) and ci != last:
                print(f"경고: 자막 짧음 {(b - a) / 1e6:.2f}초 → 앞뒤 구절과 합친다(CAPTION_SPLIT): {text}")
            s, (_, mat), tgt = copy.deepcopy(seg_sub), D.M[seg_sub["material_id"]], sub_segs
        m = copy.deepcopy(mat)
        m["id"] = uid()
        set_text(m, text.replace("/", "\n"))
        if KNOCK and tgt is sub_segs:
            st = re.match(r"^(\d+)\)\s*(.*)$", text)
            K.step(m, st.group(1), st.group(2)) if st else K.caption(m, text.replace("/", "\n"))
        elif KNOCK and tgt is extra_segs:
            K.cta(m, text.replace("/", "\n"))
        if not KNOCK and tgt in (sub_segs, extra_segs):
            finish_caption(m)
        s["id"], s["material_id"] = uid(), D.add_mat("texts", m)
        s["extra_material_refs"] = D.clone_refs(s)
        s["target_timerange"] = {"start": a, "duration": b - a}
        tgt.append(s)
        # 효과음 키: CAPTION_SPLIT에 세 번째 값으로 적은 자막 단위 키가 우선(부정 단어가 나오는 그 자막에),
        # 없으면 컷의 첫 자막에만 컷 키(2026-10-11 사용자 "부정적인 워딩이 나올 때 효과음을 넣어야 한다")
        key = cap_sfx.get((ci, text)) if text else None
        if key is None:
            first = not (k > 0 and events[k - 1][0] == ci)
            key = c["sfx"] if first and not cap_sfx_clips.get(ci) else None
        if key:
            # "negative@두껍게": 그 단어를 말하는 순간에 효과음(2026-10-11 사용자). 단어를 못 찾으면 자막 시작
            if "@" in key:
                key, anchor = key.split("@", 1)
                lo, hi = min(x for x, y in c["parts"]), max(y for x, y in c["parts"])
                wt = word_time(islands, c["file"], lo, hi, anchor)
                t_word = to_tl(ci, wt) if wt is not None else a
                if wt is None:
                    print(f"경고: 컷 {ci} 효과음 기준 단어 '{anchor}'를 전사에서 못 찾음 → 자막 시작에")
                cands.append((t_word, key, ci))
            else:
                cands.append((a, key, ci))
        if ci != last and getattr(edl, "SFX_FILL", True):  # 깔끔한 판은 SFX_FILL = False(2026-11-02 면접)
            cands.append((a, "fill", ci))  # 빈 곳 채우기용 가벼운 pop(가장 낮은 순위)

    # 효과음 고르기(2026-10-11 사용자): 후보를 다 모은 뒤 중요한 것부터 자리를 정한다.
    # 인트로(INTRO_SEC 안)는 필요한 만큼(간격 INTRO_GAP), 그 뒤는 약 2초에 1개(간격 SFX_MIN_GAP),
    # 부정·긍정·결과는 각각 5초 안에 1번. 인트로 첫 소리(opening)는 짧아서 간격 계산에서 뺀다.
    def prio(key):
        if key in ("opening", "shock", "clock", "product", "cta", "pain"):
            return 0
        if key in SFX_CAT_GAP or key == "boom":  # boom: 새 항목 시작의 「둥」(2026-11-03 크리투스 방식)
            return 1
        if key in ("step", "pong"):
            return 2
        if key == "fill":
            return 4
        return 3
    chosen = []
    until = getattr(edl, "SFX_UNTIL", {})
    keep = SFX_KEEP | set(getattr(edl, "SFX_KEEP_EXTRA", ()))  # 작업별 간격 규칙 예외(2026-11-03 면접 클릭)
    for a, key, ci in sorted(cands, key=lambda x: (prio(x[1]), x[0])):
        # SFX_UNTIL로 깔리는 소리(시계 째깍) 구간에는 다른 효과음을 넣지 않는다(크리투스 인트로는 째깍만)
        if any(k2 in until and b <= a < clip_spans[until[k2]][0] for b, k2, _ in chosen):
            continue
        if key not in keep:
            gap = us(INTRO_GAP if a < us(INTRO_SEC) else SFX_MIN_GAP)
            if any(abs(a - b) < gap for b, k2, _ in chosen if k2 not in ("opening", "shock", "clock")):  # clock은 깔리는 소리
                continue
            if any(abs(a - b) < us(0.6) for b, k2, _ in chosen if k2 in ("opening", "shock")):
                continue
            if key in SFX_CAT_GAP:
                grp = {"negative", "pain"} if key == "negative" else {"positive", "result"}
                if any(abs(a - b) < us(SFX_CAT_GAP[key]) for b, k2, _ in chosen if k2 in grp):
                    continue
        elif any(abs(a - b) < us(0.4) for b, _, _ in chosen):
            continue
        chosen.append((a, key, ci))
    for a, key, ci in sorted(chosen):
        key = "pop" if key == "fill" else key
        favs = SFX_FAVS[key]
        n = sfx_files.get(key, 0)
        name, vol, maxlen = favs[n % len(favs)]
        if sfx_log and len(favs) > 1 and sfx_log[-1][2] == name:  # 같은 파일 연달아 금지
            n += 1
            name, vol, maxlen = favs[n % len(favs)]
        sfx_files[key] = n + 1
        last_sfx = a
        if name.startswith("capcut:"):  # 캡컷 내장 재료
            am = copy.deepcopy(capcut_audio[name[7:]])
        else:
            p = paths.posix(paths.SFX_DIR / name)
            if not os.path.exists(p):
                sys.exit(f"효과음 파일이 없다: {p}\n효과음_상황별 폴더 위치(config.json sfx_dir)를 확인한다.")
            am = copy.deepcopy(local_audio_tpl)
            am.update(path=p, name=os.path.basename(p), duration=us(probe_dur(p)),
                      music_id=str(uuid.uuid4()), local_material_id=str(uuid.uuid4()), unique_id="")
        vol = round(vol * SFX_GAIN, 3)
        sfx_log.append((round(a / 1e6, 2), key, name, vol))
        am["id"] = uid()
        # 컷이 끝나면 효과음도 끝낸다(다음 컷 목소리와 겹치지 않게, 타자 소리 포함). 2026-10-11 사용자
        cut_end = clip_spans[ci][1] if ci < len(clip_spans) else a + us(maxlen)
        full = am["duration"] / 1e6
        if full <= SHORT_FULL:  # pop·띵·띵동 같은 짧은 소리는 끝까지(2026-10-11 사용자 "팝이 잘려서 어색하다")
            dur = full
        elif key in CUT_AT_CLIP:  # 타자기·보글보글처럼 이어지는 소리만 컷 끝에서 끊는다
            dur = max(SFX_MIN_DUR, min(full, maxlen, (cut_end - a) / 1e6))
        else:  # 나머지 긴 소리는 컷과 상관없이 최대 길이까지, 끝은 페이드 아웃
            dur = min(full, max(maxlen, 1.0))
        until = getattr(edl, "SFX_UNTIL", {}).get(key)
        if until is not None:  # 그 컷이 시작할 때 끊는다(2026-11-03 면접: 시계 째깍은 DAY 카드 직전까지, 크리투스 방식)
            dur = min(full, (clip_spans[until][0] - a) / 1e6)
        ss = copy.deepcopy(seg_sfx)
        ss["id"], ss["material_id"] = uid(), D.add_mat("audios", am)
        ss["extra_material_refs"] = D.clone_refs(seg_sfx)
        if key == "result" or dur < full - 0.05:  # 잘라 쓴 소리는 끝을 페이드 아웃
            fm = copy.deepcopy(fade_tpl)
            fm["id"] = uid()
            ss["extra_material_refs"].append(D.add_mat("audio_fades", fm))
        ss["source_timerange"] = {"start": 0, "duration": us(dur)}
        ss["target_timerange"] = {"start": a, "duration": us(dur)}
        ss["volume"] = vol
        sfx_segs.append(ss)

    # 화면만 덮는 영상(소리 0). 예: 비포 소리 위에 다른 파일의 맨 코 화면
    over_segs = []
    seg_pip = vt[1]["segments"][0]
    for ci, f, src_a, z in getattr(edl, "OVERLAYS", []):
        a, b = clip_spans[ci]
        if b <= a:  # 뺀 컷
            continue
        p = d["src"] + f
        vm = copy.deepcopy(video_mat(p, media, D.M[seg_video["material_id"]][1]))
        vm["id"] = uid()
        if isinstance(vm.get("crop"), dict):
            vm["crop"].update(upper_left_x=0.0, upper_left_y=0.0, upper_right_x=1.0, upper_right_y=0.0,
                              lower_left_x=0.0, lower_left_y=1.0, lower_right_x=1.0, lower_right_y=1.0)
        s = copy.deepcopy(seg_pip)
        s["id"], s["material_id"] = uid(), D.add_mat("videos", vm)
        s["extra_material_refs"] = D.clone_refs(seg_pip)
        s["source_timerange"] = {"start": us(src_a), "duration": b - a}
        s["target_timerange"] = {"start": a, "duration": b - a}
        s["volume"] = 0.0
        if isinstance(z, (int, float)):  # 참고 사진: 영상 위에 이 비율 크기로 정중앙(2026-10-09 사용자 "1/3 정도, 정중앙")
            sc, tr = {"x": float(z), "y": float(z)}, {"x": 0.0, "y": 0.0}
        else:
            sc, tr = zoom_clip(z) if z else ({"x": 1.0, "y": 1.0}, {"x": 0.0, "y": 0.0})
        s["clip"]["scale"], s["clip"]["transform"] = sc, tr
        over_segs.append(s)

    # 노크 템플릿 덮기(KNOCK_OVERLAYS)·PNG 덮기(PNG_OVERLAYS)는 대표님 Mac의 프리미어 연동이라 이 키트에는 없다.
    # 필요한 문구는 캡컷에서 직접 텍스트·스티커로 얹는다.
    knock_segs = []
    for name in ("KNOCK_OVERLAYS", "PNG_OVERLAYS"):
        if getattr(edl, name, None):
            print(f"알림: {name}는 이 키트에서 지원하지 않아 건너뛴다(캡컷에서 직접 얹기)")

    def deco(text, ci, fn, y, x=0.0):
        """강조 텍스트 한 개(훅 제목 줄, 라벨). 컷 ci 길이만큼, 화면 위치 (x, y)."""
        a, b = clip_spans[ci]
        s = copy.deepcopy(seg_title)
        m = copy.deepcopy(D.M[seg_title["material_id"]][1])
        m["id"] = uid()
        set_text(m, text)
        if fn:
            fn(m, text)
        s["id"], s["material_id"] = uid(), D.add_mat("texts", m)
        s["extra_material_refs"] = D.clone_refs(seg_title)
        s["target_timerange"] = {"start": a, "duration": b - a}
        if fn:
            s["clip"]["scale"], s["clip"]["transform"] = {"x": 1.0, "y": 1.0}, {"x": x, "y": y}
        return s

    title, hi = getattr(edl, "TITLE", None) or ("", None)  # TITLE = None이면 훅 제목 없음(2026-10-23 사용자)
    deco_segs = []
    if not title:
        pass
    elif KNOCK and "/" in title:  # 템플릿 12번: 흰 질문 + 핑크 박스 답
        q, ans = title.split("/", 1)
        deco_segs += [deco(q, hi, K.hook_question, 0.62), deco(ans, hi, K.hook_answer, 0.50)]  # 얼굴(눈) 위, 릴스 상단 UI 아래
    else:
        extra_segs.insert(0, deco(title, hi, None, 0))
    for ci, text in getattr(edl, "LABELS", []):
        deco_segs.append(deco(text, ci, K.label, 0.55))

    def track(tpl_track, segs):
        segs = [x for x in segs if x and x["target_timerange"]["duration"] > 0]  # 뺀 컷에 걸린 0초 조각은 넣지 않는다
        tr = copy.deepcopy({k: v for k, v in tpl_track.items() if k != "segments"})
        tr["id"], tr["segments"] = uid(), segs
        return tr

    def lanes_of(segs):
        out = []
        for ss in sorted(segs, key=lambda x: x["target_timerange"]["start"]):
            for lane in out:
                e = lane[-1]["target_timerange"]
                if e["start"] + e["duration"] <= ss["target_timerange"]["start"]:
                    lane.append(ss)
                    break
            else:
                out.append([ss])
        return out

    lanes = []
    for ss in sorted(sfx_segs, key=lambda x: x["target_timerange"]["start"]):
        for lane in lanes:
            e = lane[-1]["target_timerange"]
            if e["start"] + e["duration"] <= ss["target_timerange"]["start"]:
                lane.append(ss)
                break
        else:
            lanes.append([ss])
    j = copy.deepcopy(tpl)
    j["tracks"] = [track(vt[0], main_segs)] + ([track(vt[1], over_segs)] if over_segs else []) + \
                  [track(vt[1], lane) for lane in lanes_of(knock_segs)] + \
                  [track(tt[0], sub_segs), track(tt[1], extra_segs)] + \
                  ([track(pstyle["track"], prod_segs)] if prod_segs else []) + \
                  [track(tt[1], lane) for lane in lanes_of(deco_segs)] + \
                  [track(at[0], lane) for lane in lanes]
    check_overlaps(j)
    for k in D.new_mats:
        j["materials"][k] = D.new_mats[k]
    # 음성 보정 재료는 템플릿(0927) 영상용 파일을 가리켜서 뺀다. 캡컷도 열면서 지운다.
    vb = {m["id"] for m in j["materials"].get("vocal_beautifys", [])}
    j["materials"]["vocal_beautifys"] = []
    for tr in j["tracks"]:
        for sg in tr["segments"]:
            sg["extra_material_refs"] = [r for r in sg.get("extra_material_refs", []) if r not in vb]
    # 타자기 등장 효과는 0.5초(스킬 확정 기준). 템플릿 값을 그대로 두면 컷 길이만큼 늘어나 제품명이 컷 끝에야 다 보인다(2026-10-11)
    for am in j["materials"].get("material_animations", []):
        for an in am.get("animations", []):
            if an.get("type") == "in" and an.get("name") == "타자기":
                an["duration"] = min(an["duration"], TYPING_IN)
    j["duration"] = t
    out_dir = os.path.join(work, "draft")
    os.makedirs(out_dir, exist_ok=True)
    open(os.path.join(out_dir, "draft_info.json"), "w").write(json.dumps(j, ensure_ascii=False, separators=(",", ":")))
    print(f"저장: {out_dir}/draft_info.json")
    print(f"길이 {t / 1e6:.2f}s, 영상 {len(main_segs)}조각, 자막 {len(sub_segs)}, 강조텍스트 {len(extra_segs)}, "
          f"제품명 {len(prod_segs)}, 효과음 {len(sfx_segs)}, 확대 컷 {len(zooms)}, 전환 {sum(1 for c in d['clips'] if c['transition'])}")
    json.dump(sfx_log, open(os.path.join(work, "sfx_log.json"), "w"), ensure_ascii=False, indent=1)
    for row in sfx_log:
        print("효과음", *row)
    for ci, text in long_caps:
        print(f"경고: 컷 {ci} 자막 {len(text.split())}단어 → 2~3단어로 줄이거나 CAPTION_SPLIT으로 나눈다: {text}")


if __name__ == "__main__":
    main(sys.argv[1])
