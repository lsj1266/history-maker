# -*- coding: utf-8 -*-
"""v2.3.65 — 🎤 보이스 비교 샘플 (원격 명령 kind: "voice_sample" · 추가 유료 비용 0원).

성재님 2026-12-28 `"그래서 영상창고에장착해"` — 같은 문장(약 15초)을 세 목소리로 나란히 만들어
귀와 눈으로 비교할 수 있게 한다.

  ① gemini — Gemini 무료 Flash TTS(`gemini-3.8-flash-tts` · 무료 키 풀 **free_only=True** · 0원)
  ② typecast — Typecast 용식(`Yongsik`) 기존 캐시 음성 복사 (새 Typecast 호출 0회 · 0원)
              캐시가 없으면 건너뛴다(새로 합성하지 않는다)
  ③ qwen3 — 로컬 Qwen3-TTS 어댑터(`engine/qwen3_tts.py`)가 있을 때만 · 없으면 GPU 요구 사항만 기록

흐름
  cmd 브랜치 루트 `remote_cmd.json`:
    {"id": "2026-12-28-voice-sample-v2365", "kind": "voice_sample", "approved": true,
     "text": "(선택) 읽을 문장", "minVersion": "2.3.65"}
  → `영상/보이스샘플/<id>/` 에 wav + 보이스비교.json/.md 를 만들고
    `sync/history_previews/<id>_voicesample/` 로 깃허브 cmd 브랜치에 배달한다.
  → 유튜브 업로드 없음 · 유료 API 0원 · 제작 중인 작업은 건드리지 않는다(가벼운 단독 작업).
"""
import json
import os
import re
import shutil
import time

from . import gemini_tts
from . import qwen3_tts
from . import util

KIND = "voice_sample"
GH_PREFIX = "sync/history_previews"
MAX_TEXT_CHARS = 220
DEFAULT_TEXT = (
    "아파트 15층 엘리베이터는 매일 우리를 수직으로 옮겨 줍니다. "
    "케이블 여덟 가닥 중 한 가닥이 끊겨도 이 상자는 순식간에 떨어지지 않습니다. "
    "비밀은 속도가 빨라지는 순간 스스로 레일을 움켜쥐는 기계식 안전장치에 있습니다."
)
SAMPLES_DIR = "보이스샘플"


def now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _version():
    try:
        from . import version as v
        return str(getattr(v, "VERSION", "") or "")
    except Exception:
        return ""


def _safe_name(s):
    return re.sub(r"[^0-9A-Za-z가-힣_.-]+", "_", str(s or "").strip())[:80] or "voice"


def validate(cmd):
    """voice_sample 명령 검증 — kind 만 맞으면 된다(로컬 파일 생성 + 미리보기 배달 · 업로드 없음)."""
    cmd = cmd if isinstance(cmd, dict) else {}
    if str(cmd.get("kind") or "").strip().lower() != KIND:
        return {"ok": False, "code": "wrong_kind", "error": "wrong_kind — voice_sample 명령이 아닙니다"}
    txt = str(cmd.get("text") or cmd.get("sampleText") or "").strip()
    if len(txt) > 400:
        txt = txt[:400]
    return {"ok": True, "code": "", "error": "", "text": txt[:MAX_TEXT_CHARS],
            "id": str(cmd.get("id") or cmd.get("commandId") or "").strip()[:120]}


def sample_text(cmd=None, settings=None):
    """읽을 문장 — 명령의 text → 설정의 voiceSampleText → 기본 문장 (~15초)."""
    c = cmd if isinstance(cmd, dict) else {}
    s = settings if isinstance(settings, dict) else {}
    txt = str(c.get("text") or c.get("sampleText") or s.get("voiceSampleText") or "").strip()
    txt = re.sub(r"\s+", " ", txt)
    if not txt:
        txt = DEFAULT_TEXT
    return txt[:MAX_TEXT_CHARS]


# ------------------------------------------------------------------ Typecast 용식 캐시 찾기
def _episode_dirs(base):
    """base 아래 영상 폴더 후보 — audio/scene_001.wav 가 있는 폴더 (얕게, 최근 것부터)."""
    roots = [os.path.join(base, "영상")] if base else []
    try:
        roots.append(getattr(util, "OUTPUT_ROOT", "") or "")
    except Exception:
        pass
    out = []
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            depth = os.path.relpath(dirpath, root).count(os.sep)
            if depth >= 3:
                dirnames[:] = []
                continue
            if os.path.basename(dirpath) in (".tts_cache", "render", "검수", "images", "audio"):
                dirnames[:] = []
                continue
            adir = os.path.join(dirpath, "audio")
            if os.path.isdir(adir) and "scene_001.wav" in os.listdir(adir):
                out.append(dirpath)
    out = list(dict.fromkeys(out))
    out.sort(key=lambda p: os.path.getmtime(p) if os.path.exists(p) else 0, reverse=True)
    return out


