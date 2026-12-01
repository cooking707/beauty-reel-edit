"""설치 마지막 단계: 패키지 확인과 모델 미리 받기(첫 편집 때 기다리지 않게).
사용: <키트 파이썬> setup/prefetch.py
"""
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
AUTO = next(p for p in KIT.iterdir() if (p / "pipeline" / "make.py").exists())
sys.path.insert(0, str(AUTO / "pipeline"))

import paths  # noqa: E402  config.json을 읽는다

print("1) 패키지 확인", flush=True)
import cv2, mediapipe, numpy, PIL, torch, transformers, faster_whisper  # noqa: E401,F401,E402
print("   패키지 정상", flush=True)

for k in ("SFX_DIR", "FONT_DIR", "JOBS_DIR", "CAPCUT_DIR"):
    p = getattr(paths, k)
    print(f"   {k}: {p} {'있음' if Path(p).exists() else '없음'}", flush=True)

print("2) 받아 적기 모델(Whisper) 내려받기 - 몇 GB라 오래 걸릴 수 있다", flush=True)
import asr  # noqa: E402
asr._faster()
print("   Whisper 정상", flush=True)

print("3) 단어 시각 맞추기 모델(wav2vec2) 내려받기", flush=True)
import align_ko  # noqa: E402
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor  # noqa: E402
Wav2Vec2Processor.from_pretrained(align_ko.MODEL)
Wav2Vec2ForCTC.from_pretrained(align_ko.MODEL)
print("   wav2vec2 정상", flush=True)

print("4) 얼굴·손 좌표 모델(MediaPipe) 내려받기", flush=True)
import vision_points  # noqa: E402
vision_points.model("face")
vision_points.model("hand")
print("   MediaPipe 정상", flush=True)
print("PREFETCH_OK", flush=True)
