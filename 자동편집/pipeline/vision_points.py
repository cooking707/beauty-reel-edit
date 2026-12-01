"""프레임마다 얼굴 부위와 손끝 좌표를 찾아 JSON으로 저장한다(MediaPipe, Windows·Mac 공통).

원래 Mac 전용(Apple Vision, vision_points.swift)이던 것을 같은 출력 형식으로 옮겼다. zoom_auto.py가 읽는다.
사용: python pipeline/vision_points.py <영상> <간격초> <출력 json>
     예) python pipeline/vision_points.py jobs/1201_예시/src/1.mp4 0.25 jobs/1201_예시/points_1.json
좌표는 0~1 비율, 원점은 왼쪽 위(y는 아래로 증가).
face: box [x, y, w, h], leftEye, rightEye, nose, outerLips, leftEyebrow, rightEyebrow (각 [x, y] 중심)
hands: [{chirality, indexTip, thumbTip, middleTip, wrist: [x, y, 신뢰도]}]
모델 파일(얼굴·손)은 처음 한 번 models/ 폴더에 내려받는다.
"""
import json
import sys
import urllib.request

import cv2
import numpy as np

import paths

MODELS = {
    "face": "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
    "hand": "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
}
# 얼굴 메시(478점) 번호. 화면 왼쪽 눈 = 사람의 오른쪽 눈
EYE_A = [33, 133, 159, 145, 160, 144, 158, 153]
EYE_B = [362, 263, 386, 374, 385, 380, 387, 373]
BROW_A = [70, 63, 105, 66, 107]
BROW_B = [336, 296, 334, 293, 300]
NOSE = [1, 2, 4, 5, 98, 327, 94, 19]           # 코끝·콧볼 아래(Vision nose 영역과 비슷한 자리)
LIPS = [61, 291, 0, 17, 37, 267, 84, 314, 40, 270, 91, 321]
OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149,
        150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]


def model(name):
    d = paths.MODELS_DIR / "mediapipe"
    d.mkdir(parents=True, exist_ok=True)
    p = d / (name + ".task")
    if not p.exists():
        print(f"MediaPipe {name} 모델 내려받는 중 → {p}", file=sys.stderr, flush=True)
        urllib.request.urlretrieve(MODELS[name], p)
    return str(p)


def _center(lm, idx):
    return [float(np.mean([lm[i].x for i in idx])), float(np.mean([lm[i].y for i in idx]))]


def detectors():
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    face = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=model("face")), num_faces=1,
        running_mode=vision.RunningMode.IMAGE))
    hand = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=model("hand")), num_hands=2,
        running_mode=vision.RunningMode.IMAGE))
    return mp, face, hand


def analyse(rgb, mp, face, hand):
    img = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
    item = {}
    fr = face.detect(img)
    if fr.face_landmarks:
        lm = fr.face_landmarks[0]
        xs, ys = [lm[i].x for i in OVAL], [lm[i].y for i in OVAL]
        # Vision 얼굴 상자처럼 눈썹 조금 위부터 턱까지로 잡는다(이마 끝까지 넣으면 상자가 위로 커진다)
        brow_y = min(_center(lm, BROW_A)[1], _center(lm, BROW_B)[1])
        x0, x1, y1 = min(xs), max(xs), max(ys)
        y0 = max(min(ys), brow_y - 0.25 * (y1 - brow_y))
        # Vision 얼굴 상자는 화면 픽셀 기준 정사각형이고 한 변이 얼굴 높이쯤이다(1127 7.mp4 대조: Vision 684px, 이 높이 670px).
        # zoom_auto의 배율이 상자 너비로 정해지므로 같은 모양으로 맞춘다.
        H, W = rgb.shape[:2]
        # 가로 중심은 코(Vision 상자 중심이 코 쪽에 있다. 얼굴을 돌리면 윤곽 중심은 귀 쪽으로 밀린다), 크기는 4% 크게(대조값)
        side = 1.04 * max((x1 - x0) * W, (y1 - y0) * H)
        cx, cy = _center(lm, NOSE)[0] * W, (y0 + y1) / 2 * H + 0.02 * side
        bx, by, bw, bh = (cx - side / 2) / W, (cy - side / 2) / H, side / W, side / H
        item["face"] = {
            "box": [bx, by, bw, bh],
            "leftEye": _center(lm, EYE_A), "rightEye": _center(lm, EYE_B),
            "nose": _center(lm, NOSE), "outerLips": _center(lm, LIPS),
            "leftEyebrow": _center(lm, BROW_A), "rightEyebrow": _center(lm, BROW_B),
        }
    hr = hand.detect(img)
    hands = []
    for k, lms in enumerate(hr.hand_landmarks or []):
        score = hr.handedness[k][0].score if hr.handedness and hr.handedness[k] else 0.9
        side = hr.handedness[k][0].category_name.lower() if hr.handedness and hr.handedness[k] else "right"
        d = {"chirality": side}
        for name, i in (("wrist", 0), ("thumbTip", 4), ("indexTip", 8), ("middleTip", 12)):
            d[name] = [float(lms[i].x), float(lms[i].y), float(score)]
        hands.append(d)
    item["hands"] = hands
    return item


def frames(video, step):
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    n = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    duration = n / fps if n else 0
    t = 0.0
    while t < duration:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, bgr = cap.read()
        if ok:
            yield round(t, 2), cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        else:
            yield round(t, 2), None
        t += step
    cap.release()


def duration_of(video):
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    n = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    cap.release()
    return n / fps if n else 0


def main(video, step="0.25", out=None):
    step = float(step)
    mp, face, hand = detectors()
    out_frames = []
    for t, rgb in frames(video, step):
        item = {"t": t}
        if rgb is not None:
            item.update(analyse(rgb, mp, face, hand))
        out_frames.append(item)
    res = {"file": str(video).replace("\\", "/").split("/")[-1], "duration": duration_of(video), "frames": out_frames}
    s = json.dumps(res, ensure_ascii=False, sort_keys=True)
    if out:
        open(out, "w").write(s)
        n_face = sum(1 for f in out_frames if "face" in f)
        print(f"{res['file']}: 프레임 {len(out_frames)}장, 얼굴 {n_face}장 → {out}")
    else:
        print(s)


if __name__ == "__main__":
    main(*sys.argv[1:4])