def _is_typecast_episode(folder):
    """검수보고.json(또는 검수/패키지) 이 Typecast 용식으로 만든 편인가."""
    for rel in ("검수보고.json", os.path.join("검수", "패키지", "검수보고.json")):
        d = util.read_json(os.path.join(folder, rel), None)
        if not isinstance(d, dict) or not d:
            continue
        eng = str(d.get("actualVoiceEngine") or "").lower()
        st = d.get("settings") if isinstance(d.get("settings"), dict) else {}
        vid = str(st.get("typecastVoiceId") or "")
        if eng == "typecast" or vid == "tc_5feb2085cca1a479e73bac37":
            return True
    return False


def find_typecast_sample(base=None, explicit_path=""):
    """Typecast 용식 기존 캐시 음성 경로 — 명시 경로 → 최근 Typecast 편의 audio/scene_001.wav."""
    p = str(explicit_path or "").strip()
    if p and os.path.isfile(p) and os.path.getsize(p) > 1000:
        return p
    for folder in _episode_dirs(base or util.BASE):
        wav = os.path.join(folder, "audio", "scene_001.wav")
        if os.path.isfile(wav) and os.path.getsize(wav) > 1000 and _is_typecast_episode(folder):
            return wav
    return ""


# ------------------------------------------------------------------ 합성 (0원)
def make_gemini_sample(text, out_path, settings=None, log=None, synth=None):
    """Gemini 무료 Flash TTS 샘플 — free_only=True 로 무료 키만(유료 키 절대 안 씀 · 0원)."""
    s = settings if isinstance(settings, dict) else {}
    info = {"engine": "gemini", "ok": False, "path": "", "voice": "", "model": "",
            "note": "", "error": "", "freeOnly": True, "paidWon": 0}
    free_keys = gemini_tts.key_pool(s, free_only=True)
    if not free_keys:
        info["error"] = "무료 Gemini 키가 없습니다 (설정 ① geminiKeys)"
        return info
    voice = gemini_tts.canonical_voice(s.get("geminiVoice")) or gemini_tts.DEFAULT_VOICE
    info["voice"] = voice
    try:
        info["model"] = gemini_tts.model_chain(s)[0]
    except Exception:
        info["model"] = gemini_tts.PRIMARY_MODEL
    fn = synth or gemini_tts.synthesize
    try:
        res = fn(text, out_path, dict(s, mode="health"), ffmpeg=None, log=log, free_only=True,
                 voice=voice)
        ok = os.path.isfile(out_path) and os.path.getsize(out_path) > 1000
        info["ok"] = bool(ok)
        info["path"] = out_path if ok else ""
        if ok:
            info["note"] = "Gemini 무료 키 풀 0원 합성"
        else:
            info["error"] = "소리가 만들어지지 않았습니다"
        if isinstance(res, str) and res:
            info["out"] = res
    except Exception as ex:
        info["error"] = str(ex)[:160]
    return info


def make_typecast_sample(text, out_path, settings=None, base=None, explicit_path="", log=None):
    """Typecast 용식 기존 캐시 음성 복사 — 새 합성 0회(0원)."""
    info = {"engine": "typecast", "ok": False, "path": "", "voice": "Yongsik",
            "model": "ssfm-v30", "note": "", "error": "", "freeOnly": True, "paidWon": 0,
            "copiedFrom": ""}
    src = find_typecast_sample(base or util.BASE, explicit_path=explicit_path)
    if not src:
        info["error"] = "Typecast 용식 캐시 음성이 없습니다 — 새 Typecast 호출은 하지 않습니다(0원)"
        return info
    try:
        util.ensure_dir(os.path.dirname(os.path.abspath(out_path)))
        shutil.copyfile(src, out_path)
        info["ok"] = True
        info["path"] = out_path
        info["copiedFrom"] = src
        info["note"] = "기존 Typecast Yongsik 캐시 복사 (새 호출 0회 · 0원)"
    except Exception as ex:
        info["error"] = str(ex)[:140]
    return info


def make_qwen3_sample(text, out_path, settings=None, log=None, probe=None, synth=None):
    """로컬 Qwen3-TTS 어댑터 샘플 — 없으면 이유만 남기고 건너뛴다."""
    info = {"engine": "qwen3", "ok": False, "path": "", "voice": qwen3_tts.voice_name(settings),
            "model": "qwen3-tts (로컬)", "note": "", "error": "", "freeOnly": True, "paidWon": 0}
    fn = synth or qwen3_tts.synthesize
    try:
        res = fn(text, out_path, settings=settings, log=log, probe=probe) or {}
    except Exception as ex:
        res = {"ok": False, "error": str(ex)[:140]}
    ok = bool(res.get("ok")) and os.path.isfile(out_path) and os.path.getsize(out_path) > 500
    info["ok"] = ok
    info["path"] = out_path if ok else ""
    info["how"] = str(res.get("how") or "")
    if ok:
        info["note"] = "로컬 Qwen3-TTS 합성 (0원 · " + info["how"] + ")"
    else:
        info["error"] = str(res.get("error") or qwen3_tts.REQUIREMENT)[:200]
    return info


