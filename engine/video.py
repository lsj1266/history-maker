# -*- coding: utf-8 -*-
"""5단계 — 영상 조립 (1920×1080 역사 다큐).

· 아주 느리고 묵직한 켄번즈 줌·패닝
· 영화 톤 색보정 (contrast 1.06 · saturation 0.86 · vignette)
· 0.8초 부드러운 디졸브
· 오프닝 움직이는 영상(Gemini Omni Flash) 클립을 첫 장면에 사용
"""
import os
import re
import subprocess

from .util import filter_script_args, find_ffmpeg, probe_duration, run

FPS = 25
XFADE = 0.8
BATCH = 4          # 한 번에 굽는 컷 수 (메모리 4GB PC에서도 안전)

GRADE = "eq=contrast=1.06:saturation=0.86:brightness=-0.012,vignette=PI/5"
W, H, SW, SH = 1920, 1080, 2048, 1152


def _motion(i, n_frames):
    """아주 느린 카메라 움직임 (줌 5.5% · 좌우/상하 패닝)."""
    kind = i % 5
    zmax = 1.055
    f = max(2, n_frames - 1)
    if kind == 0:
        z = "1+%.3f*on/%d" % (zmax - 1, f)
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif kind == 1:
        z = "%.3f-%.3f*on/%d" % (zmax, zmax - 1, f)
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif kind == 2:
        z = "1+%.3f*on/%d" % (zmax - 1, f)
        x = "(iw-iw/zoom)*on/%d" % f
        y = "ih/2-(ih/zoom/2)"
    elif kind == 3:
        z = "1+%.3f*on/%d" % (zmax - 1, f)
        x = "(iw-iw/zoom)*(1-on/%d)" % f
        y = "ih/2-(ih/zoom/2)"
    else:
        z = "%.3f-%.3f*on/%d" % (zmax, zmax - 1, f)
        x = "iw/2-(iw/zoom/2)"
        y = "(ih-ih/zoom)*(1-on/%d)" % f
    return z, x, y


def _image_filter(k, frames, dur, w, h, sw, sh, grade):
    z, x, y = _motion(k, frames)
    return ("[%d:v]scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,"
            "crop=%d:%d,setsar=1,"
            "zoompan=z='%s':x='%s':y='%s':d=%d:s=%dx%d:fps=%d,"
            "%s,trim=duration=%.3f,setpts=PTS-STARTPTS,format=yuv420p[v%d]"
            % (k, sw, sh, sw, sh, z, x, y, frames, w, h, FPS, grade, dur, k))


def _video_filter(k, dur, w, h, sw, sh, grade):
    return ("[%d:v]scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,"
            "crop=%d:%d,setsar=1,fps=%d,%s,trim=duration=%.3f,setpts=PTS-STARTPTS,"
            "scale=%d:%d,format=yuv420p[v%d]"
            % (k, sw, sh, sw, sh, FPS, grade, dur, w, h, k))


def scene_tail(gap=0.8, xfade=XFADE):
    """장면 그림 길이에 더할 꼬리(초).

    그림 길이 = 내레이션 + gap + xfade 로 두면, 디졸브가 시작되는 순간이
    다음 장면 내레이션이 시작되는 순간과 정확히 같아진다(장면 수와 무관).
    전처럼 1.5초 고정으로 두면 장면마다 0.1초씩 밀려 25장면에서 2.5초 어긋난다.
    """
    try:
        g = max(0.0, float(gap))
    except Exception:
        g = 0.8
    return round(g + xfade, 3)


def sequence_offsets(narr_durs, gap=0.8, xfade=XFADE):
    """장면별 (그림 시작, 음성 시작) 시각 — 두 값이 같아야 컷과 내레이션이 따로 놀지 않는다."""
    tail = scene_tail(gap, xfade)
    pic = aud = 0.0
    out = []
    for d in narr_durs or []:
        try:
            d = max(0.3, float(d))
        except Exception:
            d = 0.3
        out.append({"pictureStart": round(pic, 3), "voiceStart": round(aud, 3),
                    "duration": round(d + tail, 3)})
        pic += d + tail - xfade
        aud += d + gap
    return out


