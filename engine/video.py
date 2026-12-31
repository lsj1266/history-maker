# -*- coding: utf-8 -*-
"""5단계 — 영상 조립 (1920×1080 역사 다큐).

· 아주 느리고 묵직한 켄번즈 줌·패닝
· v2.3.6 밝은 색보정 (contrast 1.035 · saturation 1.10 · brightness +0.025 · 미세 선명도)
· 0.8초 부드러운 디졸브
· 오프닝 움직이는 영상(Gemini Omni Flash) 클립을 첫 장면에 사용

v2.2.4 — 필터를 파일로 넘기지 않고 명령줄에 직접 넣는다(-filter_complex).
'파일에서 필터 읽기' 옵션은 ffmpeg 8에서 사라져 ffmpeg 8/9 빌드에서
"Unrecognized option" 오류로 죽었다. 인라인 -filter_complex 는
ffmpeg 2.x부터 모든 빌드에 있다. 명령줄이 길어지면 묶음을 절반으로 쪼개 굽고
xfade로 이어 붙여 Windows 8191자 한계에도 걸리지 않는다.

v2.3.6 — '사진만 남고 영상이 없다'는 지적에 따라 세 가지를 바꿨다.
 ① 색보정에서 비네트(가장자리 어둡게)와 채도 감소를 뺐다 — 화면 전체가 어둡고 탁해지던 원인.
 ② 자막·챕터 카드를 얹다가 실패해도 영상을 통째로 잃지 않는다(자막 없이 계속).
 ③ 고급 필터(줌·디졸브)가 어떤 이유로든 실패하면 '기본 렌더'(정지 그림 이어 붙이기)로
    반드시 mp4 를 만든다. 결과는 ffprobe 로 영상·음성 스트림까지 확인한 뒤에만 돌려준다.
"""
import json
import os
import re
import subprocess

from . import subtitle as sub_mod
from .util import (MAX_CMD, cmd_length, ffmpeg_banner, filter_complex_args,
                   find_ffmpeg, probe_duration, run)

FPS = 25
XFADE = 0.8
BATCH = 4          # 한 번에 굽는 컷 수 (메모리 4GB PC에서도 안전)

# v2.3.51 — 1080p 고화질 인코딩 (성재님 "화질이 떨어져" · 1호 파일럿 2.67 Mbps)
#   · libx264 기본 CRF 는 23 ( -crf 를 생략한 결과가 -crf 23 과 바이트까지 같음 — ffmpeg 9 실측).
#     전에는 묶음 crf20 · veryfast(maxrate 6M) → 자막 굽기 crf20 → 병합 crf22 · veryfast(maxrate 5M) 로
#     마지막 병합이 다시 굽는 바람에 718초 1920×1080 본편이 2.67 Mbps(유튜브 1080p 권장 8 Mbps 의 1/3)로 뭉갰다.
#   · 이제 crf 16 · preset fast · maxrate 16M · bufsize 32M — 상세 사진 4.6초 켄번즈 컷 실측 6.6 Mbps(전 2.78).
#     (필터만 2.4초 · 인코딩 포함 veryfast 2.7초 → fast 4.4초 · medium 5.0초 — medium 은 시간이 2배라 fast 로 균형)
#   · 하드 컷(xfade=0 · 건강창고·일상·도시 원리) 병합은 재인코딩 대신 concat 스트림 복사(-c copy)
#     → 세대 손실 0 · 3단계 병합 시간(전 6.7분)이 거의 0 으로 줄어 fast 상향분을 상쇄한다.
ENCODE_CRF = "16"
ENCODE_PRESET = "fast"
ENCODE_MAXRATE = "16M"
ENCODE_BUFSIZE = "32M"
MERGE_CRF = "17"            # 크로스페이드 병합(역사 다큐·교양 등 xfade>0)용
MERGE_PRESET = "fast"
MERGE_MAXRATE = "16M"
MERGE_BUFSIZE = "32M"
BURN_CRF = "16"             # 자막·챕터 카드 굽기
BURN_PRESET = "fast"
SIMPLE_CRF = "16"           # 고급 렌더 실패 시 기본 렌더
SIMPLE_PRESET = "fast"

# v2.3.6 — 밝고 선명한 화면. 비네트(가장자리 어둡게)·채도 감소·음수 밝기는 '어둡고 올드'의 원인이라 뺐다.
#   대신 살짝 밝게(+0.025)·채도 올림(1.10)·미세한 선명도(무료 그림 1024×576 확대 보정).
GRADE = "eq=contrast=1.035:saturation=1.10:brightness=0.025,unsharp=3:3:0.45:3:3:0.0"
# v2.3.23 — 수면 낭독 화면: 조금 어둡고 차분한 밤 톤 + 은은한 비네트(가장자리 완만하게 어둡게)
SLEEP_GRADE = "eq=contrast=0.98:brightness=-0.02:saturation=0.93,vignette=PI/6"
# v2.3.32 — 성재님 "건강영상이니까 영상을밝게만들어": 건강창고 기본 색보정
#   밝기 +0.055 · 채도 1.16 · 대비 1.04 · 미세 선명도 (화사한 자연광 톤)
HEALTH_GRADE = "eq=contrast=1.04:saturation=1.16:brightness=0.055,unsharp=3:3:0.40:3:3:0.0"
# v2.3.34 — 📚 교양·철학 만화 정리 모드: 밝고 깔끔한 2D 웹툰·애니 선화 톤(성재님 스타일 확정)
#   과하게 어둡게 누르지 않고 선명하고 보기 편한 밝기(+0.05) · 채도(1.12) · 따뜻한 워밍(colorbalance) · 미세 선명도
ESSAY_GRADE = ("eq=contrast=1.03:brightness=0.05:saturation=1.12,"
               "colorbalance=rs=0.02:bs=-0.02:rh=0.03:bh=-0.03,"
               "unsharp=3:3:0.35:3:3:0.0")
# v2.3.33 — 첫 화면(0.0초·썸네일 프레임)은 검게 페이드인하지 않고 화사하게 시작한다
#   성재님 "첫화면이 어두워": 첫 장면에만 밝기 +0.08 · 채도 ×1.10 보정을 더한다.
FIRST_FRAME_BOOST = "eq=brightness=0.08:saturation=1.10"
FIRST_FRAME_MIN_LUMA = 120.0      # 첫 장면 사진 최소 평균 휘도 (저조도·역광 제외)
FIRST_FRAME_GOOD_LUMA = 150.0     # 이 이상이면 화사한 자연광 — 더 찾지 않는다
W, H, SW, SH = 1920, 1080, 2048, 1152
# v2.3.88 — 🎞 2K QHD(2560×1440) 출력 — 성재님 「영상이 화질을 최대 고화질로해」 · "2k로해봐"
#   · 가로 2K(2560×1440)는 유튜브가 고선명 VP9 스트림을 주고, 1920×1080 사진을 LANCZOS 로 키워 쓴다.
#   · 비트레이트도 2K 기준으로 올린다(CRF 16 그대로 + maxrate 28M · bufsize 56M).
#   · settings.renderQuality = "2k"|"4k"|"1080p" 로 바꿀 수 있고, 시니어 인생사연은 기본 2K 다.
QUALITY_2K = (2560, 1440)
QUALITY_4K = (3840, 2160)
ENCODE_2K_MAXRATE = "28M"
ENCODE_2K_BUFSIZE = "56M"
ENCODE_4K_MAXRATE = "45M"
ENCODE_4K_BUFSIZE = "90M"


def render_size_for(settings=None, mode="", preset=""):
    """v2.3.88 — 출력 해상도(가로×세로). None 이면 기존 1920×1080.

    · settings.renderQuality(또는 videoQuality): 2k|qhd|1440p → 2560×1440 · 4k|uhd → 3840×2160
      · 1080p|fhd|off|0 → 1920×1080
    · 지정이 없으면 story + senior(현대 인생사연)만 2K(2560×1440), 나머지는 기존 1080p.
    """
    s = settings or {}
    q = str(s.get("renderQuality") or s.get("videoQuality") or "").strip().lower()
    if q in ("2k", "qhd", "1440p", "1440", "2560x1440"):
        return QUALITY_2K
    if q in ("4k", "uhd", "2160p", "2160", "3840x2160"):
        return QUALITY_4K
    if q in ("1080p", "fhd", "1080", "off", "0", "none"):
        return None
    try:
        from . import story as story_mod
        if story_mod.is_story(mode) and story_mod.is_senior(mode, preset):
            return QUALITY_2K
    except Exception:
        pass
    return None


def encode_bitrate_for(w, h):
    """출력 크기에 맞는(maxrate, bufsize) — 1080p 는 기존 값 그대로, 2K·4K 는 더 높게."""
    try:
        area = int(w) * int(h)
    except Exception:
        area = W * H
    if area >= int(QUALITY_4K[0]) * int(QUALITY_4K[1]):
        return ENCODE_4K_MAXRATE, ENCODE_4K_BUFSIZE
    if area > W * H:
        return ENCODE_2K_MAXRATE, ENCODE_2K_BUFSIZE
    return ENCODE_MAXRATE, ENCODE_BUFSIZE


# v2.3.15 — zoompan 떨림 제거: zoompan 에 넣기 전에 입력을 3배(6144×3456)로 업스케일한다.
#   zoompan 의 x/y 는 입력 픽셀 단위 정수로 반올림돼 느린 패닝에서 화면이 한 픽셀씩 튀었다.
#   3배 업스케일이면 한 걸음이 출력의 1/3픽셀이라 서브픽셀처럼 부드럽게 움직이고(실측 흔들림 1/2.6),
#   4배보다 메모리·렌더 시간이 가벼워 4GB CPU PC에서도 안전하다.
ZOOM_UP = 3

_RENDER_MODE = {"mode": ""}
RENDER_MODE_LABEL = {"kenburns": "고급 렌더(떨림 없는 켄번즈 줌·크로스디졸브)",
                     "simple": "기본 렌더(정지 그림 이어 붙이기)"}


def last_render_mode():
    """방금(똑는 지금) 본편을 만든 방식 — kenburns | simple | 빈 문자열."""
    return str(_RENDER_MODE.get("mode") or "")


def render_mode_label(mode=None):
    return RENDER_MODE_LABEL.get(mode or last_render_mode(), "")


def _set_render_mode(mode):
    _RENDER_MODE["mode"] = str(mode or "")


