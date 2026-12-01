"""음성 인식(받아 적기) 한 곳. Windows는 faster-whisper, Mac은 mlx-whisper가 깔려 있으면 그것을 쓴다.

transcribe(오디오, ...)는 mlx_whisper.transcribe와 같은 모양의 dict를 돌려준다:
{"text": 전체, "segments": [{"start", "end", "text", "words": [{"word", "start", "end"}]}]}
오디오는 16kHz 모노 float32 numpy 배열 또는 파일 경로.
config.json "asr": "auto"(기본) | "faster" | "mlx", 환경 변수 REEL_ASR로 덮어쓸 수 있다.
faster-whisper는 NVIDIA 그래픽카드(CUDA)가 있으면 GPU(float16), 없으면 CPU(int8)로 돈다.
"""
import functools
import sys

import paths


def _backend():
    if paths.ASR in ("faster", "mlx"):
        return paths.ASR
    if sys.platform == "darwin":
        try:
            import mlx_whisper  # noqa: F401
            return "mlx"
        except ImportError:
            pass
    return "faster"


@functools.lru_cache(1)
def _faster():
    from faster_whisper import WhisperModel
    device, compute = "cpu", "int8"
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            device, compute = "cuda", "float16"
    except Exception:
        pass
    root = str(paths.MODELS_DIR / "whisper")
    if device == "cuda":
        try:  # 그래픽카드는 있어도 CUDA 라이브러리(cuBLAS·cuDNN)가 없으면 여기서 실패한다 → CPU로
            m = WhisperModel(paths.WHISPER_MODEL, device=device, compute_type=compute, download_root=root)
            print(f"음성 인식: faster-whisper {paths.WHISPER_MODEL} (GPU)", flush=True)
            return m
        except Exception as e:
            print(f"GPU를 못 써서 CPU로 돈다: {e}", flush=True)
            device, compute = "cpu", "int8"
    print(f"음성 인식: faster-whisper {paths.WHISPER_MODEL} ({device}, {compute})", flush=True)
    return WhisperModel(paths.WHISPER_MODEL, device=device, compute_type=compute, download_root=root)


def transcribe(audio, language="ko", word_timestamps=False, condition_on_previous_text=False,
               initial_prompt=None, temperature=0.0):
    if _backend() == "mlx":
        import mlx_whisper
        return mlx_whisper.transcribe(audio, path_or_hf_repo="mlx-community/whisper-large-v3-mlx", language=language,
                                      word_timestamps=word_timestamps, temperature=temperature,
                                      condition_on_previous_text=condition_on_previous_text,
                                      initial_prompt=initial_prompt, verbose=None)
    m = _faster()
    segs, _ = m.transcribe(audio, language=language, word_timestamps=word_timestamps, beam_size=5,
                           temperature=temperature, condition_on_previous_text=condition_on_previous_text,
                           initial_prompt=initial_prompt, vad_filter=False)
    out = []
    for s in segs:
        out.append(dict(start=s.start, end=s.end, text=s.text,
                        words=[dict(word=w.word, start=w.start, end=w.end) for w in (s.words or [])]))
    return dict(text="".join(s["text"] for s in out), segments=out)
