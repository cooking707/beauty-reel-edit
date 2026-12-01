# 자동 편집 키트 (Windows)

촬영 원본을 넣으면 컷 편집·자막·효과음·확대가 들어간 1차 편집본을 자동으로 만듭니다.
결과는 두 가지입니다: 바로 볼 수 있는 `미리보기.mp4`와, 캡컷에서 이어서 고칠 수 있는 캡컷 프로젝트입니다.
편집 판단(어느 말을 살리고 자막을 어떻게 쓸지)은 클로드 코드가 `CLAUDE.md`를 읽고 합니다.

> 설치는 자동입니다. 클로드 코드가 레포 맨 위의 `SETUP.md`대로 `setup\setup.ps1`을 돌려 1~2절을 모두 대신 합니다(설치 위치 `C:\reel`, 효과음 `C:\reel\sfx`, 글꼴 `C:\reel\fonts`). 아래 1~2절은 손으로 할 때의 참고입니다.

## 1. 설치 (처음 한 번)

PowerShell을 열고 차례로 실행합니다.

```powershell
winget install -e --id Python.Python.3.11
winget install -e --id Gyan.FFmpeg
```

설치가 끝나면 PowerShell을 껐다 다시 켭니다. 그다음 이 폴더(`자동편집`)로 이동해 패키지를 설치합니다.

```powershell
cd 자동편집
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
setx PYTHONUTF8 1
```

`setx PYTHONUTF8 1`은 한글 파일이 깨지지 않게 하는 설정입니다. 실행한 뒤 PowerShell을 한 번 더 껐다 켭니다.

## 2. 자료 준비 (처음 한 번)

1. 디스코드로 받은 드라이브 링크에서 **편집자료.zip**을 받아 `C:\reel\`에 풉니다. `C:\reel\sfx`(효과음 12개 상황 폴더)와 `C:\reel\fonts`(글꼴)가 생깁니다.
2. 글꼴 폴더 안의 글꼴 파일을 모두 선택하고 오른쪽 클릭 → **설치**도 해 둡니다(캡컷에서 글꼴이 바로 보이게).
3. `config.example.json`을 복사해 `config.json`으로 이름을 바꾸고, 경로가 내 컴퓨터와 맞는지 확인합니다.
   - 캡컷 프로젝트 폴더는 캡컷 → 설정 → **초안 위치(Draft location)** 에 나오는 경로입니다. 기본값이면 그대로 둡니다.

## 3. 한 편 편집하기

```powershell
# (1) 작업 폴더를 만들고 촬영 원본을 src 폴더에 넣는다
mkdir C:\reel\jobs\1205_주제\src
# (2) 받아 적기·얼굴 좌표 준비 (처음에는 모델 내려받기 때문에 오래 걸린다)
.\.venv\Scripts\python pipeline\prep.py C:\reel\jobs\1205_주제
# (3) 클로드 코드가 islands.json과 기획안을 보고 edl.py를 쓴다 (CLAUDE.md)
# (4) 편집본 만들기 → 미리보기.mp4
.\.venv\Scripts\python pipeline\make.py C:\reel\jobs\1205_주제
# (5) 검사
.\.venv\Scripts\python pipeline\check_output.py C:\reel\jobs\1205_주제
# (6) 캡컷을 끄고 등록 → 캡컷을 켜면 목록 맨 앞에 보인다
.\.venv\Scripts\python pipeline\register.py C:\reel\jobs\1205_주제 1205_주제_1차
```

캡컷 등록이 안 되면(목록에 안 보이거나 열리지 않으면) 대체 경로를 씁니다.

```powershell
.\.venv\Scripts\python pipeline\export_fallback.py C:\reel\jobs\1205_주제
```

`내보내기` 폴더에 `미리보기.mp4`(완성 영상), `자막.srt`, `효과음표.csv`가 생깁니다.

## 4. 걸리는 시간 (대략)

- 그래픽카드(NVIDIA)가 없으면 받아 적기를 CPU로 해서 느립니다. 원본 3~4분 기준 10~30분쯤 걸릴 수 있습니다 [추정].
- 검토용으로 빨리 보고 싶으면 `$env:FAST="1"`을 먼저 실행한 뒤 make.py를 돌립니다(말 잘림 재검사를 건너뜀).

## 5. 들어 있는 것

| 파일 | 하는 일 |
|---|---|
| `pipeline/prep.py` | 섬 전사(islands.py) → 단어 시각 정렬(align_islands.py) → 얼굴·손 좌표(vision_points.py) |
| `pipeline/make.py` | 컷 다듬기 → 확대 → 캡컷 편집 데이터 → 자막 스타일 → 미리보기 |
| `pipeline/check_output.py` | 자막 싱크, 컷 끝 말 잘림, 남은 마, 다시 받아 적은 대사 |
| `pipeline/register.py` | 캡컷 프로젝트로 등록 |
| `pipeline/export_fallback.py` | 등록이 안 될 때 mp4·SRT·효과음표로 내보내기 |
| `pipeline/take_check.py` | 같은 말을 두 번 찍었을 때 두 테이크를 받아 적어 비교 |
| `pipeline/styles/sfx_map.json` | 효과음 키 → 효과음_상황별 폴더 파일, 볼륨 |
| `템플릿/` | 캡컷 편집 데이터 틀(개인 경로를 지운 정리본) |

## 6. 대표님 Mac 버전과 다른 점

- 받아 적기: mlx-whisper → faster-whisper(같은 large-v3 모델).
- 얼굴·손 좌표: Apple Vision → MediaPipe. 사물 사각형: Apple Vision → OpenCV. 얼굴 부위 확대는 거의 같고(대조 7컷 중 6컷이 5~10px 안),
  손에 든 물건 확대(product)는 배율이 다르게 나올 때가 많습니다. 미리보기에서 보고 어긋나면 EDL `ZOOM_SET`으로 직접 정합니다.
- 빠진 것: 프리미어 노크 자막 덮기, 피드백 페이지, 효과음 듣기 검사(earshot). 이 부분은 캡컷에서 직접 합니다.
- Windows 캡컷 등록은 아직 Windows에서 시험하지 않았습니다. 첫 실행 때 확인이 필요합니다.
