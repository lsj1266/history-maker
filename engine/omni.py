# -*- coding: utf-8 -*-
"""3단계(선택) — 오프닝 움직이는 영상: Gemini Omni Flash 3컷.

첫 3장면의 시네마틱 그림을 첫 프레임으로 넣어 7초 클립을 만들고,
0.6초 디졸브로 이어 붙여 오프닝 한 덩어리(약 19.8초)로 만든다.
Veo 3.1 preview는 2026-10-22 서비스 종료되어 Omni Flash로 대체했다.
"""
import os
import re
import subprocess

from . import media
from .cost import VIDEO
from .util import (ensure_dir, ffmpeg_banner, filter_complex_args, find_ffmpeg,
                   probe_duration, run)

MOTION = ("slow cinematic camera push-in with subtle parallax, atmospheric dust drifting in the light, "
          "cloth and torch flames moving gently, faces calm and still, historically accurate, "
          "no text, no captions, no watermark, no modern objects")


def _motion_prompt(scene, i):
    base = (scene.get("imagePromptEn") or scene.get("keyword_en") or "").strip()
    if not base:
        base = scene.get("heading") or "historical scene"
    return "%s. %s" % (base, MOTION)


def _merge(clips, out_path, log):
    ffmpeg, ffprobe = find_ffmpeg(log)
    durs = [max(1.0, probe_duration(c, ffprobe)) for c in clips]
    if len(clips) == 1:
        try:
            os.replace(clips[0], out_path)
        except Exception:
            import shutil
            shutil.copyfile(clips[0], out_path)
        return out_path, durs[0]
    xf = 0.6
    lines = []
    for k, c in enumerate(clips):
        lines.append("[%d:v]scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,"
                     "crop=1920:1080,setsar=1,fps=25,trim=duration=%.3f,setpts=PTS-STARTPTS[v%d];"
                     % (k, durs[k], k))
    last = "v0"
    cum = 0.0
    for k in range(1, len(clips)):
        cum += durs[k - 1]
        off = max(0.0, cum - xf * k)
        out = "x%d" % k
        lines.append("[%s][v%d]xfade=transition=fade:duration=%.2f:offset=%.3f[%s];"
                     % (last, k, xf, off, out))
        last = out
    total = sum(durs) - xf * (len(clips) - 1)
    # 필터는 파일로 넘기지 않고 명령줄에 직접 넣는다 — 모든 ffmpeg 빌드에서 동작
    cmd = [ffmpeg, "-v", "error", "-y"]
    for c in clips:
        cmd += ["-i", c]
    cmd += [*filter_complex_args(ffmpeg, "".join(lines).rstrip(";")), "-map", "[%s]" % last,
            "-t", "%.3f" % total, "-r", "25", "-c:v", "libx264", "-preset", "medium",
            "-crf", "18", "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", out_path]
    run(cmd, check=True, banner=ffmpeg_banner(ffmpeg))
    return out_path, total


def make_opening(scenes, images, workdir, settings, log=print, progress=None, should_stop=None,
                 stats=None, clips=None):
    """오프닝 클립 시퀀스를 만든다. 실패하면 None (본편은 그림으로 계속).

    로 v2.3.11 — 컷 수를 고를 수 있다(기본 3컷 · 안전 가드로 1컷). 1컷은 약 7초 · 약 1,000원.
    """
    stats = stats if stats is not None else {}
    key = settings.get("paidGeminiKey") or ""
    if not key:
        log("유료 Gemini 키가 없어 오프닝 움직이는 영상을 건너뜁니다")
        return None
    out_dir = ensure_dir(os.path.join(workdir, "opening"))
    n = min(VIDEO["clips"], len(scenes), len(images))
    try:
        want = int(clips if clips is not None else VIDEO["clips"])
    except Exception:
        want = VIDEO["clips"]
    n = min(n, max(1, want))
    if n <= 0:
        return None
    clips = []
    for i in range(n):
        if should_stop and should_stop():
            break
        if progress:
            progress(4 + 88 * i / max(1, n), "오프닝 영상 %d/%d 컷 만드는 중… (1컷 1~2분)" % (i + 1, n))
        path = os.path.join(out_dir, "clip_%02d.mp4" % (i + 1))
        try:
            media.generate_video(_motion_prompt(scenes[i], i), path, key,
                                 model=VIDEO["model"], image_path=images[i]["path"],
                                 seconds=VIDEO["seconds"], resolution=VIDEO["resolution"], log=log)
            clips.append(path)
            stats["video_usd"] = stats.get("video_usd", 0.0) + VIDEO["per_sec_usd"] * VIDEO["seconds"]
            stats["video_clips"] = stats.get("video_clips", 0) + 1
            log("오프닝 %d컷 완성" % (i + 1))
        except Exception as ex:
            log("오프닝 %d컷 실패: %s" % (i + 1, str(ex)[:180]))
            break
    if not clips:
        return None
    try:
        out = os.path.join(workdir, "opening.mp4")
        path, total = _merge(clips, out, log)
        log("오프닝 영상 완성: %.1f초 · %d컷" % (total, len(clips)))
        if progress:
            progress(100, "오프닝 영상 완성")
        return {"path": path, "seconds": round(total, 2), "clips": len(clips)}
    except Exception as ex:
        log("오프닝 영상 합치기 실패: %s" % str(ex)[:180])
        return None