def camera_kind(cam, i=0):
    """v2.3.8 — 장면에 정해 둔 카메라(camera) 이름 → _motion 종류 번호(0~8).

    scenemap.py 가 대사 성격으로 정한다 — 문서·유물=옆으로 훑기, 장소=느린 패닝,
    인물=줌인, 군중·전투=줌아웃. 정해진 값이 없으면 예전처럼 순서대로 돌아가며 쓴다.
    v2.3.23 — "breathe": 수면 낭독용 아주 느린 숨쉬기 같은 줌.
    """
    name = str(cam or "").strip().lower()
    kinds = {"zoom_in": 0, "zoom_out": 1, "pan_right": 2, "pan_left": 3,
             "drift_left": 4, "diagonal": 5, "pan_down": 6, "pan_up": 7, "breathe": 8}
    if name in kinds:
        return kinds[name]
    try:
        return int(i) % 8
    except Exception:
        return 0


def _motion(i, n_frames, cam=None):
    """아주 느린 카메라 움직임 — 8가지(줌인/줌아웃·좌우/상하/대각 패닝).

    v2.3.4 — 정지화면이 단조롭게 느껴진다는 지적에 따라 ① 움직임 종류를 5→8가지로,
    ② 줌 양을 장면마다 4.5~8%로 달리하고, ③ 처음과 끝이 부드럽게 붙는 곡선(smoothstep)으로
    움직인다. 지수 함수 없이 곱셈만 써서 구형 ffmpeg 빌드에서도 안전하다.
    v2.3.8 — cam(장면 성격)이 있으면 그 움직임을 쓴다.
    """
    f = max(2, n_frames - 1)
    p = "on/%d" % f
    e = "%s*%s*(3-2*%s)" % (p, p, p)      # smoothstep — 시작·끝이 천천히
    d = (0.045, 0.065, 0.070, 0.075, 0.050, 0.080, 0.055, 0.072)[i % 8]
    cx = "iw/2-(iw/zoom/2)"
    cy = "ih/2-(ih/zoom/2)"
    kind = camera_kind(cam, i)
    if kind == 0:                             # 천천히 줌인 (가운데)
        z, x, y = "1+%.3f*%s" % (d, e), cx, cy
    elif kind == 1:                           # 천천히 줌아웃 (가운데)
        z, x, y = "%.3f-%.3f*%s" % (1 + d, d, e), cx, cy
    elif kind == 2:                           # 줌인 + 왼쪽→오른쪽
        z, x, y = "1+%.3f*%s" % (d, e), "(iw-iw/zoom)*%s" % e, cy
    elif kind == 3:                           # 줌인 + 오른쪽→왼쪽
        z, x, y = "1+%.3f*%s" % (d, e), "(iw-iw/zoom)*(1-%s)" % e, cy
    elif kind == 4:                           # 줌아웃 + 오른쪽→왼쪽
        z, x, y = "%.3f-%.3f*%s" % (1 + d, d, e), "(iw-iw/zoom)*(1-%s)" % e, cy
    elif kind == 5:                           # 줌인 + 대각선(좌상→우하)
        z, x, y = "1+%.3f*%s" % (d, e), "(iw-iw/zoom)*%s" % e, "(ih-ih/zoom)*%s" % e
    elif kind == 6:                           # 줌아웃 + 위→아래
        z, x, y = "%.3f-%.3f*%s" % (1 + d, d, e), cx, "(ih-ih/zoom)*%s" % e
    else:                                     # 줌인 + 아래→위
        z, x, y = "1+%.3f*%s" % (d, e), cx, "(ih-ih/zoom)*(1-%s)" % e
    if kind == 8:                             # 숨쉬기 — 아주 느린 사인파 줌(수면 낭독)
        period = max(120.0, float(FPS) * 14.0)     # 14초에 한 번 숨 쉬듯
        z = "1.035+0.02*sin(2*PI*on/%.0f)" % period
        x, y = cx, cy
    return z, x, y


def _image_filter(k, frames, dur, w, h, sw, sh, grade, motion=True, sweep=0.0, cam=None,
                  out_label=None):
    """sweep(초) > 0 이면 그 시간 동안 흑백에서 색이 살아난다 — 옛 사진 '컬러 복원' 연출.

    v2.3.8 — cam 이 있으면 그 장면 성격에 맞는 카메라 움직임을 쓴다(scenemap.camera_for).
    out_label — v2.3.21 기본은 v{k}. 움직임 클립 뒤로 이어받는 정지 그림 꼬리는 다른 라벨을 준다.
    """
    lab = out_label or ("v%d" % k)
    if not motion:
        # 스틱맨처럼 글씨·선이 중요한 그림은 확대·이동 없이 1:1로 굽는다(재표본 blur 0)
        return ("[%d:v]scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,"
                "crop=%d:%d,setsar=1,fps=%d,%s,trim=duration=%.3f,setpts=PTS-STARTPTS,"
                "format=yuv420p[%s]" % (k, w, h, w, h, FPS, grade, dur, lab))
    z, x, y = _motion(k, frames, cam)
    rev = ""
    try:
        sw_sec = float(sweep or 0)
    except Exception:
        sw_sec = 0.0
    if sw_sec > 0.05:
        rev = ",eq=saturation='min(1,t/%.2f)':eval=frame" % sw_sec
    up = int(ZOOM_UP) if int(ZOOM_UP or 1) > 1 else 1
    # v2.3.88 — 2K 출력은 zoompan 입력을 2배(5460×3072)로 둔다 — 1080p 의 3배(6144×3456)보다 오히려 가볍고
    #   반올림 보정은 출력 픽셀의 0.47 px 단위라 느린 패닝이 여전히 부드럽다(메모리 폭주 방지).
    if int(w) >= 2560 and up > 2:
        up = 2
    sw2, sh2 = int(sw) * up, int(sh) * up
    return ("[%d:v]scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,"
            "crop=%d:%d,setsar=1,"
            "zoompan=z='%s':x='%s':y='%s':d=%d:s=%dx%d:fps=%d,"
            "%s%s,trim=duration=%.3f,setpts=PTS-STARTPTS,format=yuv420p[%s]"
            % (k, sw2, sh2, sw2, sh2, z, x, y, frames, w, h, FPS, grade, rev, dur, lab))


def _video_tail(dur):
    """v2.3.21 — 짧은 움직임 클립이 장면 길이보다 짧아도 처음부터 다시 반복하지 않게.

    클립이 끝난 뒤에는 마지막 프레임을 그대로 붙여(clone) 장면 길이까지 채운다.
    tpad 는 ffmpeg 2.x부터 있는 필터라 구·신 빌드 모두에서 동작한다.
    stop_duration 에 장면 길이보다 1초 더 넉넉히 주고 뒤의 trim 이 정확히 장면 길이로 자른다.
    """
    try:
        d = max(0.0, float(dur))
    except Exception:
        d = 0.0
    return "tpad=stop_mode=clone:stop_duration=%.3f," % (d + 1.0)


def _video_filter(k, dur, w, h, sw, sh, grade, out_label=None, speed=1.0):
    """v2.3.39 — speed<1 이면 짧은 클립을 천천히 재생해 컷 길이에 맞춘다(setpts=PTS/speed).

    speed=1.0 이면 예전과 문자열이 똑같다. trim 뒤에 tpad 로 끝을 채우므로 검은 화면이 생기지 않는다.
    """
    lab = out_label or ("v%d" % k)
    sp = ""
    try:
        s = float(speed if speed is not None else 1.0)
    except Exception:
        s = 1.0
    if 0.5 < s < 0.999:
        sp = "setpts=PTS/%.4f," % s
    return ("[%d:v]scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,"
            "crop=%d:%d,setsar=1,fps=%d,%s,%s%strim=duration=%.3f,setpts=PTS-STARTPTS,"
            "scale=%d:%d,format=yuv420p[%s]"
            % (k, sw, sh, sw, sh, FPS, grade, sp, _video_tail(dur), dur, w, h, lab))


def _tail_crossfade(clip_dur, scene_dur, extra=0.08, xfade=None):
    """v2.3.21 — 짧은 동영상 클립 뒤를 정지 그림 슬로우 줌으로 부드럽게 이어받는 길이들.

    클립은 장면 길이만큼 딱 한 번만 재생한다(반복 없음). 클립이 끝나기 전 마지막 vx초 동안
    그 장면의 원본 정지 그림(느린 줌)으로 크로스디졸브해, 뚝 멈추지 않고 자연스럽게 이어진다.
    → (클립부 길이, 정지그림 꼬리 길이, 디졸브 시간, 디졸브 시작점). 이어받을 것이 없으면 None.
    v2.3.44 — xfade=0(하드 컷)이면 클립 뒤 정지 그림 크로스페이드도 쓰지 않는다(None).
    """
    try:
        cd = float(clip_dur)
        D = float(scene_dur)
        xf = float(XFADE if xfade is None else xfade)
    except Exception:
        return None
    if xf <= 0.0:
        return None
    if cd <= 0.2 or D - cd <= 0.15:
        return None
    clen = cd + float(extra)              # 프레임 반올림 여유 — 디졸브가 모자라지 않게
    gap = D - cd
    vx = min(xf, gap, max(0.05, cd * 0.4))
    if vx < 0.05:
        return None
    rem = D - clen + vx                   # 정지 그림이 이어받는 길이
    if rem <= vx + 0.05:
        return None
    return round(clen, 3), round(rem, 3), round(vx, 3), round(max(0.0, clen - vx), 3)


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
    """장면 n개를 잇는 필터 사슬.

    v2.3.44 — xfade=0(하드 컷)이면 크로스페이드 없이 concat 으로 바로 이어 붙인다.
    크로스페이드 중 두 장면의 배지·글자가 반투명하게 겹치던 문제(건강창고)를 없앤다.
    """
    lines = []
    last = "v%d" % start_label
    try:
        xf = float(xfade)
    except Exception:
        xf = XFADE
    total_d = float(sum(durations or []))
    if n <= 1:
        return lines, last, total_d
    if xf <= 0.0:
        labels = ["v%d" % (start_label + i) for i in range(n)]
        out = "x%d" % (n - 1)
        lines.append("%sconcat=n=%d:v=1:a=0[%s];"
                     % ("".join("[%s]" % lb for lb in labels), n, out))
        return lines, out, total_d
    cum = 0.0
    for i in range(1, n):
        cum += durations[i - 1]
        off = cum - xf * i
        out = "x%d" % i
        lines.append("[%s][v%d]xfade=transition=fade:duration=%.2f:offset=%.3f[%s];"
                     % (last, i, xf, max(0.0, off), out))
        last = out
    total = sum(durations) - xf * (n - 1)
    return lines, last, total


