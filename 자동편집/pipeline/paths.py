"""경로 설정을 한 곳에서 읽는다. 모든 파이프라인 파일이 맨 먼저 import한다.

설정 파일은 키트 폴더(이 파일의 한 단계 위)의 config.json이다. 환경 변수 REEL_CONFIG로 다른 파일을 지정할 수 있다.
config.json 예시는 config.example.json에 있다.

Windows에서 한글 파일(JSON·EDL)을 읽고 쓸 때 기본 인코딩(cp949) 때문에 깨지지 않도록,
텍스트 모드 open()의 기본 인코딩을 UTF-8로 바꾸고 출력도 UTF-8로 맞춘다.
"""
import builtins
import json
import os
import sys
from pathlib import Path

# 1) 텍스트 파일은 항상 UTF-8 ------------------------------------------------------------
_open = builtins.open


def _utf8_open(file, mode="r", buffering=-1, encoding=None, *args, **kwargs):
    if "b" not in mode and encoding is None:
        encoding = "utf-8"
    return _open(file, mode, buffering, encoding, *args, **kwargs)


if getattr(builtins.open, "__name__", "") != "_utf8_open":
    builtins.open = _utf8_open
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# 2) 설정 읽기 ------------------------------------------------------------------------
KIT = Path(__file__).resolve().parent.parent          # 자동편집/ 폴더
PIPE = Path(__file__).resolve().parent                # 자동편집/pipeline/
CONFIG_PATH = Path(os.environ.get("REEL_CONFIG", KIT / "config.json"))
IS_WIN = sys.platform.startswith("win")


def _expand(p):
    # resolve()는 쓰지 않는다: Mac 캡컷 글꼴 폴더는 ~/Library/Fonts로 가는 바로가기라 따라가면 캡컷이 못 읽는 경로가 된다
    return Path(os.path.abspath(os.path.expandvars(os.path.expanduser(str(p)))))


def _load():
    if not CONFIG_PATH.exists():
        sys.exit(f"설정 파일이 없습니다: {CONFIG_PATH}\nconfig.example.json을 복사해 config.json을 만들고 경로를 채워 주세요.")
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


CFG = _load()


def _default_capcut():
    if IS_WIN:
        return Path(os.environ.get("LOCALAPPDATA", "")) / "CapCut/User Data/Projects/com.lveditor.draft"
    return Path.home() / "Movies/CapCut/User Data/Projects/com.lveditor.draft"


SFX_DIR = _expand(CFG["sfx_dir"])                      # 효과음_상황별 폴더(12개 상황 폴더가 들어 있는 곳)
FONT_DIR = _expand(CFG["font_dir"])                    # 글꼴 파일(.ttf/.otf)을 모아 둔 폴더
CAPCUT_DIR = _expand(CFG["capcut_projects_dir"]) if CFG.get("capcut_projects_dir") else _default_capcut()
JOBS_DIR = _expand(CFG.get("jobs_dir", KIT / "jobs"))
TEMPLATE_JSON = KIT / "템플릿" / "draft_template.json"
SFX_MAP = PIPE / "styles" / "sfx_map.json"
WHISPER_MODEL = CFG.get("whisper_model", "large-v3")
ASR = os.environ.get("REEL_ASR", CFG.get("asr", "auto"))   # auto | faster | mlx
MODELS_DIR = _expand(CFG.get("models_dir", KIT / "models"))


def posix(p):
    """캡컷 편집 데이터에 쓰는 경로. Windows 캡컷도 C:/... 처럼 슬래시를 쓴다."""
    return Path(os.path.abspath(str(p))).as_posix()


def font(name):
    """글꼴 파일 경로(문자열, 슬래시). 파일이 없으면 경고만 한다(캡컷이 기본 글꼴로 대신한다)."""
    p = FONT_DIR / name
    if not p.exists():
        print(f"경고: 글꼴 파일이 없습니다 → {p}", file=sys.stderr)
    return posix(p)


def fill(obj):
    """템플릿 JSON 안의 자리 표시자 {FONT_DIR}·{SFX_DIR}를 실제 경로로 바꾼다."""
    if isinstance(obj, dict):
        return {k: fill(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [fill(v) for v in obj]
    if isinstance(obj, str) and "{" in obj:
        return obj.replace("{FONT_DIR}", posix(FONT_DIR)).replace("{SFX_DIR}", posix(SFX_DIR))
    return obj


CAPCUT_CACHE = (CAPCUT_DIR.parent.parent / "Cache") if CAPCUT_DIR.name == "com.lveditor.draft" else CAPCUT_DIR / "Cache"


def load_json(path):
    """자리 표시자를 채워서 JSON을 읽는다. 텍스트 재료의 content는 JSON 문자열 안에 경로가 들어 있어 문자열 치환으로 처리한다.
    {FONT_DIR} 글꼴 폴더, {SFX_DIR} 효과음 폴더, {CAPCUT_CACHE} 캡컷 캐시 폴더(타자기 같은 애니메이션 효과. 없으면 캡컷이 다시 받는다고 보고 있다, 미확인)"""
    s = Path(path).read_text(encoding="utf-8")
    s = (s.replace("{FONT_DIR}", posix(FONT_DIR)).replace("{SFX_DIR}", posix(SFX_DIR))
         .replace("{CAPCUT_CACHE}", CAPCUT_CACHE.as_posix()))
    return json.loads(s)


def src_dir(work, edl_src=None):
    """원본 폴더. 작업 폴더 안 src/가 있으면 항상 그것을 쓴다(EDL의 SRC보다 우선)."""
    w = Path(work)
    if (w / "src").is_dir():
        return posix(w / "src") + "/"
    if edl_src:
        return posix(_expand(edl_src)) + "/"
    sys.exit(f"원본 폴더가 없습니다: {w / 'src'}")
