# 뷰티 릴스 편집 키트

소정님 뷰티 릴스를 대표님 편집 방식 그대로 편집하기 위한 자료입니다.

- **가이드 사이트(먼저 보기)**: https://cooking707.github.io/beauty-reel-edit/ (세부 가이드: guide.html)
- **효과음·글꼴(드라이브)**: https://drive.google.com/drive/folders/1N4UJZCjf1VI16feVnMnZJbPJcJlJz30G

## 두 가지 방법

| | 방법 A 직접 편집 | 방법 B 자동 편집 |
|---|---|---|
| 누가 | 소정님이 캡컷 PC에서 손으로 | 클로드 코드가 1차본, 소정님이 캡컷에서 마무리 |
| 읽을 것 | [`직접편집/편집규칙.md`](직접편집/편집규칙.md) | [`자동편집/README.md`](자동편집/README.md) |
| 준비물 | 캡컷 PC, 드라이브 자료 | 캡컷 PC, 드라이브 자료, 클로드 코드 |

규칙은 두 방법이 같습니다. 자동 편집도 `직접편집/편집규칙.md`의 규칙대로 편집합니다.

## 클로드 코드로 시작하기 (Windows)

클로드 코드에 아래 한 줄을 붙여 넣으면 클로드가 레포 받기, 효과음·글꼴 설치, 파이썬 설치까지 전부 합니다([`SETUP.md`](SETUP.md)).

```
https://raw.githubusercontent.com/cooking707/beauty-reel-edit/main/SETUP.md 를 curl로 받아 읽고, 적힌 대로 릴스 편집 세팅을 끝까지 해 줘.
```

세팅이 끝나면 클로드 코드 어디서든 「릴스 편집해줘」라고 말하면 됩니다.

## 폴더

```
SETUP.md     클로드 코드용 설치 순서
setup/       설치 스크립트, 「릴스 편집」 스킬
docs/        가이드 사이트(시작 페이지 index.html, 세부 가이드 guide.html)
직접편집/     캡컷 직접 편집 규칙, 자막 모양 값, 효과음 표, 체크리스트
자동편집/     Windows용 자동 편집 도구와 클로드 코드 지시서
CLAUDE.md    소정님 클로드 코드가 이 폴더에서 먼저 읽는 안내
```

촬영 원본과 편집 결과 영상은 이 레포에 올리지 않습니다(`.gitignore`로 막아 두었습니다).