# ---------------------------------------------------------------- 필터 그래프 (인라인)
def _input_slots(inputs, idxs, stills=None):
    """장면별 ffmpeg 입력 번호 — (장면 번호, 본 입력 번호, 꼬리 정지그림 번호 또는 None).

    v2.3.21 — 짧은 동영상 장면에는 이어받을 정지 그림 입력이 본 입력 바로 뒤에 하나 더 붙는다.
    _input_args 와 _scene_graph 가 같은 순서를 쓰도록 한 곳에서 계산한다.
    """
    stills = stills or {}
    slots = []
    idx = 0
    for gi in idxs:
        main_i = idx
        idx += 1
        extra_i = None
        if inputs[gi][0] == "video" and stills.get(gi):
            extra_i = idx
            idx += 1
        slots.append((gi, main_i, extra_i))
    return slots


def _scene_graph(inputs, durs, idxs, w=W, h=H, sw=SW, sh=SH, grade=GRADE, motion=True,
                 sweeps=None, cams=None, stills=None, clip_durs=None, first_boost=False,
                 clip_speeds=None, xfade=XFADE, tail_xfade=None):
    """묶음 하나의 필터 그래프 문자열(한 줄) + 마지막 라벨 + 길이.

    sweeps: {전체 장면 번호: 흑백→컬러 살아나는 시간(초)} — v2.3.7 옛 사진 복원 연출.
    cams  : {전체 장면 번호: 카메라 움직임 이름} — v2.3.8 대사에 맞춘 카메라.
    stills / clip_durs — v2.3.21: 짧은 동영상 클립이 끝나면(stills[장면]=정지그림)으로
        클립 끝 무렵 디졸브해 정지 그림 슬로우 줌이 이어받는다. 반복 재생은 하지 않는다.
    first_boost — v2.3.33: 첫 장면(gi==0)에 밝기·채도 보정을 더한다(첫 화면 밝게).
    tail_xfade — v2.3.65: {장면 번호: 디졸브 초}. 컷 전환이 하드 컷(xfade=0)이어도
        클립→정지 그림 꼬리만은 이 값으로 부드럽게 잇는다(clip_tail 옵트인 컷).
    """
    sweeps = sweeps or {}
    cams = cams or {}
    clip_durs = clip_durs or {}
    clip_speeds = clip_speeds or {}
    tail_xfade = tail_xfade or {}
    parts = []
    for k, (gi, main_i, extra_i) in enumerate(_input_slots(inputs, idxs, stills)):
        D = durs[gi]
        g = grade
        if first_boost and gi == 0:
            g = (str(grade or "").strip() + "," + FIRST_FRAME_BOOST).strip(",")
        if inputs[gi][0] == "video":
            mix = None
            cd = clip_durs.get(gi)
            spd = float(clip_speeds.get(gi) or 1.0)
            if extra_i is not None and cd:
                mix = _tail_crossfade(cd, D, xfade=tail_xfade.get(gi, xfade))
            if mix:
                clen, rem, vx, off = mix
                parts.append(_video_filter(main_i, clen, w, h, sw, sh, g,
                                           out_label="c%d" % k, speed=spd) + ";")
                frames = max(2, int(round(rem * FPS)))
                parts.append(_image_filter(extra_i, frames, rem, w, h, sw, sh, g, motion,
                                           sweep=sweeps.get(gi, 0.0), cam=cams.get(gi),
                                           out_label="s%d" % k) + ";")
                parts.append("[c%d][s%d]xfade=transition=fade:duration=%.3f:offset=%.3f[v%d];"
                             % (k, k, vx, off, k))
            else:
                parts.append(_video_filter(main_i, D, w, h, sw, sh, g,
                                           out_label="v%d" % k, speed=spd) + ";")
        else:
            frames = max(2, int(round(D * FPS)))
            parts.append(_image_filter(main_i, frames, D, w, h, sw, sh, g, motion,
                                       sweep=sweeps.get(gi, 0.0), cam=cams.get(gi),
                                       out_label="v%d" % k) + ";")
    chain, last, total = _xfade_chain(len(idxs), [durs[i] for i in idxs], xfade=xfade)
    text = "".join(parts + chain).rstrip(";")
    return text, last, total


def _merge_graph(files, bdurs, xfade=XFADE):
    """이미 구운 mp4들을 디졸브로 잇는 그래프 + 마지막 라벨 + 길이."""
    parts = []
    for k, _f in enumerate(files):
        parts.append("[%d:v]setsar=1,format=yuv420p,fps=%d,trim=duration=%.3f,"
                     "setpts=PTS-STARTPTS[v%d];" % (k, FPS, bdurs[k], k))
    chain, last, total = _xfade_chain(len(files), bdurs, xfade=xfade)
    return "".join(parts + chain).rstrip(";"), last, total


def _input_args(inputs, idxs, stills=None):
    """v2.3.21 — 동영상 클립에 -stream_loop -1 을 주지 않는다.

    전에는 짧은 움직임 클립(5초)·오프닝 클립(7초)을 장면 길이(12~20초)만큼 처음부터 끝까지
    여러 번 반복 재생해 같은 동작이 2~3번씩 보였다. 이제 클립은 한 번만 재생하고,
    stills[장면]이 있으면 그 정지 그림을 슬로우 줌 꼬리 입력으로 바로 뒤에 붙인다.
    """
    stills = stills or {}
    a = []
    for gi, _main_i, extra_i in _input_slots(inputs, idxs, stills):
        kind, rel = inputs[gi]
        if kind == "video":
            a += ["-i", rel]
        else:
            a += ["-loop", "1", "-framerate", str(FPS), "-i", rel]
        if extra_i is not None:
            a += ["-loop", "1", "-framerate", str(FPS), "-i", stills[gi]]
    return a


def _encode_cmd(ffmpeg, inputs, idxs, text, last, total, out,
                crf=ENCODE_CRF, maxrate=ENCODE_MAXRATE, bufsize=ENCODE_BUFSIZE,
                threads="2", stills=None, preset=ENCODE_PRESET):
    return ([ffmpeg, "-v", "error", "-y"] + _input_args(inputs, idxs, stills)
            + filter_complex_args(ffmpeg, text)
            + ["-map", "[%s]" % last, "-t", "%.3f" % total, "-r", str(FPS),
               "-c:v", "libx264", "-preset", str(preset), "-crf", str(crf),
               "-maxrate", maxrate, "-bufsize", bufsize,
               "-pix_fmt", "yuv420p", "-threads", str(threads),
               "-progress", "pipe:1", "-nostats", out])


def _merge_cmd(ffmpeg, files, text, last, total, out,
               crf=MERGE_CRF, maxrate=MERGE_MAXRATE, bufsize=MERGE_BUFSIZE,
               preset=MERGE_PRESET):
    cmd = [ffmpeg, "-v", "error", "-y"]
    for f in files:
        cmd += ["-i", f]
    cmd += filter_complex_args(ffmpeg, text)
    cmd += ["-map", "[%s]" % last, "-t", "%.3f" % total, "-r", str(FPS),
            "-c:v", "libx264", "-preset", str(preset), "-crf", str(crf),
            "-maxrate", maxrate, "-bufsize", bufsize,
            "-pix_fmt", "yuv420p", "-progress", "pipe:1", "-nostats", out]
    return cmd


def _run_ffmpeg(cmd, cwd, total, log, progress, should_stop, base_pct, span_pct, ffmpeg=None):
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
            try:
                p.stdout.close()
            except Exception:
                pass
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
    try:
        p.stdout.close()
    except Exception:
        pass
    if p.returncode != 0:
        raise RuntimeError("ffmpeg 렌더 실패 (code %s)\n영상 엔진: %s\n%s"
                           % (p.returncode,
                              (ffmpeg_banner(ffmpeg) if ffmpeg else "") or "(버전 확인 실패)",
                              "\n".join(err[-25:])[-1200:]))


def _split2(idxs):
    mid = len(idxs) // 2
    return idxs[:mid], idxs[mid:]


def _encode_group(ffmpeg, ffprobe, work, inputs, durs, idxs, tag, log, progress,
                  should_stop, base_pct, span_pct,
                  crf=ENCODE_CRF, maxrate=ENCODE_MAXRATE, bufsize=ENCODE_BUFSIZE, depth=0,
                  w=W, h=H, sw=SW, sh=SH, grade=GRADE, motion=True, sweeps=None, cams=None,
                  stills=None, clip_durs=None, first_boost=False, clip_speeds=None,
                  xfade=XFADE, tail_xfade=None):
    """장면 묶음 하나를 mp4로 굽는다.

    · 필터는 인라인 -filter_complex (모든 ffmpeg 빌드에 있음)
    · 명령줄이 MAX_CMD를 넘으면 절반으로 쪼개 굽고 디졸브로 합친다
      → 장면이 몇 개든 Windows 명령줄 길이 한계에 걸리지 않는다.
    · 그래도 ffmpeg가 실패하면 더 작게 나눠 한 번 더 시도한다(구빌드·특수 빌드 대비).
    · cams(장면별 카메라)는 v2.3.8 — 쪼개 굽을 때도 그대로 넘긴다.
    · stills/clip_durs(v2.3.21) — 짧은 움직임 클립 뒤를 정지 그림 슬로우 줌으로 부드럽게 잇는다.
    """
    out = tag + ".mp4"
    text, last, total = _scene_graph(inputs, durs, idxs, w=w, h=h, sw=sw, sh=sh,
                                     grade=grade, motion=motion, sweeps=sweeps, cams=cams,
                                     stills=stills, clip_durs=clip_durs, first_boost=first_boost,
                                     clip_speeds=clip_speeds, xfade=xfade, tail_xfade=tail_xfade)
    cmd = _encode_cmd(ffmpeg, inputs, idxs, text, last, total, out,
                      crf=crf, maxrate=maxrate, bufsize=bufsize, stills=stills)
    if len(idxs) > 1 and cmd_length(cmd) > MAX_CMD:
        log("명령줄이 길어 묶음을 나눠 굽습니다 (%d컷, %d자 → 2묶음)"
            % (len(idxs), cmd_length(cmd)))
        return _encode_split(ffmpeg, ffprobe, work, inputs, durs, idxs, tag, log, progress,
                             should_stop, base_pct, span_pct, crf, maxrate, bufsize, depth,
                             w=w, h=h, sw=sw, sh=sh, grade=grade, motion=motion,
                             sweeps=sweeps, cams=cams, stills=stills, clip_durs=clip_durs,
                             first_boost=first_boost, clip_speeds=clip_speeds, xfade=xfade,
                             tail_xfade=tail_xfade)
    try:
        _run_ffmpeg(cmd, work, total, log, progress, should_stop, base_pct, span_pct, ffmpeg)
        return out
    except RuntimeError as ex:
        if len(idxs) <= 1 or depth >= 2:
            raise
        log("묶음 렌더 실패 — 더 작게 나눠 다시 시도합니다: %s" % str(ex)[:200])
        return _encode_split(ffmpeg, ffprobe, work, inputs, durs, idxs, tag, log, progress,
                             should_stop, base_pct, span_pct, crf, maxrate, bufsize, depth,
                             w=w, h=h, sw=sw, sh=sh, grade=grade, motion=motion,
                             sweeps=sweeps, cams=cams, stills=stills, clip_durs=clip_durs,
                             first_boost=first_boost, clip_speeds=clip_speeds, xfade=xfade,
                             tail_xfade=tail_xfade)


