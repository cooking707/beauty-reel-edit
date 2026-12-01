"""같은 말을 두 번 이상 한 구간에서 어느 테이크가 대본대로 말했는지 실제 발음으로 가린다(2026-11-04).

강제 정렬(align_ko.align)은 대본 문장을 어느 테이크에든 끼워 맞추기 때문에, 맞게 말한 테이크를 가리지 못한다.
1101 아쿠아퍼 5.mp4에서 첫 테이크(11.67~12.69 「깔끔하게 잘 먹어」)를 실패로, 두 번째(12.79~ 「깔끔하게 잘 못…」)를
정답으로 거꾸로 골랐고, 대표가 캡컷에서 첫 테이크로 되돌렸다. 「나중에 말한 쪽이 고쳐 말한 것」이라는 가정도 쓰지 않는다.
여기서는 같은 모델(kresnik/wav2vec2-large-xlsr-korean)로 대본 없이 받아 적고(greedy), 글자 일치율을 비교한다.
일치율 차이가 0.15 미만이면 판단하지 않고 「대표 확인」으로 표시한다.

사용: python take_check.py <원본 파일> <대본 문장> <시작:끝> [<시작:끝> ...]
예:   python take_check.py src/5.mp4 "깔끔하게 잘 먹어요" 11.6:12.7 12.7:14.1
"""
import difflib, os, sys
import paths  # noqa: E402,F401  (설정·UTF-8)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import align_ko  # noqa: E402

AMBIG = 0.15


def greedy(path, a, b):
    torch, proc, model = align_ko._model()
    inv = {v: k for k, v in proc.tokenizer.get_vocab().items()}
    x = align_ko.load(path, a, b)
    with torch.no_grad():
        lg = model(proc(x, sampling_rate=16000, return_tensors="pt").input_values).logits[0]
    ids = lg.argmax(-1).tolist()
    sec = (b - a) / len(ids)
    out, prev = [], None
    for i, t in enumerate(ids):
        if t != prev and inv[t] not in ("<pad>", "[PAD]"):
            out.append((inv[t], a + i * sec))
        prev = t
    return out


def norm(s):
    return "".join(ch for ch in s if ch.isalnum())


def main(path, target, ranges):
    want = norm(target)
    rows = []
    for r in ranges:
        a, b = map(float, r.split(":"))
        toks = greedy(path, a, b)
        heard = "".join(t for t, _ in toks).replace("|", " ").strip()
        h = norm(heard)
        # 대본 길이만큼 가장 잘 맞는 부분 문자열과 비교한다(테이크 앞뒤에 다른 말이 섞여도 되게)
        best = max((difflib.SequenceMatcher(None, want, h[i:i + len(want) + 2]).ratio()
                    for i in range(max(1, len(h) - len(want) + 1))), default=0.0)
        rows.append((best, r, heard, " ".join(f"{t}{s:.2f}" for t, s in toks if t != "|")))
    for best, r, heard, timed in rows:
        print(f"{r:>12}  일치 {best:.2f}  들린 말: {heard}\n{'':14}{timed}")
    if len(rows) > 1:
        top = sorted(rows, reverse=True)
        if top[0][0] - top[1][0] < AMBIG:
            print(f"판단 보류: 일치율 차이 {top[0][0] - top[1][0]:.2f} < {AMBIG}. 대표 확인")
        else:
            print(f"고를 테이크: {top[0][1]} (일치 {top[0][0]:.2f})")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
