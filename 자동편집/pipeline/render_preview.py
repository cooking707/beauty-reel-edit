"""캡컷 프로젝트(draft_info.json)를 그대로 읽어 미리보기 mp4를 렌더링한다(검수·공유용).

프로젝트 파일이 원장이므로 캡컷에서 여는 것과 같은 컷·확대·PIP·자막·강조 텍스트·효과음 시각을 쓴다.
빠지는 것: 전환 효과, 텍스트 애니메이션(타자기 등), 음성 보정·노이즈 제거(캡컷 내부 처리).

예전 방식은 조각마다 AAC로 인코딩해 이어 붙여서 조각마다 수십 ms씩 소리가 늘었고(70조각에 0.6초),
뒤로 갈수록 자막이 말보다 먼저 떴다. 지금은 조각을 PCM 소리 + 정확한 프레임 수로 만든 뒤 이어 붙이고,
마지막에 한 번만 AAC로 인코딩한다. 끝에서 영상·소리 길이가 프로젝트 길이와 같은지 검사한다.
사용: python render_preview.py <캡컷 프로젝트명> <출력.mp4>
"""
import atexit, json, os, shutil, subprocess, sys, tempfile
import paths  # noqa: E402,F401  (설정·UTF-8)
sys.path.insert(0, os.path.dirname(__file__))
from build_draft import ROOT, FPS
import caption_png as C

W, H, SR = C.W, C.H, 48000


def sec(us):
    return us / 1e6


def run(cmd):
    subprocess.run(cmd, check=True)


def probe(path, entries):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", entries, "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.split()
    return out


def color01(c):
    return tuple(int(round(v * 255)) for v in c)


def text_png(mat, seg, path):
    c = json.loads(mat["content"])
    st = c["styles"][0]
    color = color01(st.get("fill", {}).get("content", {}).get("solid", {}).get("color", [1, 1, 1]))
    stroke = st["strokes"][0]["width"] if st.get("strokes") else 0
    if st.get("shadows"):
        sh, sa = st["shadows"][0]["distance"], st["shadows"][0].get("alpha", 0.9)
    else:
        sh, sa = (mat.get("shadow_distance", 0) if mat.get("has_shadow") else 0), mat.get("shadow_alpha", 0.9)
    bg = None
    if mat.get("background_style") and mat.get("background_color"):
        h = mat["background_color"].lstrip("#")
        bg = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (int(255 * mat.get("background_alpha", 1)),)
    colors = None
    if len(c["styles"]) > 1:  # 글자 조각마다 색이 다르면(핵심 단어 색) 글자마다 색을 넘긴다
        colors = [color] * len(c["text"])
        for x in c["styles"]:
            a, b = x.get("range", [0, 0])
            col = color01(x.get("fill", {}).get("content", {}).get("solid", {}).get("color", [1, 1, 1]))
            colors[a:b] = [col] * (b - a)
    img = C.render(c["text"], font=st["font"]["path"], size=st["size"], color=color, stroke=stroke, shadow=sh, colors=colors,
                   shadow_alpha=sa, sx=seg["clip"]["scale"]["x"], sy=seg["clip"]["scale"]["y"],
                   track=mat.get("letter_spacing", 0), bg=bg)
    img.save(path)
    return C.place(img, seg["clip"]["transform"]["x"], seg["clip"]["transform"]["y"])


def zoom_vf(clip):
    """캡컷 확대(scale, transform)를 scale+crop으로 옮긴다. transform 1 = 화면 절반만큼 이동."""
    s = clip["scale"]["x"]
    tx, ty = clip["transform"]["x"], clip["transform"]["y"]
    if abs(s - 1) < 1e-6 and not tx and not ty:
        return f"scale={W}:{H}"
    sw, sh = int(round(W * s / 2)) * 2, int(round(H * s / 2)) * 2
    x0 = (sw - W) / 2 - tx * W / 2
    y0 = (sh - H) / 2 + ty * H / 2
    x0, y0 = max(0, min(sw - W, x0)), max(0, min(sh - H, y0))
    return f"scale={sw}:{sh},crop={W}:{H}:{x0:.1f}:{y0:.1f}"