def _encode_split(ffmpeg, ffprobe, work, inputs, durs, idxs, tag, log, progress,
                  should_stop, base_pct, span_pct, crf, maxrate, bufsize, depth=0,
                  w=W, h=H, sw=SW, sh=SH, grade=GRADE, motion=True, sweeps=None, cams=None,
                  stills=None, clip_durs=None, first_boost=False, clip_speeds=None,
                  xfade=XFADE, tail_xfade=None):
    a, b = _split2(idxs)
    fa = _encode_group(ffmpeg, ffprobe, work, inputs, durs, a, tag + "a", log, progress,
                       should_stop, base_pct, span_pct, crf, maxrate, bufsize, depth + 1,
                       w=w, h=h, sw=sw, sh=sh, grade=grade, motion=motion,
                       sweeps=sweeps, cams=cams, stills=stills, clip_durs=clip_durs,
                       first_boost=first_boost, clip_speeds=clip_speeds, xfade=xfade,
                       tail_xfade=tail_xfade)
    fb = _encode_group(ffmpeg, ffprobe, work, inputs, durs, b, tag + "b", log, progress,
                       should_stop, base_pct, span_pct, crf, maxrate, bufsize, depth + 1,
                       w=w, h=h, sw=sw, sh=sh, grade=grade, motion=motion,
                       sweeps=sweeps, cams=cams, stills=stills, clip_durs=clip_durs,
                       first_boost=first_boost, clip_speeds=clip_speeds, xfade=xfade,
                       tail_xfade=tail_xfade)
    return _xfade_merge(ffmpeg, ffprobe, work, [fa, fb], tag + ".mp4", log, progress,
                        should_stop, base_pct, span_pct * 0.2, crf=crf, maxrate=maxrate,
                        bufsize=bufsize, xfade=xfade)


def _concat_copy(ffmpeg, work, files, out, log=print):
    """v2.3.51 — 하드 컷(xfade=0) 병합: 재인코딩 없이 스트림 복사로 이어 붙인다.

    묶음 mp4 들은 같은 인코더 설정(crf·preset·maxrate)으로 구워 SPS·PPS 가 같으므로
    concat demuxer + `-c copy` 가 안전하다(자막 굽기 burn_cues 도 같은 방식으로 이어 붙인다).
    → 화질 세대 손실 0 · 병합 시간 거의 0 (전에는 3단계 병합마다 crf22 로 다시 구웠다).
    """
    name = re.sub(r"[^0-9A-Za-z_]+", "_", os.path.splitext(os.path.basename(str(out)))[0])
    lst = "merge_list_%s.txt" % name
    with open(os.path.join(work, lst), "w", encoding="utf-8") as f:
        for fn in files:
            f.write("file '%s'\n" % os.path.basename(str(fn)))
    if log:
        log("영상 병합(무손실 복사) %d묶음 → %s" % (len(files), out))
    run([ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
         "-c", "copy", "-movflags", "+faststart", out],
        cwd=work, check=True, banner=ffmpeg_banner(ffmpeg))
    return out


def _xfade_merge(ffmpeg, ffprobe, work, files, out, log, progress, should_stop,
                 base_pct=85.0, span_pct=5.0, crf=MERGE_CRF, maxrate=MERGE_MAXRATE,
                 bufsize=MERGE_BUFSIZE, xfade=XFADE):
    """구운 mp4들을 디졸브로 이어 붙인다(묶음 병합·쪼갠 묶음 재결합 공용).

    v2.3.44 — xfade=0 이면 크로스페이드 없이 concat 으로 이어 붙인다(하드 컷).
    v2.3.51 — xfade=0 이면 재인코딩 없이 스트림 복사(_concat_copy)로 이어 붙인다.
    """
    try:
        xf = float(xfade)
    except Exception:
        xf = XFADE
    if xf <= 0.0:
        _concat_copy(ffmpeg, work, files, out, log=log)
        if progress:
            progress(base_pct + span_pct, "영상 병합 완료")
        return out
    bdurs = [_dur(os.path.join(work, f), ffprobe) for f in files]
    text, last, total = _merge_graph(files, bdurs, xfade=xf)
    cmd = _merge_cmd(ffmpeg, files, text, last, total, out,
                     crf=crf, maxrate=maxrate, bufsize=bufsize)
    _run_ffmpeg(cmd, work, total, log, progress, should_stop, base_pct, span_pct, ffmpeg)
    return out


BURN_CHUNK = 8            # 한 구간에 얹는 자막 수(입력이 많으면 메모리가 넘친다 — 실측)


# ---------------------------------------------------------------- 결과 검증 (v2.3.6)
def check_video(path, ffprobe="ffprobe", need_audio=None, min_bytes=1024):
    """mp4 가 실제로 쓸 수 있는 파일인가 — (ok, 정보 dict). 영상 스트림이 없으면 실패.

    '파일은 있는데 재생이 안 되거나 음성만·영상만 있는' 경우를 성공으로 처리하지 않기 위해
    ffprobe 로 스트림을 직접 본다.
    """
    info = {"path": path or "", "size": 0, "video": 0, "audio": 0,
            "duration": 0.0, "width": 0, "height": 0, "reason": ""}
    if not path or not os.path.isfile(path):
        info["reason"] = "파일이 없습니다"
        return False, info
    try:
        info["size"] = os.path.getsize(path)
    except OSError:
        info["size"] = 0
    if info["size"] < int(min_bytes):
        info["reason"] = "파일이 너무 작습니다(%d바이트)" % info["size"]
        return False, info
    try:
        p = subprocess.run([ffprobe or "ffprobe", "-v", "error", "-print_format", "json",
                            "-show_format", "-show_streams", path],
                           capture_output=True, text=True, timeout=120,
                           encoding="utf-8", errors="replace")
        data = json.loads(p.stdout or "{}")
    except Exception as ex:
        info["reason"] = "검사(ffprobe) 실패: %s" % str(ex)[:120]
        return False, info
    streams = data.get("streams") or []
    for s in streams:
        if s.get("codec_type") == "video":
            info["video"] += 1
            info["width"] = int(s.get("width") or 0)
            info["height"] = int(s.get("height") or 0)
        elif s.get("codec_type") == "audio":
            info["audio"] += 1
    try:
        info["duration"] = round(float((data.get("format") or {}).get("duration") or 0.0), 3)
    except Exception:
        info["duration"] = 0.0
    if need_audio is None:
        need_audio = True
    if info["video"] < 1:
        info["reason"] = "영상 스트림이 없습니다"
        return False, info
    if need_audio and info["audio"] < 1:
        info["reason"] = "음성 스트림이 없습니다"
        return False, info
    if info["duration"] <= 0.2:
        info["reason"] = "재생 길이가 0초입니다"
        return False, info
    return True, info


def _mux_audio(ffmpeg, work, merged, audio_wav, final, log=print, banner="", ffprobe="ffprobe"):
    """영상 + 내레이션/BGM 합치기. 실패하면 한 번 다시(재인코딩) 시도한다."""
    adur = 0.0
    try:
        adur = _dur(os.path.abspath(audio_wav), ffprobe or "ffprobe")
    except Exception:
        adur = 0.0
    fade_st = max(0.0, adur - 2.0) if adur else 0.0
    af = ("afade=t=out:st=%.2f:d=2" % fade_st) if fade_st > 0 else "anull"
    # v2.3.57 — 🔊 유튜브 표준 음량(-14 LUFS) loudnorm 안전 래퍼
    # v2.3.62 — 🧼 잡음 제거(highpass 70 · lowpass 14000 · afftdn) + loudnorm + alimiter
    #   · ffmpeg 가 이 체인을 못 받으면 기존 체인(afade/anull)으로 한 번 더 시도한다.
    af_norm = af
    try:
        from . import audio_norm as _an_mod
        af_norm = _an_mod.final_af(af)
    except Exception:
        af_norm = af
    cmd = [ffmpeg, "-v", "error", "-y", "-i", merged, "-i", audio_wav,
           "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
           "-af", af_norm, "-movflags", "+faststart", final]
    try:
        run(cmd, cwd=work, check=True, banner=banner)
        try:
            from . import audio_norm as _an_mod
            if isinstance(getattr(_an_mod, "LAST", None), dict):
                _an_mod.LAST.update({"applied": bool(af_norm != af or af_norm == "anull"),
                                     "fallback": False, "filter": af_norm,
                                     "targetLufs": _an_mod.TARGET_LUFS})
        except Exception:
            pass
    except Exception:
        if af_norm == af:
            raise
        cmd[cmd.index("-af") + 1] = af
        run(cmd, cwd=work, check=True, banner=banner)
        try:
            from . import audio_norm as _an_mod
            if isinstance(getattr(_an_mod, "LAST", None), dict):
                _an_mod.LAST.update({"applied": False, "fallback": True, "filter": af,
                                     "targetLufs": _an_mod.TARGET_LUFS})
        except Exception:
            pass
        if log:
            log("음량 정규화(-14 LUFS)를 적용하지 못해 기존 음량으로 합쳤습니다")
    return final



def _cue_kinds(rows):
    """얹는 것의 정체 — 자막(하단 글)과 챕터 카드(작은 PNG)를 나눈다 (v2.3.11)."""
    subs, cards = [], []
    for c in rows or []:
        if c.get("x") is not None or c.get("y") is not None:
            cards.append(c)
        else:
            subs.append(c)
    return subs, cards


def _burn_log(rows, done=None):
    """'하단 자막 2줄'처럼 카드까지 자막으로 부르던 로그를 정확하게 (v2.3.11).

    제작로그에 '하단 자막 2줄을 영상에 태웁니다'가 찍혔는데 실제로는 챕터 카드였고,
    검수보고에는 subsOn:false 로 적혔다 — 로그만 보고 자막이 빠졌다고 오해하게 만들었다.
    """
    subs, cards = _cue_kinds(rows)
    bits = []
    if subs:
        bits.append("하단 자막 %d줄" % len(subs))
    if cards:
        bits.append("챕터 카드 %d장" % len(cards))
    what = " + ".join(bits) or "화면 자막 0개"
    if done is None:
        return "%s을 영상에 얹습니다" % what
    return "%s을 영상에 얹었습니다 (구간 %d개)" % (what, int(done))


