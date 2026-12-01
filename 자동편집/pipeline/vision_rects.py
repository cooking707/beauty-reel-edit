"""지정한 시각의 프레임에서 사각형(팔레트·제품 상자·브러쉬 손잡이)을 찾는다(OpenCV, Windows·Mac 공통).

원래 Mac 전용(Apple Vision 사각형 찾기, vision_rects.swift)이던 것을 옮겼다. zoom_auto.py의 사물 확대(product)가
손끝 근처 사각형을 고를 때 쓴다. Vision과 똑같은 결과는 아니다: 윤곽선을 다각형으로 줄여 네 꼭짓점인 것을 고른다.
detect(영상, [시각...]) → [{"t": 시각, "rects": [[x, y, w, h], ...]}]  좌표는 0~1, 원점 왼쪽 위.
"""
import cv2
import paths  # noqa: E402,F401  (설정·UTF-8)
import numpy as np


def _rects(bgr, max_n=12, min_size=0.05):
    h, w = bgr.shape[:2]
    scale = 640 / max(h, w)
    small = cv2.resize(bgr, (int(w * scale), int(h * scale)))
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    edges = cv2.dilate(cv2.Canny(gray, 40, 120), np.ones((3, 3), np.uint8))
    cnts, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    sh, sw = small.shape[:2]
    out = []
    for c in sorted(cnts, key=cv2.contourArea, reverse=True):
        peri = cv2.arcLength(c, True)
        approx = cv2.approxPolyDP(c, 0.03 * peri, True)
        if len(approx) != 4 or not cv2.isContourConvex(approx):
            continue
        x, y, bw, bh = cv2.boundingRect(approx)
        if max(bw / sw, bh / sh) < min_size:
            continue
        if cv2.contourArea(approx) < 0.6 * bw * bh:  # 꼭짓점 넷이라도 많이 기운 것은 뺀다(Vision quadratureTolerance 30°쯤)
            continue
        r = [x / sw, y / sh, bw / sw, bh / sh]
        if any(abs(r[0] - q[0]) < 0.02 and abs(r[1] - q[1]) < 0.02 and abs(r[2] - q[2]) < 0.03 for q in out):
            continue
        out.append(r)
        if len(out) >= max_n:
            break
    return out


def detect(video, times):
    cap = cv2.VideoCapture(str(video))
    res = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, float(t) * 1000)
        ok, bgr = cap.read()
        if not ok:
            continue
        res.append({"t": float(t), "rects": _rects(bgr)})
    cap.release()
    return res


if __name__ == "__main__":
    import json, sys
    print(json.dumps({"frames": detect(sys.argv[1], [float(x) for x in sys.argv[2].split(",")])}))