def _dur(path, ffprobe=""):
    try:
        if not ffprobe:
            _ff, ffprobe = util.find_ffmpeg(lambda *_: None)
        return round(float(util.probe_duration(path, ffprobe) or 0.0), 2)
    except Exception:
        return 0.0


# ------------------------------------------------------------------ 보고서 · 배달
def report_markdown(rep):
    r = rep if isinstance(rep, dict) else {}
    L = ["# 🎤 보이스 비교 샘플 — %s" % str(r.get("id") or ""), "",
         "- 만든 때: %s · 버전 v%s · **추가 유료 비용 0원**" % (r.get("created") or "", r.get("version") or ""),
         "- 문장(%d자): %s" % (len(str(r.get("text") or "")), str(r.get("text") or "")),
         "- 결과: %s" % ("성공 %d / %d" % (int(r.get("okCount") or 0), len(r.get("samples") or []))),
         "", "## 샘플"]
    for sm in (r.get("samples") or []):
        L.append("- **%s** — %s%s%s" % (
            sm.get("engine"), "OK" if sm.get("ok") else "건너뜀",
            (" · %s초" % sm.get("seconds")) if sm.get("seconds") else "",
            (" · " + str(sm.get("note") or sm.get("error") or ""))[:120]))
        if sm.get("name"):
            L.append("  - 파일: `%s`" % sm.get("name"))
    L += ["", "## 로그"] + ["- %s" % x for x in (r.get("logs") or [])[-20:]]
    return "\n".join(L) + "\n"


def _gh_folder(rep):
    try:
        from . import share as share_mod
        slug = share_mod.slug(str(rep.get("id") or rep.get("created") or ""),
                              str(rep.get("id") or "voice_sample"))
        return "%s/%s_voicesample" % (GH_PREFIX, slug)
    except Exception:
        return "%s/%s_voicesample" % (GH_PREFIX, _safe_name(rep.get("id") or "voice_sample"))


def push_preview(rep, files, settings=None, log=None):
    """보고서·wav → cmd 브랜치 sync/history_previews/<id>_voicesample/ 로 올린다."""
    out = {"ok": False, "folder": "", "commit": "", "error": "", "files": []}
    folder = _gh_folder(rep)
    out["folder"] = folder
    items = []
    for name, data in (files or {}).items():
        if data is None:
            continue
        if len(data) > 3 * 1024 * 1024:            # 3MB 넘는 파일은 건너뛴다
            continue
        items.append(("%s/%s" % (folder, name), data))
        out["files"].append(name)
    try:
        from . import share as share_mod
        cfg = share_mod.github_cfg(settings if isinstance(settings, dict) else util.load_settings(),
                                   force=True)
        if not cfg.get("enabled"):
            out["error"] = "깃허브 토큰이 없어 미리보기를 올리지 못했습니다"
            return out
        res = share_mod.push_github(items, cfg,
                                    message="보이스 비교 샘플: %s" % str(rep.get("id") or "")[:40],
                                    log=log) or {}
        out["ok"] = bool(res.get("ok"))
        out["commit"] = str(res.get("commit") or "")
        if not out["ok"]:
            out["error"] = str(res.get("error") or "")[:160]
    except Exception as ex:
        out["error"] = str(ex)[:160]
    return out


