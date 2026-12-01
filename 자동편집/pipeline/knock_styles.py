"""노크(KNOCK) 강의안·숏폼 템플릿에서 옮긴 캡컷 텍스트 스타일. build.py가 쓴다(2026-10-06).

근거: research/2026-10-05_knock/강의안_추출.md, 템플릿_판단.md
- 기본 자막: 조선굴림체 그대로, 자간 -2(이미 같음). 테두리 얇게(강의안 39·69쪽 "두께 3"),
  그림자 검정 90%·흐림 0·거리 2·각도 -26°(69쪽).
- 단계: 템플릿 2번. "step N" 노랑(#F0E19D) + 흰 설명, Pretendard Bold, 그림자.
- CTA: 템플릿 50번. 흰 Pretendard ExtraBold 두 줄, 그림자.
- 훅 제목: 템플릿 12번. 흰 질문(부크크 고딕 Bold) + 핑크 박스(#FF00A9) 답(부크크 명조 Bold).
- Before/After 라벨: 사용자 0912 (1) 편집본 그대로(강의안 55·59쪽 색 맞바꿈과 같은 방식).
  Before = 흰 배경 + 분홍 글자(#fe79c5), After = 분홍 배경(#ff6ebd) + 흰 글자, 조선굴림체 12.

[추정] 캡컷 화면의 테두리 두께 → border_width 환산: 사용자 프로젝트에 0.08(91회)과 0.0176(114회)이 많다.
캡컷 기본값 40 = 0.08로 보고 1 = 0.002로 계산했다. 화면에서 두께 3이 아니면 STROKE_PER_UI만 고친다.
"""
import json, math, os
import paths  # noqa: E402,F401  (설정·UTF-8)

FONT_DIR = paths.posix(paths.FONT_DIR) + "/"
CHOSUN = FONT_DIR + "ChosunGu.TTF"  # 파일명은 궁서 같지만 실제 글꼴 이름은 조선굴림체
PRE_BOLD = FONT_DIR + "Pretendard-Bold.otf"
PRE_XBOLD = FONT_DIR + "Pretendard-ExtraBold.otf"
BOOKK_GOTHIC = FONT_DIR + "BookkGothic_Bold.ttf"
BOOKK_MYUNGJO = FONT_DIR + "BookkMyungjo_Bold.ttf"

STROKE_PER_UI = 0.002
# 기본 자막 외곽선·그림자(2026-10-11 사용자: "그림자가 굵어 밤티 같다, 그림자 거리 1~2, 외곽선 2")
CAP_STROKE, CAP_SHADOW = 2, 1.5
SHADOW_POINT_PER_DIST = 0.18  # shadow_point 길이 / shadow_distance (사용자 프로젝트 0.736 / 4.09)


def rgb(hexc):
    h = hexc.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def _shadow(dist, angle, alpha=0.9):
    return {"thickness_projection_distance": 0, "diffuse": 0, "angle": angle, "thickness_projection_enable": False,
            "content": {"solid": {"color": [0, 0, 0]}, "render_type": "solid"}, "distance": dist,
            "thickness_projection_angle": angle, "alpha": alpha}


