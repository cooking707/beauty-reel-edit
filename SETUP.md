# 릴스 편집 세팅 (클로드 코드가 읽고 실행하는 문서)

사용자는 소정님이다. 개발을 모르고, Windows PC에 캡컷 PC와 클로드 코드가 깔려 있다.
**사용자에게 묻지 말고 끝까지 진행한다.** 오류가 나면 원인을 찾아 직접 고치고 다시 실행한다. 진행 상황은 단계마다 한 줄씩 쉬운 말로 알린다.
처음에 「세팅 시작할게요. 큰 파일을 받아서 시간이 좀 걸려요. 컴퓨터는 켜 두세요」라고 한 번 알린다.

## 1. 키트 받기

- 위치는 `C:\reel\beauty-reel-edit`이다.
- 폴더가 없으면 `git clone https://github.com/cooking707/beauty-reel-edit C:\reel\beauty-reel-edit`
- 이미 있으면 `git -C C:\reel\beauty-reel-edit pull --ff-only`
- git이 없으면 https://codeload.github.com/cooking707/beauty-reel-edit/zip/refs/heads/main 을 받아 풀고, 폴더 이름을 `beauty-reel-edit`로 맞춘다.

## 2. 설치 스크립트 실행

```
powershell -NoProfile -ExecutionPolicy Bypass -File C:\reel\beauty-reel-edit\setup\setup.ps1
```

- 하는 일: 파이썬 3.11·FFmpeg 설치(winget), 효과음·글꼴 내려받기(`C:\reel\sfx`, `C:\reel\fonts`), 글꼴 설치, 파이썬 패키지 설치, `config.json` 작성, 모델 미리 받기, 「릴스 편집」 스킬 설치(`%USERPROFILE%\.claude\skills\reel-edit`).
- 몇 GB를 받으므로 오래 걸린다. 명령 시간 제한에 걸리면 백그라운드로 돌리고 끝날 때까지 기다린다.
- 여러 번 돌려도 안전하다. 실패하면 마지막 `=== n/7 ===` 단계의 오류를 보고 고친 뒤 다시 돌린다.
  - winget이 없으면 python.org에서 3.11 설치 파일, gyan.dev에서 FFmpeg를 받아 설치한 뒤 다시 돌린다.
  - 효과음 zip 받기가 막히면(드라이브 제한) 같은 파일을 다른 방법(curl, 잠시 뒤 재시도)으로 받아 `C:\reel`에 풀어 `sfx`, `fonts` 폴더를 만든다.
- 마지막 줄에 `SETUP_DONE`이 나와야 끝이다.

## 3. 확인

- `ffmpeg -version`이 된다.
- `C:\reel\sfx`에 상황 폴더 12개, `C:\reel\fonts`에 글꼴 7개가 있다.
- 스크립트가 「CapCut draft folder not found」 경고를 냈으면 이때만 소정님에게 묻는다: 「캡컷 → 설정 → 초안 위치에 나오는 경로를 알려 주세요」. 받은 경로를 자동 편집 폴더의 `config.json` `capcut_projects_dir`에 넣는다.
- 캡컷을 껐다 켜서 글꼴 목록에 Pretendard, Paperlogy가 보이는지 소정님에게 한 번 확인받는다.

## 4. 끝나면 소정님에게 이렇게 알린다

```
세팅 끝났어요.

편집할 때는 클로드 코드에 이렇게만 말하면 돼요.
  「릴스 편집해줘」 + 영상이 있는 폴더 + 기획안(붙여 넣기)

미리보기 영상이 열리면 보고 고칠 점을 말해 주세요. 다 되면 캡컷에서 열어 마무리하시면 돼요.
편집 규칙이 궁금하면 「편집 가이드 보여줘」라고 하세요.
```

## 5. 첫 편집 때 함께 확인할 것

Windows 캡컷 자동 등록은 이 PC에서 처음 해 보는 것이다. 첫 편집 때 캡컷 목록에 프로젝트가 보이고 열리는지 확인하고,
안 되면 자동 편집 폴더 `CLAUDE.md` 6절의 대체 경로(미리보기 영상 + 자막 SRT)로 넘어간다.