def _cue_chunks(rows, size=BURN_CHUNK):
    """v2.3.30 — 자막·워터마크 cue 를 묶음 경계에서 잘리지 않게 나눈다.

    전에는 앞에서부터 8개씩 잘라, 워터마크처럼 여러 자막 위에 길게 걸친 cue 가
    묶음 경계에서 닫혀 버려 컷 중간에 사라졌다(다중 컷으로 자막이 많아지며 드러남).
    이제 '지금 묶음의 모든 cue 가 끝난 뒤에 시작하는 cue' 에서만 자른다.
    """
    rows = list(rows or [])
    chunks = []
    i, n = 0, len(rows)
    size = max(1, int(size or BURN_CHUNK))
    while i < n:
        j = min(n, i + size)
        max_end = max(float(r.get("end") or 0.0) for r in rows[i:j])
        while j < n and float(rows[j].get("start") or 0.0) < max_end - 0.001:
            j += 1
            max_end = max(max_end, max(float(r.get("end") or 0.0) for r in rows[i:j]))
        chunks.append(rows[i:j])
        i = j
    return chunks


def burn_cues(ffmpeg, work, src, cues, out, log=print, crf=BURN_CRF, fps=FPS, ffprobe=None,
              w=W, h=H, preset=BURN_PRESET):
    """이미 구운 영상 위에 하단 자막·챕터 카드 PNG 를 시간대별로 얹는다.

    자막을 장면 필터그래프 안에서 섞으면 디졸브(xfade) 뒤가 검게 죽어서(2026-12 실제 확인)
    묶음을 다 구운 뒤 한 번만 얹는다.

    v2.3.1 — 자막 PNG 를 20장 가까이 한 번에 입력하면 ffmpeg 가
    'Cannot allocate memory' 로 죽었다(4GB PC·이 환경에서 실측). 그래서 영상을 자막 묶음
    경계에서 잘라 **구간마다 따로 얹고 이어 붙인다**(프레임은 한 번만 인코딩되어 느려지지 않는다).
    """
    rows = [c for c in (cues or []) if c.get("png") and os.path.isfile(c["png"])]
    if not rows:
        return src
    rows = sorted(rows, key=lambda c: float(c.get("start") or 0.0))
    total = _dur(src if os.path.isabs(src) else os.path.join(work, src), ffprobe) if ffprobe else 0.0
    chunks = _cue_chunks(rows)
    if len(chunks) == 1 or total <= 0:
        _burn_rows(ffmpeg, work, src, rows, out, crf=crf, fps=fps, w=w, h=h, offset=0.0,
                   dur=(total or None), ffprobe=ffprobe, preset=preset)
        log(_burn_log(rows))
        return out
    parts, starts = [], []
    prev_end = 0.0
    for k, chunk in enumerate(chunks):
        st = 0.0 if k == 0 else max(0.0, prev_end)
        en = total if k == len(chunks) - 1 else max(0.0, max(float(r.get("end") or 0.0) for r in chunk))
        prev_end = en
        if en - st < 0.05:
            continue
        name = "burn_%02d.mp4" % (k + 1)
        _burn_rows(ffmpeg, work, src, chunk, name, crf=crf, fps=fps, w=w, h=h,
                   offset=st, ss=st, dur=en - st, ffprobe=ffprobe, preset=preset)
        parts.append(name)
        starts.append(st)
        log(_burn_log(chunk) + " (%.0f~%.0f초)" % (st, en))
    lst = os.path.join(work, "burn_list.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for name in parts:
            f.write("file '%s'\n" % name)
    run([ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "burn_list.txt",
         "-c", "copy", "-movflags", "+faststart", out],
        cwd=work, check=True, banner=ffmpeg_banner(ffmpeg))
    log(_burn_log(rows, done=len(parts)))
    return out


def _overlay_graph(rows, w=W, h=H, offset=0.0, fps=FPS):
    """자막·챕터카드·콜아웃 PNG 묶음 → ffmpeg 필터 그래프 문자열 (순수 함수 — 시험용).

    v2.3.4 — 챕터 자막은 cue 에 "fade"(초)가 있으면 살짝 나타났다 사라진다.
    PNG 는 반복 재생되는 입력이라 fade 의 st 는 그 입력의 0초부터 센다.
    v2.3.66 — cue 에 slide_x/slide_y(px)·anim_dur(초)가 있으면 그 문장이 시작되는 순간부터
    ease-out 으로 슬라이드 인(offset → 0) · fade_out 이 있으면 퇴장도 따로 페이드.
    (slide 키가 없으면 예전과 문자열이 똑같다 — 기존 자막·챕터 카드 회귀 0)
    """
    parts, cur = [], "[0:v]"

    def _sec(x):
        t = ("%.2f" % max(0.0, float(x))).rstrip("0").rstrip(".")
        return t or "0"

    for k, c in enumerate(rows, 1):
        if c.get("x") is not None or c.get("y") is not None:
            # 카드(작은 PNG) — 화면 좌표에 그대로 얹는다(메모리·속도 절약)
            chain = "[%d:v]setsar=1,format=yuva420p" % k
            ox = int(c.get("x") or 0)
            oy = int(c.get("y") or 0)
        else:
            chain = "[%d:v]scale=%d:%d,setsar=1,format=yuva420p" % (k, w, h)
            ox = oy = 0
        st_l = max(0.0, float(c.get("start") or 0.0) - offset)
        en_l = max(0.0, float(c.get("end") or 0.0) - offset)
        dur = max(0.1, en_l - st_l)
        try:
            fd = float(c.get("fade") or 0.0)
        except Exception:
            fd = 0.0
        try:
            fdo = float(c.get("fade_out")) if c.get("fade_out") is not None else fd
        except Exception:
            fdo = fd
        if fd > 0:
            fd = min(fd, dur / 2.0)
            # v2.3.30 — 페이드 시각은 이 cue 가 실제로 화면에 뜨는 구간([start,end]) 기준이어야 한다.
            # (전에는 0초 기준이라 시작이 늦은 워터마크·챕터 배지는 켜지는 순간 이미 투명했다)
            chain += ",fade=t=in:st=%s:d=%.2f:alpha=1" % (_sec(st_l), fd)
        if fdo > 0:
            fdo = min(fdo, dur / 2.0)
            chain += ",fade=t=out:st=%s:d=%.2f:alpha=1" % (_sec(max(st_l, en_l - fdo)), fdo)
        try:
            sx = int(round(float(c.get("slide_x") or 0)))
        except Exception:
            sx = 0
        try:
            sy = int(round(float(c.get("slide_y") or 0)))
        except Exception:
            sy = 0
        parts.append(chain + "[s%d];" % k)
        if sx or sy:
            # v2.3.66 — 문장이 시작되는 순간(st_l)부터 anim_dur 동안 ease-out(1-(1-p)^3) 슬라이드 인
            try:
                ad = max(0.05, float(c.get("anim_dur") or 0.32))
            except Exception:
                ad = 0.32
            ep = "min(1,max(0,(t-%.2f)/%.2f))" % (st_l, ad)
            ease = "pow(1-%s,3)" % ep
            xs = str(ox) if not sx else "%d+(%d)*%s" % (ox, sx, ease)
            ys = str(oy) if not sy else "%d+(%d)*%s" % (oy, sy, ease)
            parts.append("%s[s%d]overlay=x='%s':y='%s':enable='between(t,%.2f,%.2f)':eval=frame[o%d];"
                         % (cur, k, xs, ys, st_l, en_l, k))
        else:
            parts.append("%s[s%d]overlay=%d:%d:enable='between(t,%.2f,%.2f)'[o%d];"
                         % (cur, k, ox, oy, st_l, en_l, k))
        cur = "[o%d]" % k
    return "".join(parts) + "%sformat=yuv420p[v]" % cur


def _burn_rows(ffmpeg, work, src, rows, out, crf=BURN_CRF, fps=FPS, w=W, h=H,
               offset=0.0, ss=None, dur=None, ffprobe=None, preset=BURN_PRESET):
    """자막 PNG 묶음 하나를 얹어 새 mp4 로 굽는다. offset 만큼 시간축을 옮겨 얹는다."""
    if not dur and ffprobe:
        src_abs = src if os.path.isabs(src) else os.path.join(work, src)
        dur = _dur(src_abs, ffprobe) if ss is None else None
    args = [ffmpeg, "-v", "error", "-y"]
    if ss is not None:
        args += ["-ss", "%.3f" % max(0.0, float(ss))]
    args += ["-i", src]
    if dur is not None:
        args += ["-t", "%.3f" % max(0.05, float(dur))]
    for c in rows:
        # 입력마다 스레드를 1로 묶는다 — 기본값이면 입력 8장에서도 메모리 할당 실패(실측)
        args += ["-loop", "1", "-framerate", str(fps), "-threads", "1",
                 "-i", os.path.relpath(c["png"], work).replace("\\", "/")]
    graph = _overlay_graph(rows, w=w, h=h, offset=offset, fps=fps)
    args += ["-filter_complex", graph, "-map", "[v]", "-r", str(fps)]
    if dur:
        args += ["-t", "%.3f" % float(dur)]
    args += ["-c:v", "libx264", "-preset", str(preset), "-crf", crf,
             "-pix_fmt", "yuv420p", "-threads", "2", "-an", out]
    run(args, cwd=work, check=True, banner=ffmpeg_banner(ffmpeg))
    return out


# v2.3.88 — 🎧 오디오북 레이아웃: 하단 실시간 오디오 파형(ffmpeg showwaves · 0원)
def waveform_geometry(w=W, h=H):
    """하단 파형 바 위치·크기 — 자막 박스(아래 margin_v) 아래에 겹치지 않게."""
    ww = int(w * 0.66)
    ww -= ww % 2
    wh = max(26, int(round(h * 0.030)))
    y = int(h - wh - max(8, int(round(h * 0.013))))
    return ww, wh, y


def waveform_graph(w=W, h=H, rate=FPS):
    """[0:v] 위에 [1:a] 실시간 파형을 하단 중앙에 얹는 filter_complex (검정 배경은 colorkey로 투명)."""
    ww, wh, y = waveform_geometry(w, h)
    return ("[1:a]showwaves=s=%dx%d:mode=cline:colors=0xFFD35A|0xFFFFFF:rate=%d:scale=sqrt,"
            "format=yuva420p,colorkey=0x000000:0.10:0.03[wv];"
            "[0:v][wv]overlay=x=(W-w)/2:y=%d:shortest=1,format=yuv420p[v]"
            % (ww, wh, int(rate), y))


def waveform_cmd(ffmpeg, src, audio_wav, out, w=W, h=H, crf=ENCODE_CRF,
                 maxrate=None, bufsize=None):
    """최종 영상에 실시간 오디오 파형을 얹어 다시 굽는 ffmpeg 명령(영상만 재인코딩 · 소리는 그대로 복사)."""
    _mr, _bs = encode_bitrate_for(w, h)
    maxrate = maxrate or _mr
    bufsize = bufsize or _bs
    return [ffmpeg, "-v", "error", "-y", "-i", src, "-i", audio_wav,
            "-filter_complex", waveform_graph(w=w, h=h),
            "-map", "[v]", "-map", "0:a?", "-c:a", "copy",
            "-c:v", "libx264", "-preset", ENCODE_PRESET, "-crf", str(crf),
            "-maxrate", str(maxrate), "-bufsize", str(bufsize),
            "-pix_fmt", "yuv420p", "-threads", "2", "-movflags", "+faststart", out]


def render(scene_plan, workdir, audio_wav, log=print, progress=None, should_stop=None,
           bgm_volume=0.11, size=None, grade=None, motion=True, fallback=True, first_boost=False,
           xfade=None, waveform=False):
    """영상 조립 — 고급 렌더(줌·디졸브·챕터 자막) → 실패하면 기본 렌더로 반드시 mp4 를 만든다.

    v2.3.6 — 성재님 "사진만있고 영상이없니" · "아예없어". 어떤 이유로든 고급 렌더가
    실패했을 때 사진만 남기고 끝나는 일이 없도록, 기본 렌더(정지 그림 이어 붙이기)를
    자동으로 한 번 더 돌린다.
    v2.3.44 — xfade=0 이면 장면 사이 크로스페이드 없이 하드 컷(concat)으로 잇는다.
    """
    _set_render_mode("")
    try:
        return _render_main(scene_plan, workdir, audio_wav, log=log, progress=progress,
                            should_stop=should_stop, bgm_volume=bgm_volume, size=size,
                            grade=grade, motion=motion, first_boost=first_boost, xfade=xfade,
                            waveform=waveform)
    except InterruptedError:
        raise
    except Exception as ex:
        if not fallback:
            raise
        log("고급 렌더 실패 — 기본 렌더로 영상은 반드시 만듭니다: %s" % str(ex)[:200])
        try:
            return render_simple(scene_plan, workdir, audio_wav, log=log, progress=progress,
                                 should_stop=should_stop, size=size)
        except InterruptedError:
            raise
        except Exception as ex2:
            raise RuntimeError("영상을 만들지 못했습니다 — 고급 렌더: %s / 기본 렌더: %s"
                               % (str(ex)[:300], str(ex2)[:300]))


def _render_main(scene_plan, workdir, audio_wav, log=print, progress=None, should_stop=None,
                 bgm_volume=0.11, size=None, grade=None, motion=True, first_boost=False,
                 xfade=None, waveform=False):
    """
    scene_plan: [{"image": path, "duration": sec, "cues": [{png,start,end}]}] 또는
                [{"video": path, "duration": sec}]
    audio_wav : 내레이션+BGM 믹싱이 끝난 wav

    v2.3.0 — 웹툰·실화 스토리 모드: 장면마다 미리 그린 자막 PNG(하단 박스·노란 숫자)를
    묶음을 다 구운 뒤 얹는다(burn_cues). 자막을 장면 필터 안에 섞으면 디졸브 뒤가
    검게 죽어서, 묶음 단위 후처리로 분리했다.
    """
    # v2.3.1 — 스틱맨 쇼츠는 9:16(1080x1920)으로 같은 조립기를 쓴다
    w, h = (int(size[0]), int(size[1])) if size else (W, H)
    sw, sh = (int(w * SW / float(W)), int(h * SH / float(H)))
    enc_maxrate, enc_bufsize = encode_bitrate_for(w, h)
    if (w, h) != (W, H):
        log("출력 해상도: %d×%d (고화질 · lanczos 업스케일 · CRF %s · maxrate %s · bufsize %s)"
            % (w, h, ENCODE_CRF, enc_maxrate, enc_bufsize))
    grade = GRADE if grade is None else grade
    xf = float(XFADE if xfade is None else xfade)      # v2.3.44 — 0 = 하드 컷
    ffmpeg, ffprobe = find_ffmpeg(log)
    banner = ffmpeg_banner(ffmpeg)
    log("영상 엔진: " + (banner or "(버전 확인 실패)"))
    work = os.path.join(workdir, "render")
    os.makedirs(work, exist_ok=True)

    durs = [round(float(s["duration"]), 3) for s in scene_plan]
    inputs = []
    stills = {}          # v2.3.21 — 짧은 움직임 클립 뒤에 이어받을 정지 그림(장면 번호 → 상대경로)
    clip_durs = {}        # v2.3.21 — 장면별 동영상 클립 실제 길이(초)
    clip_speeds = {}      # v2.3.39 — 짧은 클립을 천천히 재생할 때의 속도 계수(setpts=PTS/speed)
    tail_xfade = {}       # v2.3.65 — 클립→정지그림 꼬리 디졸브(하드 컷이어도 clip_tail 컷만)
    for i, s in enumerate(scene_plan):
        if s.get("video"):
            vpath = s["video"]
            inputs.append(("video", os.path.relpath(vpath, work).replace("\\", "/")))
            try:
                cd = float(_dur(os.path.abspath(vpath), ffprobe) or 0.0)
            except Exception:
                cd = 0.0
            try:
                spd = float(s.get("video_speed") or 1.0)
            except Exception:
                spd = 1.0
            if 0.5 < spd < 0.999:
                clip_speeds[i] = spd
                cd = cd / spd
            if cd > 0.2:
                clip_durs[i] = cd
            img = s.get("image") or s.get("img") or ""
            xf_i = xf
            if xf <= 0.0 and s.get("clip_tail"):
                # v2.3.65 — 하드 컷 편에서도 이 컷만은 클립 뒤를 같은 그림의 느린 줌으로 부드럽게 잇는다
                try:
                    xf_i = float(s.get("clip_tail") if not isinstance(s.get("clip_tail"), bool) else 0.8)
                except Exception:
                    xf_i = 0.8
                if xf_i <= 0.0:
                    xf_i = 0.8
            if img and os.path.isfile(img) and _tail_crossfade(cd, durs[i], xfade=xf_i):
                stills[i] = os.path.relpath(img, work).replace("\\", "/")
                tail_xfade[i] = xf_i
        else:
            inputs.append(("image", os.path.relpath(s["image"], work).replace("\\", "/")))
    if stills:
        log("짧은 움직임 클립 %d장면 — 클립은 한 번만 재생하고, 끝나기 전에 정지 그림 슬로우 줌으로 "
            "부드럽게 이어 줍니다" % len(stills))
    # v2.3.7 — 옛 사진 '컬러 복원' 연출: 장면마다 흑백→컬러로 살아나는 시간(초)
    sweeps = {}
    for i, sc in enumerate(scene_plan):
        try:
            v = float(sc.get("sweep") or 0.0)
        except Exception:
            v = 0.0
        if v > 0.05:
            sweeps[i] = min(v, max(0.6, float(sc.get("duration") or v) * 0.5))
    if sweeps:
        log("옛 사진 %d장면에 '흑백 → 컬러' 전환을 넣습니다" % len(sweeps))
    # v2.3.8 — 장면마다 대사에 맞춘 카메라(문서=훑기·장소=패닝·인물=줌인·군중=줌아웃)
    cams = {}
    for i, sc in enumerate(scene_plan):
        cam = str(sc.get("camera") or "").strip()
        if cam:
            cams[i] = cam
    if cams:
        log("장면 %d곳에 대사에 맞춘 카메라 움직임을 씁니다" % len(cams))
    n = len(scene_plan)
    if n == 0:
        raise RuntimeError("장면이 없습니다")

    batches = [list(range(i, min(i + BATCH, n))) for i in range(0, n, BATCH)]
    batch_files = []
    total_all = sum(durs)
    done_dur = 0.0

    for bi, idxs in enumerate(batches):
        if should_stop and should_stop():
            raise InterruptedError("사용자가 중지했습니다")
        btotal = sum(durs[i] for i in idxs) - xf * (len(idxs) - 1)
        log("영상 묶음 %d/%d 렌더링 (%.0f초 분량)" % (bi + 1, len(batches), btotal))
        base = 5 + 80 * (done_dur / max(1, total_all))
        span = 80 * (btotal / max(1, total_all))
        out = _encode_group(ffmpeg, ffprobe, work, inputs, durs, idxs, "batch_%02d" % bi,
                            log, progress, should_stop, base, span,
                            maxrate=enc_maxrate, bufsize=enc_bufsize,
                            w=w, h=h, sw=sw, sh=sh, grade=grade, motion=motion,
                            sweeps=sweeps, cams=cams, stills=stills, clip_durs=clip_durs,
                            first_boost=first_boost, clip_speeds=clip_speeds, xfade=xf,
                            tail_xfade=tail_xfade)
        # 이 묶음에 속한 자막을 묶음 시작 기준 시간으로 옮겨 얹는다
        cue_rows, acc = [], 0.0
        for gi in idxs:
            for c in (scene_plan[gi].get("cues") or []):
                if c.get("png"):
                    row = {"png": c["png"],
                           "start": acc + float(c.get("start") or 0.0),
                           "end": acc + float(c.get("end") or 0.0),
                           "fade": float(c.get("fade") or 0.0)}
                    if c.get("x") is not None:
                        row["x"] = int(c["x"])
                        row["y"] = int(c.get("y") or 0)
                    # v2.3.66 — 콜아웃 등장 모션(슬라이드+페이드) 파라미터를 묶음 cue 로 그대로 넘긴다
                    for _ak in ("slide_x", "slide_y", "anim_dur", "fade_out"):
                        if c.get(_ak) is not None:
                            try:
                                row[_ak] = float(c[_ak])
                            except Exception:
                                pass
                    cue_rows.append(row)
            acc += durs[gi] - xf
        if cue_rows:
            burned = "batch_%02d_subs.mp4" % bi
            try:
                out = burn_cues(ffmpeg, work, out, cue_rows, burned, log=log, ffprobe=ffprobe,
                                w=w, h=h)
            except Exception as ex:
                # v2.3.6 — 자막·챕터 카드 하나 때문에 영상을 통째로 잃지 않는다
                log("자막·챕터 카드를 얹지 못했습니다 — 자막 없이 영상을 계속 만듭니다: %s"
                    % str(ex)[:160])
                out = "batch_%02d.mp4" % bi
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
            log("영상 합치는 중 %d단계 %d/%d" % (level, gi + 1, len(groups)))
            out = "merged_%d_%02d.mp4" % (level, gi)
            _xfade_merge(ffmpeg, ffprobe, work, g, out, log, progress, should_stop, 85, 5,
                         maxrate=enc_maxrate, bufsize=enc_bufsize, xfade=xf)
            new_files.append(out)
        batch_files = new_files
        merged = batch_files[0]

    if progress:
        progress(93, "음성과 영상 합치는 중…")
    # 병합 결과가 진짜 영상인지 먼저 본다(영상 스트림이 없으면 여기서 멈춘다)
    ok, info = check_video(os.path.join(work, merged), ffprobe, need_audio=False)
    if not ok:
        raise RuntimeError("영상 묶음을 이어 붙이지 못했습니다(%s) — %s"
                           % (info.get("reason"), merged))
    final = os.path.join(workdir, "본편_무음.mp4")
    try:
        _mux_audio(ffmpeg, work, merged, audio_wav, final, log=log, banner=banner,
                   ffprobe=ffprobe)
    except Exception as ex:
        raise RuntimeError("음성·영상 합치기 실패 — %s\n영상 엔진: %s"
                           % (str(ex)[:600], banner or "(버전 확인 실패)"))
    if waveform:
        # v2.3.88 — 🎧 오디오북 하단 실시간 파형(showwaves) — 실패해도 영상은 그대로 살린다
        try:
            _wv = os.path.join(workdir, "본편_무음_파형.mp4")
            _wcmd = waveform_cmd(ffmpeg, final, audio_wav, _wv, w=w, h=h,
                                 maxrate=enc_maxrate, bufsize=enc_bufsize)
            run(_wcmd, cwd=work, check=True, banner=banner)
            os.replace(_wv, final)
            ww, wh, wy = waveform_geometry(w, h)
            log("실시간 오디오 파형 오버레이 완료 (하단 %dx%d · y=%d)" % (ww, wh, wy))
        except Exception as ex:
            log("오디오 파형을 얹지 못해 그림·자막만으로 계속합니다: %s" % str(ex)[:120])
    ok, info = check_video(final, ffprobe)
    if not ok:
        raise RuntimeError("본편 mp4 가 완성되지 않았습니다(%s) — %s"
                           % (info.get("reason"), final))
    log("본편 영상 완성: %s (%.0f초 · %d×%d · 음성 포함)"
        % (final, info.get("duration") or 0, info.get("width") or w, info.get("height") or h))
    _set_render_mode("kenburns")
    if progress:
        progress(100, "영상 완료")
    return final


def _simple_filter(inputs, durs, idxs, w=W, h=H):
    """기본 렌더 필터 — 줌·디졸브 없이 정지 그림을 순서대로 이어 붙인다(가장 안전한 길).

    v2.3.21 — 동영상 장면도 한 번만 재생하고, 짧으면 마지막 프레임을 이어 장면 길이를 채운다.
    """
    parts = []
    for k, gi in enumerate(idxs):
        pad = _video_tail(durs[gi]) if inputs[gi][0] == "video" else ""
        parts.append("[%d:v]scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,"
                     "crop=%d:%d,setsar=1,fps=%d,%strim=duration=%.3f,setpts=PTS-STARTPTS,"
                     "format=yuv420p[v%d];" % (k, w, h, w, h, FPS, pad, durs[gi], k))
    parts.append("".join("[v%d]" % k for k in range(len(idxs)))
                 + "concat=n=%d:v=1:a=0,format=yuv420p[v]" % len(idxs))
    return "".join(parts)


def render_simple(scene_plan, workdir, audio_wav, log=print, progress=None,
                  should_stop=None, size=None):
    """v2.3.6 기본 렌더 — 고급 렌더가 실패했을 때도 '사진만 남는 일'을 막는다.

    zoompan·xfade·자막 없이 정지 그림을 이어 붙이고 음성을 입힌다(항상 성공하는 경로).
    """
    w, h = (int(size[0]), int(size[1])) if size else (W, H)
    enc_maxrate, enc_bufsize = encode_bitrate_for(w, h)
    ffmpeg, ffprobe = find_ffmpeg(log)
    banner = ffmpeg_banner(ffmpeg)
    work = os.path.join(workdir, "render_simple")
    os.makedirs(work, exist_ok=True)
    inputs, durs = [], []
    for s in scene_plan:
        if s.get("video"):
            inputs.append(("video", os.path.relpath(s["video"], work).replace("\\", "/")))
        else:
            inputs.append(("image", os.path.relpath(s["image"], work).replace("\\", "/")))
        durs.append(round(max(0.6, float(s["duration"])), 3))
    n = len(scene_plan)
    if n == 0:
        raise RuntimeError("장면이 없습니다")
    batches = [list(range(i, min(i + BATCH, n))) for i in range(0, n, BATCH)]
    files = []
    for bi, idxs in enumerate(batches):
        if should_stop and should_stop():
            raise InterruptedError("사용자가 중지했습니다")
        sec = sum(durs[i] for i in idxs)
        text = _simple_filter(inputs, durs, idxs, w=w, h=h)
        out = "s_%02d.mp4" % bi
        cmd = ([ffmpeg, "-v", "error", "-y"] + _input_args(inputs, idxs)
               + ["-filter_complex", text, "-map", "[v]", "-t", "%.3f" % sec,
                  "-r", str(FPS), "-c:v", "libx264", "-preset", SIMPLE_PRESET, "-crf", SIMPLE_CRF,
                  "-maxrate", enc_maxrate, "-bufsize", enc_bufsize, "-pix_fmt", "yuv420p",
                  "-threads", "2", "-progress", "pipe:1", "-nostats", out])
        _run_ffmpeg(cmd, work, sec, log, progress, should_stop,
                    5 + 80.0 * bi / max(1, len(batches)), 80.0 / max(1, len(batches)), ffmpeg)
        files.append(out)
        log("기본 렌더 %d/%d 묶음 완료" % (bi + 1, len(batches)))
    merged = files[0]
    if len(files) > 1:
        lst = os.path.join(work, "simple_list.txt")
        with open(lst, "w", encoding="utf-8") as f:
            for name in files:
                f.write("file '%s'\n" % name)
        merged = "simple_merged.mp4"
        run([ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0",
             "-i", "simple_list.txt", "-c", "copy", "-movflags", "+faststart", merged],
            cwd=work, check=True, banner=banner)
    ok, info = check_video(os.path.join(work, merged), ffprobe, need_audio=False)
    if not ok:
        raise RuntimeError("기본 렌더도 영상을 만들지 못했습니다(%s)" % info.get("reason"))
    if progress:
        progress(92, "음성과 영상 합치는 중…")
    final = os.path.join(workdir, "본편_무음.mp4")
    _mux_audio(ffmpeg, work, merged, audio_wav, final, log=log, banner=banner,
               ffprobe=ffprobe)
    ok, info = check_video(final, ffprobe)
    if not ok:
        raise RuntimeError("기본 렌더 mp4 가 완성되지 않았습니다(%s)" % info.get("reason"))
    log("기본 렌더로 본편 영상 완성: %s (%.0f초)" % (final, info.get("duration") or 0))
    _set_render_mode("simple")
    if progress:
        progress(100, "영상 완료")
    return final


def _dur(f, ffprobe):
    return round(probe_duration(f, ffprobe), 3)


# v2.3.47 — 쇼츠 배경은 본편(1920×1080)의 위 80%만 쓴다.
#   본편 하단에는 구워 넣은 자막 박스(633×… 2줄 박스 상단 ≈ y 0.81H~0.87H · 하단 ≈ 0.97H)가 있어서,
#   전체 높이를 9:16으로 확대·크롭하면 쇼츠 맨 아래에 `…습관 실수 5가지가 있습니` 처럼 자막 잔재가 나왔다.
#   상단 80%(864px)까지만 잘라 쓰면 자막 영역(>≈0.81H)이 쇼츠 화면에 단 1픽셀도 들어오지 않는다.
SHORTS_SRC_KEEP_TOP = 0.80


def _shorts_src_crop(keep_top=None):
    """본편 위 keep_top 비율만큼만 쓰는 ffmpeg crop 접두 필터 (0.5~0.99 밖이면 안 잘름)."""
    try:
        k = float(keep_top or 0.0)
    except Exception:
        return ""
    if not (0.5 <= k < 0.999):
        return ""
    return "crop=iw:trunc(ih*%.4f/2)*2:0:0," % k


def _shorts_audio_af(denoise=False):
    """v2.3.62 — 쇼츠 소리에도 말소리 잡음 제거 접두(highpass 70 · lowpass 14000)를 건다.

    실패하거나 필터가 없으면 빈 문자열 → 기존과 똑같이 굽는다(안전).
    """
    try:
        from . import audio_norm as _an_mod
        return str(_an_mod.cleanup_prefix(denoise=denoise) or "")
    except Exception:
        return ""


def make_shorts(video, out_path, ffmpeg, start=0.0, dur=29.0, card=None, card_sec=0.0,
                ffprobe=None, fps=FPS, keep_top=None):
    """가로 본편의 한 대목을 9:16 세로 쇼츠로 자른다 (0원).

    card(세로 PNG)와 card_sec를 주면 끝에 '본편에서 이어집니다' 카드를 붙인다 (v2.2.5).
    카드 합치기가 실패하면 카드 없이 한 번 더 시도한다 (ffmpeg 빌드 차이 대비).
    keep_top — 주면 본편 위 그 비율까지만 잘라 쓴다(v2.3.47 본편 하단 구워진 자막 제거).
    """
    vf = (_shorts_src_crop(keep_top) +
          "crop=ih*9/16:ih:(iw-ih*9/16)/2:0,scale=1080:1920:flags=lanczos,"
          "setsar=1,format=yuv420p")
    banner = ffmpeg_banner(ffmpeg)
    if card and float(card_sec or 0) > 0.2 and os.path.isfile(card):
        try:
            return _shorts_with_card(video, out_path, ffmpeg, start, dur, card,
                                     float(card_sec), fps=fps, keep_top=keep_top)
        except Exception as ex:
            # 카드 없이라도 쇼츠는 남긴다
            if os.path.isfile(out_path):
                try:
                    os.remove(out_path)
                except OSError:
                    pass
            print("[쇼츠] 카드 합치기 실패 → 카드 없이 만듭니다: %s" % str(ex)[:200])
    a_af = _shorts_audio_af()
    cmd_sh = [ffmpeg, "-v", "error", "-y", "-ss", "%.2f" % start, "-t", "%.2f" % dur,
              "-i", video, "-vf", vf]
    if a_af:
        cmd_sh += ["-af", a_af]
    cmd_sh += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_path]
    run(cmd_sh, check=True, banner=banner)
    return out_path