def style(mat, runs, size, stroke_ui=0, shadow=(2.0, -26.0), bg=None, spacing_ui=-2, shadow_color="#000000",
          bg_round=0.0, bg_w=0.14, bg_h=0.14):
    """mat(캡컷 텍스트 재료)를 고친다. runs = [(글자, 색hex, 글꼴경로)], bg = 배경색 또는 None.
    bg_round·bg_w·bg_h는 캡컷 화면의 배경 '둥근 직사각형'·'너비'·'높이' %를 100으로 나눈 값."""
    # 띄어쓰기는 한 칸(2026-10-11 사용자 "띄어쓰기는 1번으로 족하다", 자간 -2와 함께)
    text = "".join(r[0] for r in runs)
    styles, pos = [], 0
    for t, col, font in runs:
        st = {"fill": {"content": {"solid": {"color": rgb(col)}, "render_type": "solid"}},
              "range": [pos, pos + len(t)], "useLetterColor": True, "size": size, "font": {"path": font, "id": ""}}
        if stroke_ui:
            st["strokes"] = [{"width": stroke_ui * STROKE_PER_UI, "mode": 0,
                              "content": {"solid": {"color": [0, 0, 0]}, "render_type": "solid"}}]
        if shadow:
            st["shadows"] = [_shadow(*shadow)]
            st["shadows"][0]["content"]["solid"]["color"] = rgb(shadow_color)
        styles.append(st)
        pos += len(t)
    mat["content"] = json.dumps({"styles": styles, "text": text}, ensure_ascii=False)
    if "base_content" in mat:
        mat["base_content"] = mat["content"]
    mat.update(font_path=runs[0][2], font_size=float(size), text_color=runs[0][1], letter_spacing=spacing_ui * 0.05,
               border_width=stroke_ui * STROKE_PER_UI, border_color="#000000", has_shadow=bool(shadow),
               font_name="", font_id="", font_resource_id="", text_preset_resource_id="", use_effect_default_color=False)
    if shadow:
        d, a = shadow
        r = d * SHADOW_POINT_PER_DIST
        mat.update(shadow_distance=d, shadow_angle=a, shadow_alpha=0.9, shadow_smoothing=0.0, shadow_color=shadow_color,
                   shadow_point={"x": r * math.cos(math.radians(a)), "y": r * math.sin(math.radians(a))})
    if bg:
        mat.update(background_style=1, background_color=bg, background_alpha=1.0, background_round_radius=bg_round,
                   background_height=bg_h, background_width=bg_w)
    else:
        mat.update(background_style=0, background_color="")
    # 캡컷은 check_flag 비트로 켜진 속성만 그린다: 16 배경, 32 그림자(사용자 프로젝트 31·47·63 대조).
    # 템플릿 값 47(배경 꺼짐)을 그대로 두면 라벨 배경이 화면에 안 나온다(2026-10-11 캡컷 화면 확인)
    mat["check_flag"] = 15 | (16 if bg else 0) | (32 if shadow else 0)
    for k in ("recognize_text", "recognize_task_id"):
        if k in mat:
            mat[k] = ""
    return mat


def caption(mat, text):
    """기본 자막: 조선굴림체 흰 글씨, 외곽선 4, 그림자 3(2026-10-09 사용자 지정). 크기는 틀 값 유지."""
    size = json.loads(mat["content"])["styles"][0]["size"]
    return style(mat, [(text, "#FFFFFF", CHOSUN)], size, stroke_ui=CAP_STROKE, shadow=(CAP_SHADOW, -45.0))


def step(mat, n, desc):
    """템플릿 2번: 'step N' 노랑 + 흰 설명."""
    return style(mat, [(f"step {n} ", "#F0E19D", PRE_BOLD), (desc, "#FFFFFF", PRE_BOLD)], 11, shadow=(2.0, -45.0))


def cta(mat, text):
    """템플릿 50번: 흰 ExtraBold 두 줄."""
    return style(mat, [(text, "#FFFFFF", PRE_XBOLD)], 13, shadow=(3.0, -45.0))


def hook_question(mat, text):
    """템플릿 12번 윗줄: 흰 부크크 고딕."""
    return style(mat, [(text, "#FFFFFF", BOOKK_GOTHIC)], 15, shadow=(3.0, -45.0))


def hook_answer(mat, text):
    """템플릿 12번 아랫줄: 핑크 박스 + 흰 부크크 명조."""
    return style(mat, [(text, "#FFFFFF", BOOKK_MYUNGJO)], 13, shadow=None, bg="#FF00A9")


def label(mat, text):
    """Before/After 라벨(사용자 0912 (1) 스타일)."""
    if text.lower().startswith("before"):
        return style(mat, [(text, "#FE79C5", CHOSUN)], 12, shadow=None, bg="#FFFFFF")
    return style(mat, [(text, "#FFFFFF", CHOSUN)], 12, shadow=None, bg="#FF6EBD")