# ------------------------------------------------------------------ 실행
def run(cmd, settings=None, base=None, log=None, out_dir=None, gemini_synth=None,
        qwen3_synth=None, qwen3_probe=None, typecast_path="", push=True, ffprobe=""):
    """voice_sample 명령 1건 → {ok, code, batchId, message, topics, report, logs}."""
    cmd = cmd if isinstance(cmd, dict) else {}
    logs = []

    def _log(msg):
        logs.append("%s  %s" % (time.strftime("%H:%M:%S"), msg))
        try:
            if log:
                log(str(msg))
        except Exception:
            pass

    v = validate(cmd)
    if not v.get("ok"):
        return {"ok": False, "code": v.get("code") or "invalid",
                "error": v.get("error") or "잘못된 voice_sample 명령입니다", "message": v.get("error") or "",
                "batchId": "", "topics": []}
    s = settings if isinstance(settings, dict) else (util.load_settings() or {})
    base = base or getattr(util, "BASE", None) or os.getcwd()
    key = _safe_name(v.get("id") or ("voice_sample_" + time.strftime("%Y%m%d_%H%M%S")))
    text = sample_text(cmd, s)
    dest = out_dir or os.path.join(base, SAMPLES_DIR, key)
    util.ensure_dir(dest)
    _log("보이스 비교 샘플 시작: %s (%d자 · 추가 유료 비용 0원)" % (key, len(text)))
    samples = []

    # ① Gemini 무료 Flash TTS (free_only=True · 0원)
    g_path = os.path.join(dest, "1_gemini_무료.wav")
    g = make_gemini_sample(text, g_path, settings=s, log=_log, synth=gemini_synth)
    g["name"] = os.path.basename(g_path) if g.get("ok") else ""
    g["seconds"] = _dur(g_path, ffprobe) if g.get("ok") else 0.0
    samples.append(g)
    _log("① Gemini 무료 TTS: " + ("OK %.1f초 (%s · %s)" % (g["seconds"], g["voice"], g["model"])
                                 if g.get("ok") else "건너뜀 — " + str(g.get("error"))[:90]))

    # ② Typecast 용식 기존 캐시 복사 (새 호출 0회)
    t_path = os.path.join(dest, "2_typecast_용식.wav")
    t_src = str(cmd.get("typecastSource") or typecast_path or "").strip()
    t = make_typecast_sample(text, t_path, settings=s, base=base, explicit_path=t_src, log=_log)
    t["name"] = os.path.basename(t_path) if t.get("ok") else ""
    t["seconds"] = _dur(t_path, ffprobe) if t.get("ok") else 0.0
    samples.append(t)
    _log("② Typecast 용식 캐시: " + ("OK %.1f초 (복사 · 새 호출 0회)" % t["seconds"]
                                      if t.get("ok") else "건너뜀 — " + str(t.get("error"))[:90]))

    # ③ Qwen3-TTS 로컬 어댑터 (있을 때만 · 없으면 GPU 요구 사항만)
    q_path = os.path.join(dest, "3_qwen3_로컬.wav")
    q = make_qwen3_sample(text, q_path, settings=s, log=_log, probe=qwen3_probe, synth=qwen3_synth)
    q["name"] = os.path.basename(q_path) if q.get("ok") else ""
    q["seconds"] = _dur(q_path, ffprobe) if q.get("ok") else 0.0
    samples.append(q)
    _log("③ Qwen3-TTS 로컬: " + ("OK %.1f초" % q["seconds"] if q.get("ok")
                                  else "건너뜀 — " + str(q.get("error"))[:90]))

    ok_count = sum(1 for x in samples if x.get("ok"))
    rep = {"kind": "히스토리메이커 보이스 비교 샘플", "version": _version(), "id": key,
           "created": now_text(), "text": text, "folder": dest, "paidWon": 0, "freeOnly": True,
           "okCount": ok_count, "samples": samples,
           "qwen3Status": qwen3_tts.status(s, probe=qwen3_probe) if qwen3_probe is not None else
           {"installed": bool(q.get("ok")), "message": q.get("note") or q.get("error") or ""},
           "logs": logs[-40:]}
    files = {"보이스비교.json": json.dumps(rep, ensure_ascii=False, indent=2).encode("utf-8"),
             "보이스비교.md": report_markdown(rep).encode("utf-8")}
    for sm in samples:
        if sm.get("ok") and sm.get("path") and os.path.isfile(sm["path"]):
            try:
                with open(sm["path"], "rb") as f:
                    files[sm["name"]] = f.read()
            except Exception:
                pass
    try:
        util.write_json(os.path.join(dest, "보이스비교.json"), rep)
        with open(os.path.join(dest, "보이스비교.md"), "w", encoding="utf-8") as f:
            f.write(report_markdown(rep))
    except Exception:
        pass
    gh = {"ok": False, "folder": "", "commit": "", "error": "", "files": []}
    if push:
        gh = push_preview(rep, files, settings=s, log=_log)
        rep["delivery"] = gh
        _log("깃허브 미리보기 배달: " + ("OK %s" % gh.get("folder") if gh.get("ok")
                                       else "실패 — " + str(gh.get("error"))[:100]))
    else:
        rep["delivery"] = gh
    if ok_count <= 0:
        msg = "보이스 샘플을 하나도 만들지 못했습니다 — " + " · ".join(
            str(x.get("error") or "")[:60] for x in samples if not x.get("ok"))
        return {"ok": False, "code": "no_sample", "error": msg, "message": msg,
                "batchId": key, "topics": [msg], "report": rep, "logs": logs}
    msg = "보이스 비교 샘플 완성 — %d개 (%s) · 추가 0원%s" % (
        ok_count, ", ".join(x["engine"] for x in samples if x.get("ok")),
        (" · " + gh.get("folder")) if gh.get("ok") else "")
    return {"ok": True, "code": "voice_sampled", "batchId": key, "message": msg,
            "topics": [msg], "report": rep, "delivery": gh, "logs": logs}