CARD_W, CARD_H = 1080, 1920


def _hook_seq_info(seq, default_fps=8):
    """v2.3.74 — 엔딩 훅 단계 PNG 묶음 → (pattern, fps) · 없으면 None.

    seq 는 shorts_hook.build_sequence() dict 또는 '%02d' 가 든 패턴 문자열.
    """
    if not seq:
        return None
    if isinstance(seq, dict):
        pat = str(seq.get("pattern") or "")
        try:
            hfps = int(seq.get("fps") or default_fps)
        except Exception:
            hfps = int(default_fps)
    else:
        pat = str(seq)
        hfps = int(default_fps)
    if not pat or "%" not in pat:
        return None
    try:
        first = pat % 0
    except Exception:
        return None
    if not os.path.isfile(first):
        return None
    return pat, max(2, min(30, hfps))


def make_card_shorts(video, out_path, ffmpeg, start, dur, frame=None, end_card=None,
                     end_sec=0.0, fps=FPS, keep_top=None,
                     hook_seq=None, hook_sec=0.0, card_hook_seq=None, card_hook_sec=0.0):
    """v2.3.16 — 카드형 역사 쇼츠: 흐린 배경 위 흰 카드 + 가운데 실사 영상 + 아래 대사.

    frame 은 engine.shorts.make_card_frame() 이 돌려준 dict (path · media 상자).
    카드 합성이 실패하면(ffmpeg 빌드 차이 등) 기존 9:16 크롭 쇼츠로 안전하게 내려간다.

    v2.3.47 — 본편 하단의 구워진 자막 영역을 잘라내고 쇼츠 배경을 만든다.
      · full 프레임(건강·교양 쇼츠) → 기본 SHORTS_SRC_KEEP_TOP(위 80%)만 사용
      · 카드형(frame["srcKeepTop"]) → 서버가 자막 있는 모드(스토리·인포그래픽)에서 값 지정
      · keep_top 인자가 있으면 그 값이 우선

    v2.3.74 — 🎯 쇼츠 마지막 2.5초 본편 유입 엔딩 훅(0원 오버레이 · 길이 증가 0):
      · hook_seq/hook_sec — 본편(몸통)의 마지막 hook_sec 초에 shorts_hook 바운스 단계 PNG 를 덮는다
      · card_hook_seq/card_hook_sec — 4초 끝카드의 마지막 card_hook_sec 초에 같은 훅을 덮는다
      · ffmpeg `-stream_loop -1 -framerate N -i hook_%02d.png` 로 1초 주기 바운스 반복
    """
    path = str((frame or {}).get("path") or "")
    if not path or not os.path.isfile(path):
        return make_shorts(video, out_path, ffmpeg, start, dur, card=end_card,
                           card_sec=end_sec, fps=fps, keep_top=keep_top)
    full = bool((frame or {}).get("full"))
    keep = keep_top
    if keep is None:
        keep = (frame or {}).get("srcKeepTop")
    if keep is None and full:
        keep = SHORTS_SRC_KEEP_TOP
    pre = _shorts_src_crop(keep)
    if full:
        # v2.3.33 — 건강(알고보면) 세로 쇼츠: 실사 영상을 9:16 화면 전체에 꽉 채우고
        # 안전 구역 안에만 그린 투명 프레임(배지·제목·자막)을 그대로 덮는다.
        seg = (
            "[0:v]%sscale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,"
            "format=yuv420p[bg];"
            "[1:v]scale=%d:%d:flags=lanczos[fr];"
            "[bg][fr]overlay=0:0:format=auto,setsar=1,format=yuv420p[v0]"
            % (pre, CARD_W, CARD_H, CARD_W, CARD_H, CARD_W, CARD_H)
        )
    else:
        mx, my, mw, mh = [int(v) for v in (frame.get("media") or (92, 526, 896, 504))]
        seg = (
            "[0:v]%ssplit=2[bgs][fgs];"
            "[bgs]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,"
            "boxblur=luma_radius=34:luma_power=2,eq=brightness=-0.22:saturation=0.72[bg];"
            "[fgs]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,"
            "unsharp=5:5:0.7:5:5:0.0[fgs2];"
            "[bg][fgs2]overlay=%d:%d:shortest=1[b1];"
            "[1:v]format=rgba[cd];"
            "[b1][cd]overlay=0:0:format=auto,setsar=1,format=yuv420p[v0]"
            % (pre, CARD_W, CARD_H, CARD_W, CARD_H, mw, mh, mw, mh, mx, my)
        )
    with_end = bool(end_card) and os.path.isfile(str(end_card)) and float(end_sec or 0) > 0.2
    # v2.3.62 — 쇼츠 소리에도 잡음 제거 접두(highpass 70 · lowpass 14000)를 건다
    _a_af = _shorts_audio_af()
    _a_pre = (_a_af + ",") if _a_af else ""
    # v2.3.74 — 엔딩 훅 오버레이(마지막 hook_sec 초, 길이 증가 0)
    _body_hook = _hook_seq_info(hook_seq) if float(hook_sec or 0) > 0.2 else None
    _card_hook = _hook_seq_info(card_hook_seq) if float(card_hook_sec or 0) > 0.2 else None
    _hk_inputs = []
    _hk_extra = ""
    _next_in = 4 if with_end else 2
    _vout = "v0"
    if _body_hook:
        _pat, _hfps = _body_hook
        _w0 = max(0.0, float(dur) - float(hook_sec))
        _w1 = float(dur)
        # v2.3.74 — 8단계 PNG(8fps · 1초)를 ffmpeg loop 필터로 반복(무한 반복 입력 인자 미사용 · v2.3.21 가드)
        _hk_inputs += ["-framerate", str(_hfps), "-i", _pat]
        _hk_extra += ("[%d:v]format=rgba,loop=loop=%d:size=8:start=0,setpts=N/%d/TB[hk0];"
                      "[%s][hk0]overlay=0:0:enable='between(t,%.3f,%.3f)':eof_action=pass[vh0];"
                      % (_next_in, max(10, int(_w1) + 4), _hfps, _vout, _w0, _w1))
        _next_in += 1
        _vout = "vh0"
    if with_end:
        if _card_hook:
            _cpat, _cfps = _card_hook
            _c0 = max(0.0, float(end_sec) - float(card_hook_sec))
            _c1 = float(end_sec)
            _hk_inputs += ["-framerate", str(_cfps), "-i", _cpat]
            _card_v = ("[2:v]scale=%d:%d:flags=lanczos,setsar=1,fps=%d,format=yuv420p[v1a];"
                       "[%d:v]format=rgba,loop=loop=%d:size=8:start=0,setpts=N/%d/TB[ck0];"
                       "[v1a][ck0]overlay=0:0:enable='between(t,%.3f,%.3f)':eof_action=pass,"
                       "format=yuv420p[v1];"
                       % (CARD_W, CARD_H, fps, _next_in, max(10, int(_c1) + 4), _cfps, _c0, _c1))
            _next_in += 1
        else:
            _card_v = ("[2:v]scale=%d:%d:flags=lanczos,setsar=1,fps=%d,format=yuv420p[v1];"
                       % (CARD_W, CARD_H, fps))
        fc = (seg + ";" + _hk_extra + _card_v +
              "[%s][v1]concat=n=2:v=1:a=0[v];"
              "[0:a]%saresample=44100,asetpts=N/SR/TB[a0];"
              "[3:a]atrim=duration=%.3f,asetpts=N/SR/TB[a1];"
              "[a0][a1]concat=n=2:v=0:a=1[a]" % (_vout, _a_pre, float(end_sec)))
        cmd = [ffmpeg, "-v", "error", "-y",
               "-ss", "%.2f" % start, "-t", "%.2f" % dur, "-i", video,
               "-loop", "1", "-t", "%.3f" % dur, "-i", path,
               "-loop", "1", "-t", "%.3f" % float(end_sec), "-i", str(end_card),
               "-f", "lavfi", "-t", "%.3f" % float(end_sec), "-i", "anullsrc=r=44100:cl=stereo"]
        cmd += _hk_inputs + [
               "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
               "-movflags", "+faststart", out_path]
    else:
        _fc0 = seg + ((";" + _hk_extra.rstrip(";")) if _hk_extra else "")
        cmd = [ffmpeg, "-v", "error", "-y",
               "-ss", "%.2f" % start, "-t", "%.2f" % dur, "-i", video,
               "-loop", "1", "-t", "%.3f" % dur, "-i", path]
        cmd += _hk_inputs + [
               "-filter_complex", _fc0, "-map", "[%s]" % _vout, "-map", "0:a"]
        if _a_af:
            cmd += ["-af", _a_af]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                "-shortest", "-movflags", "+faststart", out_path]
    try:
        run(cmd, check=True, banner=ffmpeg_banner(ffmpeg))
        return out_path
    except Exception as ex:
        print("[쇼츠] 카드형 합성 실패 → 기본 세로 쇼츠로 만듭니다: %s" % str(ex)[:200])
        if os.path.isfile(out_path):
            try:
                os.remove(out_path)
            except OSError:
                pass
        return make_shorts(video, out_path, ffmpeg, start, dur, card=end_card,
                           card_sec=end_sec, fps=fps, keep_top=keep)


