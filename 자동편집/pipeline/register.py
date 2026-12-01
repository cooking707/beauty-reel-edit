"""make.py가 만든 <작업>/draft/draft_info.json을 캡컷 프로젝트로 등록한다(Windows·Mac 공통).

캡컷 프로젝트 폴더(config.json capcut_projects_dir, Windows 기본값 %LOCALAPPDATA%\\CapCut\\User Data\\Projects\\com.lveditor.draft)
아래에 <이름> 폴더를 만들고 편집 데이터를 넣는다. 캡컷을 끈 상태에서 실행한다(켜져 있으면 캡컷이 목록을 덮어쓴다).
- Windows 캡컷은 draft_content.json, Mac 캡컷은 draft_info.json을 읽는다. 둘 다 쓴다(같은 내용).
- 프로젝트 목록(root_meta_info.json)이 있으면 맨 앞에 항목을 넣는다(바꾸기 전 사본을 남긴다).
- 이미 같은 이름이 있으면 멈춘다. 고친 판은 새 이름(<작업>_2차 등)으로 등록한다. 손으로 고친 프로젝트를 덮지 않기 위해서다.
사용: python pipeline/register.py <작업 폴더> <프로젝트 이름>

[미확인] Windows 캡컷에서 이렇게 만든 프로젝트가 열리는지는 대표님 Mac에서 시험하지 못했다(Mac 캡컷에서는 같은 방식이 된다).
안 열리면 export_fallback.py로 미리보기 mp4 + 자막 SRT + 효과음 표를 만들어 캡컷에 직접 불러온다.
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths  # noqa: E402

SKELETON = paths.KIT / "템플릿" / "project_skeleton.json"


def capcut_running():
    try:
        if paths.IS_WIN:
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe"], capture_output=True, text=True,
                                 encoding="utf-8", errors="replace").stdout
            return "CapCut.exe" in out
        return subprocess.run(["pgrep", "-x", "CapCut"], capture_output=True).returncode == 0
    except FileNotFoundError:
        return False


def slashes(o):
    """편집 데이터 안 경로를 모두 슬래시(/)로 맞춘다(Windows 역슬래시 → 슬래시)."""
    if isinstance(o, dict):
        return {k: slashes(v) for k, v in o.items()}
    if isinstance(o, list):
        return [slashes(v) for v in o]
    if isinstance(o, str) and len(o) > 2 and o[1:3] == ":\\":
        return o.replace("\\", "/")
    return o


def record(work, name, j):
    rp = os.path.join(work, "캡컷등록.json")
    log = json.load(open(rp)) if os.path.exists(rp) else []
    log.append(dict(name=name, at=time.strftime("%Y-%m-%dT%H:%M:%S"), duration=round(j["duration"] / 1e6, 2)))
    json.dump(log, open(rp, "w"), ensure_ascii=False, indent=1)


def main(work, name):
    work = os.path.abspath(work)
    if not os.environ.get("REEL_SKIP_CAPCUT_CHECK") and capcut_running():
        sys.exit("캡컷이 켜져 있습니다. 캡컷을 완전히 끈 뒤 다시 실행하세요.")
    root_dir = paths.CAPCUT_DIR
    if not root_dir.is_dir():
        sys.exit(f"캡컷 프로젝트 폴더가 없습니다: {root_dir}\n캡컷을 한 번 켜서 빈 프로젝트를 하나 만든 뒤, "
                 f"그 폴더 위치를 config.json capcut_projects_dir에 적으세요.")
    new_dir = root_dir / name
    if new_dir.exists():
        sys.exit(f"이미 있는 이름입니다: {new_dir}\n새 이름(예: {name}_2차)으로 등록하세요.")
    j = json.load(open(os.path.join(work, "draft", "draft_info.json")))
    j = slashes(j)
    for a in j["materials"].get("audios", []) + j["materials"].get("videos", []):
        p = a.get("path", "")
        if p and not os.path.exists(p):
            print("경고: 파일이 없습니다(캡컷에서 미디어 연결이 끊긴 것으로 보인다):", p)
    if paths.IS_WIN:
        for k in ("platform", "last_modified_platform"):
            if isinstance(j.get(k), dict):
                j[k]["os"] = "windows"
    sk = json.load(open(SKELETON))
    now, total, draft_id = int(time.time() * 1e6), j["duration"], str(uuid.uuid4()).upper()
    tl = sk["project_json"]["main_timeline_id"]
    assert j["id"] == tl, "편집 데이터 id가 뼈대 main_timeline_id와 다르다(템플릿을 바꿨다면 둘을 맞춘다)"
    blob = json.dumps(j, ensure_ascii=False, separators=(",", ":"))
    os.makedirs(new_dir / "Timelines" / tl, exist_ok=True)
    for d in (new_dir, new_dir / "Timelines" / tl):
        for f in ("draft_content.json", "draft_info.json"):
            open(d / f, "w").write(blob)
    pj = copy.deepcopy(sk["project_json"])
    pj.update(create_time=now, update_time=now, id=str(uuid.uuid4()).upper())
    for t in pj["timelines"]:
        t.update(create_time=now, update_time=now)
    json.dump(pj, open(new_dir / "Timelines" / "project.json", "w"), ensure_ascii=False)
    for key, f in (("draft_agency_config", "draft_agency_config.json"), ("timeline_layout", "timeline_layout.json"),
                   ("attachment_pc_common", "attachment_pc_common.json")):
        json.dump(sk[key], open(new_dir / f, "w"), ensure_ascii=False)
    meta = copy.deepcopy(sk["draft_meta_info"])
    meta.update(draft_fold_path=new_dir.as_posix(), draft_root_path=root_dir.as_posix(), draft_id=draft_id,
                draft_name=name, tm_duration=total, tm_draft_modified=now, tm_draft_create=now)
    json.dump(meta, open(new_dir / "draft_meta_info.json", "w"), ensure_ascii=False)
    rp = root_dir / "root_meta_info.json"
    if rp.exists():
        shutil.copy(rp, str(rp) + ".before_" + name)
        root = json.load(open(rp))
        ent = copy.deepcopy(sk["root_entry"])
        ent.update(draft_fold_path=new_dir.as_posix(), draft_root_path=root_dir.as_posix(),
                   draft_json_file=(new_dir / ("draft_content.json" if paths.IS_WIN else "draft_info.json")).as_posix(),
                   draft_cover=(new_dir / "draft_cover.jpg").as_posix(), draft_id=draft_id, draft_name=name,
                   tm_duration=total, tm_draft_modified=now, tm_draft_create=now)
        root.setdefault("all_draft_store", []).insert(0, ent)
        if isinstance(root.get("draft_ids"), int):
            root["draft_ids"] += 1
        json.dump(root, open(rp, "w"), ensure_ascii=False)
    else:
        print("알림: root_meta_info.json이 없어 목록에는 넣지 않았다. 캡컷을 켜면 폴더를 읽어 목록에 띄우는지 확인한다.")
    record(work, name, j)
    print(f"등록: {name} ({total / 1e6:.2f}초) → {new_dir}")
    print("캡컷을 켜서 프로젝트 목록 맨 앞을 확인하세요.")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
