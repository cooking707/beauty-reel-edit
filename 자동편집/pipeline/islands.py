"""무음으로 나눈 '소리 섬'마다 따로 전사하고, 단어열이 비슷한 섬을 재촬영 테이크로 묶는다.

통째로 전사하면 Whisper가 빠른 반복을 한 구간으로 합치거나 같은 문장을 두 번 찍어 내서, 어느 쪽이 실제 테이크인지
알 수 없다. 섬 단위로 다시 전사하면 섬 하나가 컷 후보 하나가 된다.
사용: python pipeline/islands.py <작업 폴더>/src <작업 폴더> 0.2
원본 폴더의 mp4·mov를 이름순으로 모두 처리한다. 결과: <작업 폴더>/islands.json (scripts/trim.py의 split_voiced를 그대로 쓴다)
"""
import difflib, json, os, subprocess, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
import paths  # noqa: E402,F401
import trim  # noqa: E402
import asr  # noqa: E402

SR = 16000


def glossary():
    """전사 사전(2026-11-12): pipeline/전사사전.txt에 한 줄에 하나씩 적은 고유명사·자주 틀리는 말을 Whisper initial_prompt로 넘긴다.
    파일이 없거나 비어 있으면 넘기지 않는다(이전과 같은 동작). 환경 변수 WHISPER_GLOSSARY로 다른 파일을 지정하거나, 빈 값으로 끌 수 있다.
    사전은 짧게 유지한다: 길면 조용한 섬에서 사전 낱말이 전사에 섞여 나올 수 있다."""
    path = os.environ.get("WHISPER_GLOSSARY", os.path.join(HERE, "전사사전.txt"))
    if not path or not os.path.exists(path):
        return None
    words = [l.strip() for l in open(path, encoding="utf-8") if l.strip() and not l.startswith("#")]
    return ", ".join(words) or None


def audio(path):
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(pcm, np.int16).astype(np.float32) / 32768


def norm(s):
    return "".join(ch for ch in s if ch.isalnum())


def main(src, work, gap=0.2):
    src = paths.src_dir(work) if src in ("", "-") else paths.posix(os.path.expanduser(src)) + "/"
    files = sorted(f for f in os.listdir(src) if f.lower().endswith((".mp4", ".mov")))
    trim.GAP = float(gap)
    t0 = time.time()
    out = []
    gl = glossary()
    print("전사 사전:", gl or "없음")
    for f in files:
        x = audio(src + f)
        db = trim.rms_db(src + f)
        for a, b in trim.split_voiced(db, 0, len(db) / 100):
            seg = x[int(a * SR):int(b * SR)]
            r = asr.transcribe(seg, language="ko", word_timestamps=True,
                                       condition_on_previous_text=False, initial_prompt=gl)
            text = " ".join(s["text"].strip() for s in r["segments"]).strip()
            words = [[w["word"].strip(), round(a + w["start"], 2), round(a + w["end"], 2)]
                     for s in r["segments"] for w in s.get("words", [])]
            out.append(dict(file=f, start=a, end=b, text=text, words=words))
    # 재촬영: 같은 파일 안에서 뒤 6개 섬과 단어열을 견준다. 비슷하면 앞 섬을 버릴 후보로 표시한다.
    for i, x in enumerate(out):
        x["id"] = i
        for y in out[i + 1:i + 7]:
            if y["file"] != x["file"] or len(norm(x["text"])) < 4:
                continue
            ratio = difflib.SequenceMatcher(None, norm(x["text"]), norm(y["text"])).ratio()
            if ratio >= 0.6:
                x.setdefault("retake_of", []).append([out.index(y), round(ratio, 2)])
    json.dump(out, open(os.path.join(work, "islands.json"), "w"), ensure_ascii=False, indent=1)
    for x in out:
        flag = f"  <- 재촬영 후보(뒤 섬 {x['retake_of']})" if x.get("retake_of") else ""
        print(f"{x['id']:3} {x['file']:10} {x['start']:6.2f}-{x['end']:6.2f} {x['end'] - x['start']:5.2f}s  {x['text']}{flag}")
    print(f"섬 {len(out)}개, 말소리 합계 {sum(x['end'] - x['start'] for x in out):.2f}s, 처리 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main(*sys.argv[1:4])
