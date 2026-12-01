"""캡컷 편집 데이터(draft)를 만들 때 쓰는 공용 도구(build.py·render_preview.py가 쓴다).
원래는 등록까지 하던 파일이라 아래 설명 일부는 옛 내용이다. 등록은 register.py가 한다.


템플릿 프로젝트(완성된 0927)의 세그먼트·재료를 틀로 복제하고 값만 바꾼다.
템플릿 프로젝트 폴더는 읽기만 하고, 새 폴더를 만들어 거기에 쓴다.
사용: python build_draft.py <trimmed.json> <zoom.json> <템플릿 프로젝트명> <새 프로젝트명>
캡컷을 종료한 상태에서 실행해야 목록(root_meta_info.json)에 안전하게 등록된다.
"""
import copy, json, os, shutil, subprocess, sys, time, uuid
import paths  # noqa: E402,F401  (설정·UTF-8)

ROOT = str(paths.CAPCUT_DIR)
FPS = 30
VOICE_VOL = 2.300691604614258  # +7.2dB, 사용자 확정

def uid():
    return str(uuid.uuid4()).upper()


def us(sec):
    """초 → 프레임 경계에 맞춘 마이크로초"""
    return int(round(round(sec * FPS) / FPS * 1e6))


def probe_dur(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout
    return float(out.strip())


class Draft:
    def __init__(self, tpl):
        self.j = tpl
        self.M = {}
        for k, v in tpl["materials"].items():
            if isinstance(v, list):
                for x in v:
                    if isinstance(x, dict) and "id" in x:
                        self.M[x["id"]] = (k, x)
        self.new_mats = {k: [] for k, v in tpl["materials"].items() if isinstance(v, list)}

    def add_mat(self, kind, mat):
        self.new_mats[kind].append(mat)
        return mat["id"]

    def clone_refs(self, seg):
        """세그먼트의 부가 재료를 새 ID로 복제한다. 전환 재료는 뺀다."""
        refs = []
        for r in seg["extra_material_refs"]:
            kind, mat = self.M[r]
            if kind == "transitions":
                continue
            m = copy.deepcopy(mat)
            m["id"] = uid()
            refs.append(self.add_mat(kind, m))
        return refs

    def mat_of(self, ref_ids, kind):
        for r in ref_ids:
            for m in self.new_mats[kind]:
                if m["id"] == r:
                    return m
        return None


def zoom_clip(z):
    px, py, s = z
    u, v = (px - 180) / 180, (320 - py) / 320
    tx, ty = -s * u, -s * v
    lim = s - 1  # 화면 밖 빈 공간이 생기지 않게 제한
    tx, ty = max(-lim, min(lim, tx)), max(-lim, min(lim, ty))
    return {"x": s, "y": s}, {"x": tx, "y": ty}


def check_overlaps(j):
    """모든 트랙에서 조각 겹침, 메인 영상 트랙에서 틈을 검사한다. 하나라도 있으면 중단."""
    for ti, tr in enumerate(j["tracks"]):
        segs = sorted(tr["segments"], key=lambda s: s["target_timerange"]["start"])
        for p, q in zip(segs, segs[1:]):
            end = p["target_timerange"]["start"] + p["target_timerange"]["duration"]
            gap = q["target_timerange"]["start"] - end
            assert gap >= 0, f"트랙 {ti}({tr['type']}) 겹침 {gap}us"
            assert ti != 0 or gap == 0, f"메인 영상 트랙 틈 {gap}us"


def set_text(mat, text):
    c = json.loads(mat["content"])
    c["text"] = text
    for st in c.get("styles", []):
        st["range"] = [0, len(text)]
    c["styles"] = c["styles"][:1]
    mat["content"] = json.dumps(c, ensure_ascii=False)
    for k in ("recognize_text", "recognize_task_id"):
        if k in mat:
            mat[k] = ""
    if "words" in mat:
        mat["words"] = {"start_time": [], "end_time": [], "text": []}
    if "base_content" in mat:
        mat["base_content"] = mat["content"]
