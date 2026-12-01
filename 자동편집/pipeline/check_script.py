"""EDL이 대사를 빠뜨리지 않았는지 검사한다(2026-10-11 사용자 "대본에서 자막으로 반영 안 된 것이 있다").
1. 자막 부족: 컷 안에서 말한 단어 수가 자막 단어 수의 2배 + 1 이상이면 구절이 빠졌을 가능성이 높다.
   (1006 메디큐브에서 "뾰루지 부분을", "화장했을 때", "쿠션 바를 때"가 이렇게 빠졌다)
2. 말 잘림: 컷 끝 바로 뒤(같은 섬, 1.5초 안)에 이어지는 단어가 어느 컷에도 들어가지 않았다.
   ("그 위에 평소대로 / 화장하면 돼"에서 뒷부분이 잘렸다)
사용: python check_script.py <작업 폴더>   make.sh가 컷 다듬기 전에 부른다. 경고만 하고 멈추지 않는다.
"""
import importlib.util, json, os, re, sys
import paths  # noqa: E402,F401  (설정·UTF-8)


FILLER = {"근데", "그냥", "이건", "이거", "이거는", "좀", "자", "이렇게", "그러니까", "그러면", "너무", "꼭", "딱", "그", "이",
          "약간", "일단", "그리고", "사실", "진짜", "막", "얘네", "얘를", "이게", "내가", "나는", "우리", "거", "건", "게"}


SHORT = 0.8  # 자막 하나의 최소 표시 시간(초, 배속 반영)


def norm(w):
    return re.sub(r"[?.!,~\s]", "", w)


def main(work):
    spec = importlib.util.spec_from_file_location("edl", os.path.join(work, "edl.py"))
    e = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(e)
    islands = json.load(open(os.path.join(work, "islands.json")))
    product = {ci for ci, _ in getattr(e, "PRODUCT", []) + getattr(e, "PAIN", [])}  # 페인 포인트 키워드는 대사 요약이라 뺀다
    n = 0
    for ci, c in enumerate(e.CLIPS):
        f, a, b, cap = c[0], c[1], c[2], c[3]
        if ci in product or not cap:
            continue
        spoken = [w for it in islands if it["file"] == f for w in it["words"] if w[1] >= a - 0.05 and w[2] <= b + 0.05]
        caps = [x[0] for x in getattr(e, "CAPTION_SPLIT", {}).get(ci, [[cap]])]
        joined = re.sub(r"\s+", "", " ".join(caps))
        miss = [w[0] for w in spoken if norm(w[0]) not in FILLER and norm(w[0])[:2] not in joined]
        if len(miss) >= 2:
            n += 1
            print(f"자막 부족: 컷 {ci} 자막 '{' | '.join(caps)}'에 없는 말: {' '.join(miss)}  (말 '{' '.join(w[0] for w in spoken)}')")
    for it in islands:
        ws = it["words"]
        for k, w in enumerate(ws):
            inside = any(c[0] == it["file"] and c[1] - 0.05 <= w[1] and w[2] <= c[2] + 0.05 for c in e.CLIPS)
            if inside or k == 0:
                continue
            prev = ws[k - 1]
            prev_in = [c for c in e.CLIPS if c[0] == it["file"] and c[1] - 0.05 <= prev[1] and prev[2] <= c[2] + 0.05]
            retake = any(c[0] == it["file"] and w[1] < c[1] < w[1] + 6 and norm(w[0])[:2] in
                         "".join(x[0] for i2 in islands if i2["file"] == it["file"] for x in i2["words"] if c[1] - 0.05 <= x[1] <= c[1] + 1.5)
                         for c in e.CLIPS)
            if prev_in and w[1] - prev[2] < 1.5 and not retake:
                n += 1
                print(f"말 잘림: {it['file']} {w[1]:.2f}초 '{w[0]}'이(가) 컷 끝({prev_in[0][2]:.2f}) 바로 뒤에서 빠졌다"
                      f" (섬 '{it['text'][:40]}')")
    # 3. 자막 짧음(2026-10-23 사용자 "자막이 바로 또 바뀐다"): 자막 하나가 화면에 머무는 시간이 SHORT초(배속 반영)보다 짧으면
    #    앞뒤 구절과 합친다. 원본 시각 기준 다음 자막 시작(또는 컷 끝)까지를 배속으로 나눈다
    speed = getattr(e, "SPEED", 1.0)
    for ci, c in enumerate(e.CLIPS):
        if ci in product or ci in set(getattr(e, "HOLD", [])):
            continue
        caps = getattr(e, "CAPTION_SPLIT", {}).get(ci)
        if not caps:
            continue
        ts = [c[1] if at is None else (float(at[1:]) if isinstance(at, str) else at) for _, at, *_ in caps] + [c[2]]
        for k, (txt, *_r) in enumerate(caps):
            dur = (ts[k + 1] - ts[k]) / getattr(e, "SPEED_CLIP", {}).get(ci, speed)
            if dur < SHORT:
                n += 1
                print(f"자막 짧음: 컷 {ci} '{txt}' {dur:.2f}초 → 앞뒤 구절과 합친다")
    # 4. 한 줄·3단어(2026-10-23 사용자 "자막은 무조건 한 줄, 한 자막에 단어 세 개까지"). 마지막 CTA 2단 라벨만 예외
    for ci, c in enumerate(e.CLIPS):
        if ci in product or ci == len(e.CLIPS) - 1:
            continue
        for txt in [x[0] for x in getattr(e, "CAPTION_SPLIT", {}).get(ci, [[c[3]]])]:
            if not txt:
                continue
            w = len(re.sub(r"^\d+\)\s*", "", txt).split())
            if "/" in txt or w > 3:
                n += 1
                print(f"자막 한 줄·3단어 위반: 컷 {ci} '{txt}' ({w}단어)")
    print(f"대사 검사: 경고 {n}건")


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