def _xfade_chain(n, durations, start_label=0, xfade=XFADE):
    lines = []
    last = "v%d" % start_label
    cum = 0.0
    for i in range(1, n):
        cum += durations[i - 1]
        off = cum - xfade * i
        out = "x%d" % i
        lines.append("[%s][v%d]xfade=transition=fade:duration=%.2f:offset=%.3f[%s];"
                     % (last, i, xfade, max(0.0, off), out))
        last = out
    total = sum(durations) - xfade * (n - 1)
    return lines, last, total


def _run_ffmpeg(cmd, cwd, total, log, progress, should_stop, base_pct, span_pct):
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace", bufsize=1)
    err = []
    for line in p.stdout:
        line = line.strip()
        if should_stop and should_stop():
            p.terminate()
            try:
                p.wait(5)
            except Exception:
                p.kill()
            raise InterruptedError("사용자가 중지했습니다")
        m = re.match(r"out_time_ms=(\d+)", line) or re.match(r"out_time_us=(\d+)", line)
        if m and total > 0 and progress:
            sec = int(m.group(1)) / 1e6
            progress(base_pct + span_pct * min(1.0, sec / total), "영상 렌더링 중…")
        elif re.match(r"^[a-z][a-z0-9_]*=", line):
            pass
        else:
            err.append(line)
            if len(err) > 80:
                err = err[-80:]
    p.wait()
    if p.returncode != 0:
        raise RuntimeError("ffmpeg 렌더 실패 (code %s):\n%s"
                           % (p.returncode, "\n".join(err[-25:])[-1200:]))


