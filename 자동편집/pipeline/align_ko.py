"""한국어 강제 정렬. 받아쓴 글자를 소리에 음절 단위로 맞춰 단어 시작·끝 시각을 다시 잰다.

whisper 단어 시각은 한 음절쯤 앞뒤로 어긋난다(2026-11-03 면접 2일차: 「최근」 0.25초 이르게, 「조립부터」 0.12초 늦게).
wav2vec2 한국어 CTC(kresnik/wav2vec2-large-xlsr-korean)로 글자별 확률을 내고 비터비로 글자 순서를 맞춘다.
사용(모듈): words = align(wav_16k_float32, ["부품회사", "아르바이트에서", ...]) → [(단어, 시작, 끝), ...] (구간 기준 초)
"""
import functools
import paths  # noqa: E402,F401  (설정·UTF-8)
import os
import re
import subprocess

import numpy as np

MODEL = "kresnik/wav2vec2-large-xlsr-korean"
SR = 16000


@functools.lru_cache(1)
def _model():
    import torch
    from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
    proc = Wav2Vec2Processor.from_pretrained(MODEL)
    model = Wav2Vec2ForCTC.from_pretrained(MODEL).eval()
    return torch, proc, model


def load(path, a, b):
    x = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", path,
                        "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], capture_output=True).stdout
    return np.frombuffer(x, np.int16).astype(np.float32) / 32768


def _viterbi(logp, tokens, blank):
    """CTC 강제 정렬. logp: (T, V), tokens: 글자 번호 목록. 각 글자가 처음·마지막으로 나온 프레임을 돌려준다."""
    T, S = logp.shape[0], 2 * len(tokens) + 1
    ext = [blank if i % 2 == 0 else tokens[i // 2] for i in range(S)]
    neg = -1e30
    dp = np.full((T, S), neg)
    bp = np.zeros((T, S), np.int16)
    dp[0, 0] = logp[0, ext[0]]
    if S > 1:
        dp[0, 1] = logp[0, ext[1]]
    for t in range(1, T):
        for s in range(S):
            best, arg = dp[t - 1, s], 0
            if s >= 1 and dp[t - 1, s - 1] > best:
                best, arg = dp[t - 1, s - 1], 1
            if s >= 2 and ext[s] != blank and ext[s] != ext[s - 2] and dp[t - 1, s - 2] > best:
                best, arg = dp[t - 1, s - 2], 2
            dp[t, s] = best + logp[t, ext[s]]
            bp[t, s] = arg
    s = S - 1 if S == 1 or dp[T - 1, S - 1] >= dp[T - 1, S - 2] else S - 2
    path = [0] * T
    for t in range(T - 1, -1, -1):
        path[t] = s
        s -= bp[t, s]
    first, last = {}, {}
    for t, s in enumerate(path):
        if s % 2 == 1:
            k = s // 2
            first.setdefault(k, t)
            last[k] = t
    return first, last


def align(x, words):
    """words(띄어쓰기 단위)를 x(16kHz)에 맞춘다. 모델 사전에 없는 글자(숫자·기호)는 건너뛰고 앞뒤 글자로 채운다."""
    torch, proc, model = _model()
    vocab = proc.tokenizer.get_vocab()
    blank = vocab.get(proc.tokenizer.pad_token, 0)
    with torch.no_grad():
        inp = proc(x, sampling_rate=SR, return_tensors="pt").input_values
        logits = model(inp).logits[0]
    logp = torch.log_softmax(logits, -1).numpy()
    sec = len(x) / SR / logp.shape[0]
    toks, owner = [], []
    for wi, w in enumerate(words):
        for ch in re.sub(r"\s", "", w):
            if ch in vocab:
                toks.append(vocab[ch])
                owner.append(wi)
    if not toks:
        return [(w, None, None) for w in words]
    first, last = _viterbi(logp, toks, blank)
    out = []
    for wi, w in enumerate(words):
        ks = [k for k, o in enumerate(owner) if o == wi and k in first]
        if ks:
            out.append((w, round(first[ks[0]] * sec, 3), round((last[ks[-1]] + 1) * sec, 3)))
        else:
            out.append((w, None, None))
    return out


def batch(req_path, out_path):
    """요청 JSON {"path": 영상, "segs": [{"a", "b", "words"}]} → 결과 JSON [[[단어, 시작, 끝], ...], ...] (영상 기준 초)."""
    import json
    req = json.load(open(req_path, encoding="utf-8"))
    out = []
    for s in req["segs"]:
        r = align(load(req["path"], s["a"], s["b"]), s["words"]) if s["words"] else []
        out.append([[w, None if t0 is None else round(s["a"] + t0, 3), None if t1 is None else round(s["a"] + t1, 3)]
                    for w, t0, t1 in r])
    json.dump(out, open(out_path, "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    import sys
    if sys.argv[1] == "--batch":
        batch(sys.argv[2], sys.argv[3])
        sys.exit()
    path, a, b = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
    for w, s, e in align(load(path, a, b), sys.argv[4].split()):
        print(w, None if s is None else round(a + s, 2), None if e is None else round(a + e, 2))
