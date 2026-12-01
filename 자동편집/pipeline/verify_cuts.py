"""컷 때문에 말이 잘렸는지 음성 인식으로 검사한다.

컷마다 (1) 자르지 않은 원본 구간 [span]과 (2) 공백을 잘라 이어 붙인 조각들을 각각 전사해 글자를 비교한다.
(2)에서 사라진 글자가 있으면 말소리를 자른 것이다. 경계 옆 조각은 앞뒤 0.3초 문맥을 붙여 판정하지 않는다.
사용: python verify_cuts.py <trimmed.json> [보고서.json]
"""
import json, subprocess, sys, difflib, re
import numpy as np
import paths  # noqa: F401
import asr

SR = 16000


def load(path):
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(pcm, np.int16).astype(np.float32) / 32768


def stt(x):
    pad = np.zeros(int(0.3 * SR), np.float32)
    r = asr.transcribe(np.concatenate([pad, x, pad]), language="ko",
                               temperature=0.0, condition_on_previous_text=False)
    return r["text"].strip()


def norm(s):
    return re.sub(r"[^가-힣0-9a-zA-Z]", "", s)


def main(trimmed, report=None):
    d = json.load(open(trimmed))
    audio, out, bad = {}, [], 0
    for c in d["clips"]:
        f = c["file"]
        if f not in audio:
            audio[f] = load(d["src"] + f)
        x = audio[f]
        a, b = c.get("span") or [c["parts"][0][0], c["parts"][-1][1]]
        full = stt(x[int(a * SR):int(b * SR)])
        cut = stt(np.concatenate([x[int(s * SR):int(e * SR)] for s, e in c["parts"]]))
        nf, nc = norm(full), norm(cut)
        lost = "".join(nf[i1:i2] for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, nf, nc).get_opcodes()
                       if op in ("delete", "replace"))
        ok = not lost
        bad += not ok
        out.append(dict(caption=c["caption"], full=full, cut=cut, lost=lost))
        print(("OK  " if ok else "차이"), f"{c['caption'][:12]:14} 원본[{full}]  컷[{cut}]" + ("" if ok else f"  사라짐:{lost}"))
    print(f"차이 {bad}/{len(out)}컷")
    if report:
        json.dump(out, open(report, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:3])