def main(name, out):
    d = json.load(open(os.path.join(ROOT, name, "draft_info.json")))
    mats = {}
    for k, v in d["materials"].items():
        if isinstance(v, list):
            for m in v:
                if isinstance(m, dict) and "id" in m:
                    mats[m["id"]] = (k, m)
    vtracks = [t for t in d["tracks"] if t["type"] == "video"]
    ttracks = [t for t in d["tracks"] if t["type"] == "text"]
    atracks = [t for t in d["tracks"] if t["type"] == "audio"]
    total = d["duration"]
    tmp = tempfile.mkdtemp(prefix="pv_").replace(os.sep, "/")
    # 조각·이어 붙인 파일이 편당 200MB 넘게 남아 디스크를 채웠다(2026-11-11 102개 9.7GB). 끝나면(오류로 끝나도) 지운다.
    # 중간 파일을 봐야 하면 KEEP_TMP=1 로 돌린다.
    if not os.environ.get("KEEP_TMP"):
        atexit.register(shutil.rmtree, tmp, ignore_errors=True)

    # 1) 메인 영상 조각: 정확한 프레임 수 + PCM 소리
    parts = []
    for i, s in enumerate(sorted(vtracks[0]["segments"], key=lambda s: s["target_timerange"]["start"])):
        src = mats[s["material_id"]][1]["path"]
        a = sec(s["source_timerange"]["start"])
        sp = float(s.get("speed", 1.0) or 1.0)  # 배속(2026-10-10 추가): 타임라인 길이 기준으로 자르고 setpts·atempo로 빠르게
        n = int(round(sec(s["target_timerange"]["duration"]) * FPS))
        p = os.path.join(tmp, f"p{i:03d}.mkv")
        vf = (f"setpts=PTS/{sp}," if sp != 1 else "") + f"fps={FPS},{zoom_vf(s['clip'])},setsar=1,tpad=stop_mode=clone:stop=5"
        # -t로 자르면 마지막 프레임이 빠지는 조각이 생긴다. 영상은 -frames:v, 소리는 표본 수로 정확히 자른다
        af = (f"atempo={sp}," if sp != 1 else "") + f"aresample={SR},volume={s.get('volume', 1.0)},apad,atrim=end_sample={n * SR // FPS}"
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{a:.6f}", "-i", src,
             "-vf", vf, "-af", af, "-frames:v", str(n), "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
             "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", "-ac", "2", p])
        parts.append(p)
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{p.replace(os.sep, '/')}'\n" for p in parts))  # Windows 역슬래시는 concat 목록에서 이스케이프로 읽힌다
    cat = os.path.join(tmp, "cat.mkv")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", cat])

    # 2) 겹칠 것: PIP 영상, 텍스트 PNG, 효과음
    inputs, fc, vlabel = [], [], "0:v"

    def add_input(args):
        inputs.extend(args)
        return sum(1 for x in inputs if x == "-i")  # 입력 번호(cat이 0번)

    for t in vtracks[1:]:
        for s in t["segments"]:
            src = mats[s["material_id"]][1]["path"]
            a, dur = sec(s["source_timerange"]["start"]), sec(s["source_timerange"]["duration"])
            st = sec(s["target_timerange"]["start"])
            if mats[s["material_id"]][1].get("type") == "photo":  # 사진(노크 덮기 PNG)은 한 장을 길이만큼 반복
                k = add_input(["-loop", "1", "-t", f"{dur:.6f}", "-i", src])
            else:
                k = add_input(["-ss", f"{a:.6f}", "-t", f"{dur:.6f}", "-i", src])
            # 재료의 자르기(crop, 0~1 비율)를 먼저 적용하고, 잘린 화면을 캔버스에 맞춘 뒤 scale을 곱한다
            cr = mats[s["material_id"]][1].get("crop") or {}
            x0, y0 = cr.get("upper_left_x", 0), cr.get("upper_left_y", 0)
            x1, y1 = cr.get("lower_right_x", 1), cr.get("lower_right_y", 1)
            iw, ih = [int(v) for v in probe(src, "stream=width,height")[0].split(",")[:2]]
            cw_, ch_ = iw * (x1 - x0), ih * (y1 - y0)
            fit = min(W / cw_, H / ch_)
            sc = s["clip"]["scale"]["x"]
            pw, ph = int(cw_ * fit * sc / 2) * 2, int(ch_ * fit * sc / 2) * 2
            x = W / 2 + s["clip"]["transform"]["x"] * W / 2 - pw / 2
            y = H / 2 - s["clip"]["transform"]["y"] * H / 2 - ph / 2
            fc.append(f"[{k}:v]fps={FPS},crop=iw*{x1 - x0:.6f}:ih*{y1 - y0:.6f}:iw*{x0:.6f}:ih*{y0:.6f},"
                      f"scale={pw}:{ph},setpts=PTS-STARTPTS+{st:.6f}/TB[pip{k}]")
            fc.append(f"[{vlabel}][pip{k}]overlay={x:.0f}:{y:.0f}:eof_action=pass:"
                      f"enable='between(t,{st:.6f},{st + dur - 0.001:.6f})'[v{k}]")
            vlabel = f"v{k}"
    for ti, t in enumerate(ttracks):
        for si, s in enumerate(t["segments"]):
            png = os.path.join(tmp, f"t{ti}_{si:03d}.png")
            a = sec(s["target_timerange"]["start"])
            b = a + sec(s["target_timerange"]["duration"])
            kf = {k_["property_type"]: k_["keyframe_list"] for k_ in s.get("common_keyframes") or []}
            if len(kf.get("KFTypeScaleX", [])) >= 2:
                # 배율 키프레임(2026-11-03 「점점 커지는」 때려박는 자막): 마지막 배율로 그린 PNG를 처음 배율부터 선형으로 키운다.
                # 첫·마지막 키프레임만 쓰고 가운데 위치는 고정
                k0, k1 = kf["KFTypeScaleX"][0], kf["KFTypeScaleX"][-1]
                r0 = k0["values"][0] / k1["values"][0]
                t0, t1 = a + sec(k0["time_offset"]), a + sec(k1["time_offset"])
                s2 = json.loads(json.dumps(s))
                s2["clip"]["scale"] = {"x": k1["values"][0], "y": kf.get("KFTypeScaleY", [k1])[-1]["values"][0]}
                x, y = text_png(mats[s["material_id"]][1], s2, png)
                from PIL import Image as _I
                iw, ih = _I.open(png).size
                cx, cy = x + iw / 2, y + ih / 2
                r = f"({r0:.4f}+(1-{r0:.4f})*min(max((t-{t0:.4f})/{max(t1 - t0, 0.01):.4f},0),1))"
                k = add_input(["-loop", "1", "-t", f"{b + 0.1:.3f}", "-i", png])
                fc.append(f"[{k}:v]format=rgba,scale=w='trunc(iw*{r}/2)*2':h='trunc(ih*{r}/2)*2':eval=frame[ts{k}]")
                fc.append(f"[{vlabel}][ts{k}]overlay=x='{cx:.0f}-overlay_w/2':y='{cy:.0f}-overlay_h/2':eof_action=pass:"
                          f"enable='gte(t,{a:.6f})*lt(t,{b:.6f})'[v{k}]")
            else:
                x, y = text_png(mats[s["material_id"]][1], s, png)
                k = add_input(["-i", png])
                fc.append(f"[{vlabel}][{k}:v]overlay={x}:{y}:enable='gte(t,{a:.6f})*lt(t,{b:.6f})'[v{k}]")
            vlabel = f"v{k}"
    amix = ["[0:a]"]
    for t in atracks:
        for s in t["segments"]:
            m = mats[s["material_id"]][1]
            a = sec(s["source_timerange"]["start"])
            dur = sec(s["source_timerange"]["duration"])
            st = int(round(sec(s["target_timerange"]["start"]) * 1000))
            k = add_input(["-i", m["path"]])
            fo = 0
            for r in s.get("extra_material_refs", []):
                kind, fm = mats.get(r, (None, None))
                if kind == "audio_fades":
                    fo = sec(fm.get("fade_out_duration", 0))
            chain = f"[{k}:a]atrim={a:.6f}:{a + dur:.6f},asetpts=PTS-STARTPTS,aresample={SR},volume={s.get('volume', 1.0)}"
            if fo:
                chain += f",afade=t=out:st={max(0, dur - fo):.6f}:d={fo:.6f}"
            fc.append(chain + f",adelay={st}|{st}[s{k}]")
            amix.append(f"[s{k}]")
    fc.append(f"{''.join(amix)}amix=inputs={len(amix)}:normalize=0:duration=first[aout]")
    script = os.path.join(tmp, "graph.txt")
    open(script, "w").write(";\n".join(fc))
    run(["ffmpeg", "-y", "-v", "error", "-i", cat, *inputs, "-/filter_complex", script,
         "-map", f"[{vlabel}]", "-map", "[aout]", "-t", f"{sec(total):.6f}",
         "-c:v", "libx264", "-preset", os.environ.get("PREVIEW_PRESET", "medium"), "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])

    # 3) 검사: 이어 붙인 중간 파일의 영상 프레임 수·소리 길이가 프로젝트 길이와 같아야 한다
    vdur = float(subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v",
                                 "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", cat],
                                capture_output=True, text=True).stdout.strip()) / FPS
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", cat, "-map", "0:a", "-f", "s16le", "-ac", "1", "-"],
                         capture_output=True, check=True).stdout
    adur = len(pcm) / 2 / SR
    print(f"프로젝트 {sec(total):.3f}s / 이어 붙인 영상 {vdur:.3f}s / 소리 {adur:.3f}s")
    print("미리보기:", out)


if __name__ == "__main__":
    main(*sys.argv[1:3])