def render(scene_plan, workdir, audio_wav, log=print, progress=None, should_stop=None,
           bgm_volume=0.11):
    """
    scene_plan: [{"image": path, "duration": sec}] 또는 [{"video": path, "duration": sec}]
    audio_wav : 내레이션+BGM 믹싱이 끝난 wav
    """
    ffmpeg, ffprobe = find_ffmpeg(log)
    work = os.path.join(workdir, "render")
    os.makedirs(work, exist_ok=True)
    w, h, sw, sh = W, H, SW, SH
    color = GRADE

    inputs = []
    for s in scene_plan:
        if s.get("video"):
            inputs.append(("video", os.path.relpath(s["video"], work).replace("\\", "/")))
        else:
            inputs.append(("image", os.path.relpath(s["image"], work).replace("\\", "/")))
    durs = [round(float(s["duration"]), 3) for s in scene_plan]
    n = len(scene_plan)

    batches = [list(range(i, min(i + BATCH, n))) for i in range(0, n, BATCH)]
    batch_files = []
    total_all = sum(durs)
    done_dur = 0.0

    for bi, idxs in enumerate(batches):
        if should_stop and should_stop():
            raise InterruptedError("사용자가 중지했습니다")
        lines = []
        for k, gi in enumerate(idxs):
            if inputs[gi][0] == "video":
                lines.append(_video_filter(k, durs[gi], w, h, sw, sh, color) + ";")
            else:
                frames = max(2, int(round(durs[gi] * FPS)))
                lines.append(_image_filter(k, frames, durs[gi], w, h, sw, sh, color) + ";")
        chain, last, btotal = _xfade_chain(len(idxs), [durs[i] for i in idxs])
        script = "\n".join(lines + chain)
        with open(os.path.join(work, "filter_%02d.txt" % bi), "w", encoding="utf-8") as f:
            f.write(script)
        out = "batch_%02d.mp4" % bi
        cmd = [ffmpeg, "-v", "error", "-y"]
        for gi in idxs:
            kind, rel = inputs[gi]
            if kind == "video":
                cmd += ["-stream_loop", "-1", "-i", rel]
            else:
                cmd += ["-loop", "1", "-framerate", str(FPS), "-i", rel]
        cmd += [*filter_script_args(ffmpeg, "filter_%02d.txt" % bi), "-map", "[%s]" % last,
                "-t", "%.3f" % btotal, "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "20", "-maxrate", "6M", "-bufsize", "12M",
                "-pix_fmt", "yuv420p", "-threads", "2", "-progress", "pipe:1", "-nostats", out]
        log("영상 묶음 %d/%d 렌더링 (%.0f초 분량)" % (bi + 1, len(batches), btotal))
        base = 5 + 80 * (done_dur / max(1, total_all))
        span = 80 * (btotal / max(1, total_all))
        _run_ffmpeg(cmd, work, btotal, log, progress, should_stop, base, span)
        batch_files.append(out)
        done_dur += btotal
        if progress:
            progress(base + span, "묶음 %d/%d 완료" % (bi + 1, len(batches)))

    merged = batch_files[0]
    level = 0
    while len(batch_files) > 1:
        level += 1
        groups = [batch_files[i:i + BATCH] for i in range(0, len(batch_files), BATCH)]
        new_files = []
        for gi, g in enumerate(groups):
            if len(g) == 1:
                new_files.append(g[0])
                continue
            lines = []
            bdurs = [_dur(os.path.join(work, f), ffprobe) for f in g]
            for k, f in enumerate(g):
                lines.append("[%d:v]setsar=1,format=yuv420p,fps=%d,trim=duration=%.3f,"
                             "setpts=PTS-STARTPTS[v%d];" % (k, FPS, bdurs[k], k))
            chain, last, btotal = _xfade_chain(len(g), bdurs)
            with open(os.path.join(work, "merge_%d_%d.txt" % (level, gi)), "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines + chain))
            out = "merged_%d_%02d.mp4" % (level, gi)
            cmd = [ffmpeg, "-v", "error", "-y"]
            for f in g:
                cmd += ["-i", f]
            cmd += [*filter_script_args(ffmpeg, "merge_%d_%d.txt" % (level, gi)),
                    "-map", "[%s]" % last, "-t", "%.3f" % btotal, "-r", str(FPS),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                    "-maxrate", "5M", "-bufsize", "10M",
                    "-pix_fmt", "yuv420p", "-progress", "pipe:1", "-nostats", out]
            log("영상 합치는 중 %d단계 %d/%d" % (level, gi + 1, len(groups)))
            _run_ffmpeg(cmd, work, btotal, log, progress, should_stop, 85, 5)
            new_files.append(out)
        batch_files = new_files
        merged = batch_files[0]

    if progress:
        progress(93, "음성과 영상 합치는 중…")
    final = os.path.join(workdir, "본편_무음.mp4")
    adur = _dur(os.path.abspath(audio_wav), ffprobe)
    fade_st = max(0.0, adur - 2.0)
    cmd = [ffmpeg, "-v", "error", "-y", "-i", merged, "-i", audio_wav,
           "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
           "-af", "afade=t=out:st=%.2f:d=2" % fade_st,
           "-movflags", "+faststart", final]
    run(cmd, cwd=work, check=True)
    log("본편 영상 완성: " + final)
    if progress:
        progress(100, "영상 완료")
    return final


def _dur(f, ffprobe):
    return round(probe_duration(f, ffprobe), 3)


def make_shorts(video, out_path, ffmpeg, start=0.0, dur=29.0):
    """가로 본편 오프닝을 9:16 세로로 잘라 쇼츠 예고편을 만든다 (0원)."""
    vf = ("crop=ih*9/16:ih:(iw-ih*9/16)/2:0,scale=1080:1920:flags=lanczos,"
          "setsar=1,format=yuv420p")
    run([ffmpeg, "-v", "error", "-y", "-ss", "%.2f" % start, "-t", "%.2f" % dur,
         "-i", video, "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_path], check=True)
    return out_path


def thumbnail(video, out_jpg, ffmpeg, at=4.0):
    try:
        run([ffmpeg, "-v", "error", "-y", "-ss", "%.1f" % at, "-i", video, "-frames:v", "1",
             "-q:v", "2", out_jpg], check=True)
        return out_jpg
    except Exception:
        return None
