"""캡컷 등록이 안 될 때 쓰는 대체 경로. 편집 데이터를 캡컷에 손으로 불러올 수 있는 세 가지로 내보낸다.

1) 미리보기.mp4   컷·배속·확대·자막·효과음이 다 들어간 완성 영상(make.py가 이미 만든 것). 그대로 올려도 되고,
                  캡컷에 불러와 효과음·자막 애니메이션만 손볼 수 있다.
2) 자막.srt       자막 문구와 시각. 캡컷 「텍스트 → 자막 가져오기(로컬 자막)」로 불러온다(미리보기에서 자막을 빼고 쓸 때).
3) 효과음표.csv    효과음 시각·파일·볼륨. 엑셀로 열어 보며 캡컷에 효과음을 같은 자리에 놓는다.
사용: python pipeline/export_fallback.py <작업 폴더>   → <작업 폴더>/내보내기/
"""
import csv
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths  # noqa: E402


def ts(us):
    ms = int(round(us / 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def main(work):
    work = os.path.abspath(work)
    j = json.load(open(os.path.join(work, "draft", "draft_info.json")))
    mats = {m["id"]: (k, m) for k, v in j["materials"].items() if isinstance(v, list) for m in v
            if isinstance(m, dict) and "id" in m}
    out = os.path.join(work, "내보내기")
    os.makedirs(out, exist_ok=True)
    texts = []
    for tr in j["tracks"]:
        if tr["type"] != "text":
            continue
        for s in tr["segments"]:
            m = mats[s["material_id"]][1]
            text = json.loads(m["content"])["text"]
            a = s["target_timerange"]["start"]
            texts.append((a, a + s["target_timerange"]["duration"], text))
    texts.sort()
    with open(os.path.join(out, "자막.srt"), "w") as f:
        for i, (a, b, t) in enumerate(texts, 1):
            f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n\n")
    rows = []
    for tr in j["tracks"]:
        if tr["type"] != "audio":
            continue
        for s in tr["segments"]:
            m = mats[s["material_id"]][1]
            p = m.get("path", "")
            rel = os.path.relpath(p, paths.SFX_DIR) if p.startswith(paths.posix(paths.SFX_DIR)) else p
            a = s["target_timerange"]["start"]
            rows.append([f"{a / 1e6:.2f}", f"{s['target_timerange']['duration'] / 1e6:.2f}", rel.replace("\\", "/"),
                         s.get("volume", 1.0)])
    rows.sort(key=lambda r: float(r[0]))
    with open(os.path.join(out, "효과음표.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["시작(초)", "길이(초)", "효과음 파일(효과음_상황별 기준)", "볼륨(캡컷 배율)"])
        w.writerows(rows)
    pv = os.path.join(work, "미리보기.mp4")
    if os.path.exists(pv):
        shutil.copy(pv, os.path.join(out, "미리보기.mp4"))
    print(f"자막 {len(texts)}개, 효과음 {len(rows)}개 → {out}")


if __name__ == "__main__":
    main(sys.argv[1])
