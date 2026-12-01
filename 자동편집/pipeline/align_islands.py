"""섬 전사(islands.json)의 단어 시각을 강제 정렬(align_ko, wav2vec2 한국어)로 다시 잰다. 뷰티 작업용(2026-11-14).

면접 gen_v2.align_cuts()와 같은 생각이다: whisper 단어 시각은 한 음절쯤 어긋나 컷 끝이 말끝을 자르고 자막이 먼저 뜬다.
1101 아쿠아퍼에서는 이 작업을 손으로 했다. 여기서는 섬마다 [시작-0.2, 끝+0.3]을 정렬해 단어 시작을 바꾸고,
단어 끝은 다음 단어 시작(같은 섬)까지, 섬의 마지막 단어 끝은 소리로 잰다(p95-30dB 아래가 0.15초 이어지는 첫 지점.
CTC는 마지막 글자를 뒤 무음까지 끌고 간다). 섬의 start·end도 첫 단어 시작·마지막 단어 끝으로 맞춘다.
사용: .venv/bin/python pipeline/align_islands.py <작업 폴더>   (원본은 islands.whisper.json으로 남긴다. 이미 있으면 그 파일에서 다시 만든다)
"""
import json, os, shutil, sys
import paths  # noqa: E402,F401  (설정·UTF-8)
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import align_ko  # noqa: E402


def main(work):
    work = os.path.abspath(work)
    ip, wp = os.path.join(work, "islands.json"), os.path.join(work, "islands.whisper.json")
    if not os.path.exists(wp):
        shutil.copy(ip, wp)
    isl = json.load(open(wp))
    src = os.path.join(work, "src") + "/"
    dbs = {}
    for x in isl:
        ws = [w for w in x.get("words", []) if w[0].strip()]
        if not ws:
            continue
        f = x["file"]
        if f not in dbs:
            pcm = align_ko.load(src + f, 0, 10 ** 4)
            fr = align_ko.SR // 100
            n = len(pcm) // fr
            db = 20 * np.log10(np.sqrt((pcm[:n * fr].reshape(n, fr) ** 2).mean(1)) + 1e-9)
            dbs[f] = (pcm, db, np.percentile(db, 95) - 30)
        pcm, db, thr = dbs[f]
        a0, a1 = max(0.0, x["start"] - 0.2), min(len(pcm) / align_ko.SR, x["end"] + 0.3)
        al = align_ko.align(pcm[int(a0 * align_ko.SR):int(a1 * align_ko.SR)], [w[0].strip() for w in ws])
        if any(s is None for _, s, _ in al):
            print(f"정렬 실패(원래 값 유지): 섬 {x['id']} {x['text']}")
            continue
        starts = [round(a0 + s, 3) for _, s, _ in al]
        # 마지막 단어 끝: 그 단어 시작 0.1초 뒤부터 문턱 아래가 0.15초 이어지는 첫 지점
        i, end = int(round((starts[-1] + 0.1) * 100)), None
        lim = int(round(a1 * 100))
        while i < min(lim, len(db) - 15):
            if (db[i:i + 15] < thr).all():
                end = i / 100
                break
            i += 1
        end = round(end if end is not None else a0 + al[-1][2], 3)
        new = []
        for k, w in enumerate(ws):
            e = starts[k + 1] if k + 1 < len(ws) else end
            new.append([w[0], starts[k], round(min(e, a0 + al[k][2]) if k + 1 < len(ws) else e, 3)])
        print(f"{x['id']:3} {f:10} {x['start']:6.2f}-{x['end']:6.2f} → {new[0][1]:6.2f}-{new[-1][2]:6.2f}  {x['text']}")
        x["words"], x["start"], x["end"] = new, new[0][1], new[-1][2]
    json.dump(isl, open(ip, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