def _shorts_with_card(video, out_path, ffmpeg, start, dur, card, card_sec, fps=FPS,
                      keep_top=None):
    """본편 대목 + 마지막 카드(무음)를 하나로 잇는다."""
    vf0 = (_shorts_src_crop(keep_top) +
           "crop=ih*9/16:ih:(iw-ih*9/16)/2:0,scale=1080:1920:flags=lanczos,"
           "setsar=1,fps=%d,format=yuv420p" % fps)
    vf1 = "scale=1080:1920:flags=lanczos,setsar=1,fps=%d,format=yuv420p" % fps
    fc = (
        "[0:v]%s[v0];"
        "[1:v]%s[v1];"
        "[v0][v1]concat=n=2:v=1:a=0[v];"
        "[0:a]%saresample=44100,asetpts=N/SR/TB[a0];"
        "[2:a]atrim=duration=%.3f,asetpts=N/SR/TB[a1];"
        "[a0][a1]concat=n=2:v=0:a=1[a]" % (vf0, vf1, ((_shorts_audio_af() + ",") if _shorts_audio_af() else ""), card_sec)
    )
    cmd = [ffmpeg, "-v", "error", "-y",
           "-ss", "%.2f" % start, "-t", "%.2f" % dur, "-i", video,
           "-loop", "1", "-t", "%.3f" % card_sec, "-i", card,
           "-f", "lavfi", "-t", "%.3f" % card_sec, "-i", "anullsrc=r=44100:cl=stereo",
           "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_path]
    run(cmd, check=True, banner=ffmpeg_banner(ffmpeg))
    return out_path


def thumbnail(video, out_jpg, ffmpeg, at=4.0):
    try:
        run([ffmpeg, "-v", "error", "-y", "-ss", "%.1f" % at, "-i", video, "-frames:v", "1",
             "-q:v", "2", out_jpg], check=True, banner=ffmpeg_banner(ffmpeg))
        return out_jpg
    except Exception:
        return None
