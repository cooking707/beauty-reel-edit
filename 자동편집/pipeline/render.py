"""<작업 폴더>/draft/draft_info.json을 scripts/render_preview.py로 렌더링한다(캡컷 목록 등록 없이).

마지막 합성 ffmpeg가 출력을 다 쓰고도 끝나지 않는 경우가 있어(2026-09-30, 입력 55개, 두 번 재현), 출력 파일 크기가
30초 동안 그대로면 SIGINT를 보내 마무리시킨다. ffmpeg는 SIGINT를 받으면 파일을 정상 종료 처리한다.
사용: python render.py <작업 폴더>   → <작업 폴더>/미리보기.mp4
"""
import os, signal, subprocess, sys, time
import paths  # noqa: E402,F401  (설정·UTF-8)
HERE = os.path.dirname(os.path.abspath(__file__))
import render_preview


def run(cmd):
    out = cmd[-1]
    if "concat" in cmd and "-c" in cmd:
        # 조각을 -c copy로 이어 붙이면 mkv 타임스탬프가 조각마다 몇 ms씩 늘어나 영상이 소리보다 점점 늦어진다
        # (2026-10-03 콧볼 축소: 54조각에 0.33초, "뒤로 갈수록 입모양이 느리다"). 프레임·표본 번호로 다시 매긴다.
        i = cmd.index("-c")
        cmd = cmd[:i] + ["-vf", f"setpts=N/{render_preview.FPS}/TB", "-af", f"asetpts=N/{render_preview.SR}/TB",
                         "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p",
                         "-c:a", "pcm_s16le"] + cmd[i + 2:]
    if "-vf" in cmd:  # 조각 인코딩: 원본마다 색 범위(yuv420p/yuvj420p)가 달라도 조각은 같은 범위로 맞춘다
        i = cmd.index("-vf")
        cmd = cmd[:i + 1] + [cmd[i + 1] + ",scale=out_range=tv,format=yuv420p"] + cmd[i + 2:-1] + ["-color_range", "tv", out]
    win = sys.platform.startswith("win")  # Windows에는 SIGINT를 보낼 수 없어 표준 입력으로 q를 보내 마무리시킨다
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE if win else subprocess.DEVNULL)
    last, since = -1, time.time()
    while p.poll() is None:
        time.sleep(2)
        size = os.path.getsize(out) if os.path.exists(out) else -1
        if size != last:
            last, since = size, time.time()
        elif size > 0 and time.time() - since > 30:
            print("출력이 30초 동안 멈춤 → SIGINT로 마무리", flush=True)
            if win:
                try:
                    p.stdin.write(b"q")
                    p.stdin.flush()
                except OSError:
                    pass
            else:
                p.send_signal(signal.SIGINT)
            try:
                p.wait(60)
            except subprocess.TimeoutExpired:
                p.kill()
                raise
            return
    if p.returncode:
        raise subprocess.CalledProcessError(p.returncode, cmd[:4])


render_preview.run = run
work = os.path.abspath(sys.argv[1])
render_preview.ROOT = work
render_preview.main("draft", os.path.join(work, "미리보기.mp4"))
