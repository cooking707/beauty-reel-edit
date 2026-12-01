"""캡컷 텍스트 스타일을 흉내 낸 자막 PNG를 만든다. 미리보기 렌더링 전용.

기본값은 찐자막 사전 설정(~/Movies/CapCut/User Data/Cache/onlineMaterial/*찐자막.textpreset)이다.
조선굴림체(ChosunGu), 흰 글자, 얇은 검은 테두리, 오른쪽 아래 검은 그림자(불투명도 0.9), 가로 0.99·세로 1.29 배율, 자간 -0.1.
픽셀값은 캡컷으로 뽑은 완성본(~/Downloads/옆머리_최종.mov) 1080x1920 화면과 대조해 맞췄다(work/frames/cmp_sub.png).
"""
import os
import paths  # noqa: E402,F401  (설정·UTF-8)
from PIL import Image, ImageDraw, ImageFont

FONT_DIR = paths.posix(paths.FONT_DIR) + "/"
FONT = FONT_DIR + "ChosunGu.TTF"
W, H = 1080, 1920
PX_PER_SIZE = 76 / 12   # 캡컷 글자 크기 12 = 1080 폭에서 76px (완성본 실측)
STROKE_K = 3 / (0.0176 * 76)  # 캡컷 테두리 0.0176 = 76px 글자에서 3px
SHADOW_K = 6 / 4.09     # 캡컷 그림자 거리 4.09 = 6px


def render(text, font=FONT, size=12, color=(255, 255, 255), stroke=0.017619680613279343, shadow=4.090624809265137,
           shadow_alpha=0.9, sx=0.99, sy=1.29, track=-0.1, bg=None, line=1.1, colors=None):
    """colors: 글자마다 색(text와 같은 길이, 2026-11-30 핵심 단어 색). 없으면 color 하나."""
    px = int(round(size * PX_PER_SIZE))
    f = ImageFont.truetype(font, px)
    sw = max(1, int(round(stroke * px * STROKE_K))) if stroke else 0
    sd = int(round(shadow * SHADOW_K)) if shadow else 0
    lines = text.split("\n")
    lh = int(px * line)
    pad = 40
    cw, ch = W * 3, lh * len(lines) + pad * 2
    fill = Image.new("L", (cw, ch), 0)
    edge = Image.new("L", (cw, ch), 0)
    df, de = ImageDraw.Draw(fill), ImageDraw.Draw(edge)
    cols = list(colors) if colors and len(colors) == len(text) else None
    masks, ci = {}, 0
    for li, ln in enumerate(lines):
        widths = [f.getlength(c) for c in ln]
        total = sum(widths) + track * px * (len(ln) - 1)
        x, y = (cw - total) / 2, pad + li * lh
        for c, w in zip(ln, widths):
            df.text((x, y), c, font=f, fill=255)
            if cols:
                k = tuple(cols[ci])
                if k not in masks:
                    masks[k] = Image.new("L", (cw, ch), 0)
                ImageDraw.Draw(masks[k]).text((x, y), c, font=f, fill=255)
                ci += 1
            de.text((x, y), c, font=f, fill=255, stroke_width=sw, stroke_fill=255)
            x += w + track * px
        ci += 1  # 줄바꿈 글자
    out = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    if bg:  # 글자 영역을 감싸는 색 상자(강조 텍스트)
        l, t, r, b = fill.getbbox()
        bx, by = int(px * 0.35), int(px * 0.3)
        ImageDraw.Draw(out).rectangle((l - bx, t - by, r + bx, b + by), fill=bg)
    if sd:
        a = int(255 * shadow_alpha)
        out.paste(Image.new("RGBA", (cw, ch), (0, 0, 0, a)), (sd, sd), edge.point(lambda v: v * a // 255))
    if sw:
        out.paste(Image.new("RGBA", (cw, ch), (0, 0, 0, 255)), (0, 0), edge)
    if masks:
        for k, mk in masks.items():
            out.paste(Image.new("RGBA", (cw, ch), k + (255,)), (0, 0), mk)
    else:
        out.paste(Image.new("RGBA", (cw, ch), tuple(color) + (255,)), (0, 0), fill)
    out = out.crop(out.getbbox())
    return out.resize((max(1, int(out.width * sx)), max(1, int(out.height * sy))), Image.LANCZOS)


def place(img, tx=0.0, ty=-0.331505847953216):
    """캡컷 transform(-1~1, y는 위가 +)을 화면 좌표로 바꿔 왼쪽 위 좌표를 돌려준다."""
    cx, cy = W / 2 + tx * W / 2, H / 2 - ty * H / 2
    return int(cx - img.width / 2), int(cy - img.height / 2)
