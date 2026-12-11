# -*- coding: utf-8 -*-
"""4단계 — 성우 내레이션.

· 무료  : edge-tts (한국어 남성 다큐 성우, 기본 -12% · -8Hz)
· 유료  : ElevenLabs eleven_multilingual_v2 (stability .65 / similarity .75 / style .25)

문단별 음성을 만든 뒤 48kHz 모노 WAV로 규격을 통일해 이어 붙인다
(edge-tts 24kHz · ElevenLabs 44.1kHz를 섞어도 안전).
"""
import asyncio
import os
import re
from concurrent.futures import ThreadPoolExecutor

from . import eleven
from .util import ensure_dir, probe_duration, run, sha1_text


def split_paragraphs(text, limit=220):
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return [text] if text else []
    sents = re.split(r"(?<=[.!?。…])\s+", text)
    out, buf = [], ""
    for s in sents:
        if not s:
            continue
        if len(buf) + len(s) + 1 <= limit:
            buf = (buf + " " + s).strip()
        else:
            if buf:
                out.append(buf)
            if len(s) > limit:
                parts = re.split(r"(?<=[,])\s+", s)
                cur = ""
                for p in parts:
                    if len(cur) + len(p) + 1 <= limit:
                        cur = (cur + " " + p).strip()
                    else:
                        if cur:
                            out.append(cur)
                        cur = p
                buf = cur
            else:
                buf = s
    if buf:
        out.append(buf)
    return out


async def _tts_async(text, path, voice, rate, pitch):
    import edge_tts
    c = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    await c.save(path)


def tts(text, path, voice, rate, pitch, tries=3):
    last = None
    for i in range(tries):
        try:
            asyncio.run(_tts_async(text, path, voice, rate, pitch))
            if os.path.isfile(path) and os.path.getsize(path) > 800:
                return True
        except Exception as ex:
            last = ex
            import time
            time.sleep(1.5 * (i + 1))
    if last:
        raise RuntimeError("음성 생성 실패: %s" % str(last)[:150])
    return False


def _silence(path, seconds, ffmpeg):
    run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
         "anullsrc=r=48000:cl=mono", "-t", "%.3f" % seconds,
         "-c:a", "pcm_s16le", path], check=True)


def _to_wav(src, dst, ffmpeg):
    run([ffmpeg, "-v", "error", "-y", "-i", src, "-ar", "48000", "-ac", "1",
         "-c:a", "pcm_s16le", dst], check=True)


def _concat_wav(list_path, out_path, ffmpeg):
    run([ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", list_path,
         "-c:a", "pcm_s16le", out_path], check=True)


def build_narration(scenes, workdir, settings, log=print, progress=None, should_stop=None):
    """장면별 음성을 만들고 (파일, 길이) 목록을 돌려준다."""
    from .util import find_ffmpeg
    ffmpeg, ffprobe = find_ffmpeg(log)
    voice = settings.get("voice") or "ko-KR-InJoonNeural"
    rate = settings.get("rate") or "-4%"
    pitch = settings.get("pitch") or "-2Hz"
    engine = settings.get("voiceEngine") or "free"
    el_key = settings.get("elevenKey") or ""
    el_voice = settings.get("elevenVoiceId") or ""
    el_model = settings.get("elevenModel") or "eleven_multilingual_v2"
    if engine == "elevenlabs" and not (el_key and el_voice):
        log("ElevenLabs 키/Voice ID가 없어 무료 성우로 진행합니다")
        engine = "free"

    audio_dir = ensure_dir(os.path.join(workdir, "audio"))
    cache_dir = ensure_dir(os.path.join(workdir, ".tts_cache"))
    try:
        gap = max(0.2, min(2.0, float(settings.get("gap", 0.8))))
    except Exception:
        gap = 0.8
    sil = os.path.join(cache_dir, "_sil_empty.wav")
    if not os.path.isfile(sil):
        _silence(sil, 0.01, ffmpeg)

    paras = []               # (scene_idx, paragraph)
    for si, s in enumerate(scenes):
        for para in split_paragraphs(s["text"]):
            paras.append((si, para))

    def run_engine(eng):
        """(engine별 캐시 키, 생성 함수)로 모든 문단 준비 → [(scene_idx, wav)]"""
        tag = ("el|%s|%s|%s" % (el_voice, el_model, "0.65/0.75/0.25")) if eng == "elevenlabs" \
            else ("edge|%s|%s|%s" % (voice, rate, pitch))
        uniq = {}
        jobs = []
        for si, para in paras:
            key = sha1_text(para + "|" + tag)[:16]
            if key not in uniq:
                uniq[key] = {"key": key, "para": para,
                             "raw": os.path.join(cache_dir, key + ".raw.mp3"),
                             "wav": os.path.join(cache_dir, key + ".wav")}
            jobs.append((si, uniq[key]))
        todo = [u for u in uniq.values()
                if not (os.path.isfile(u["wav"]) and os.path.getsize(u["wav"]) > 2000)]
        log("%s 성우: 문단 %d개 (새로 생성 %d개, 나머지는 캐시)"
            % ("ElevenLabs" if eng == "elevenlabs" else "무료", len(jobs), len(todo)))
        done = [0]
        errors = []

        def work(u):
            if should_stop and should_stop():
                return
            para, raw, wav = u["para"], u["raw"], u["wav"]
            try:
                if eng == "elevenlabs":
                    eleven.tts(para, raw, el_key, el_voice, model=el_model)
                else:
                    tts(para, raw, voice, rate, pitch)
                _to_wav(raw, wav, ffmpeg)
                try:
                    os.remove(raw)
                except Exception:
                    pass
            except Exception as ex:
                errors.append(str(ex))
            finally:
                done[0] += 1
                if progress and done[0] % 3 == 0:
                    progress(int(60 * done[0] / max(1, len(todo))),
                             "성우 녹음 %d/%d" % (done[0], len(todo)))

        if todo:
            with ThreadPoolExecutor(max_workers=4) as ex:
                list(ex.map(work, todo))
        if errors:
            raise RuntimeError(errors[0])
        return jobs

    jobs = None
    if engine == "elevenlabs":
        try:
            jobs = run_engine("elevenlabs")
        except Exception as ex:
            if should_stop and should_stop():
                raise InterruptedError("사용자가 중지했습니다")
            log("ElevenLabs 실패 → 무료 성우로 전환합니다 (%s)" % str(ex)[:140])
            engine = "free"
    if jobs is None:
        jobs = run_engine("free")

    if progress:
        progress(62, "장면별 음성 이어 붙이는 중…")

    # 장면별 이어 붙이기
    scene_audio = []
    for si, s in enumerate(scenes):
        parts = [j for j in jobs if j[0] == si]
        if not parts:
            raise RuntimeError("내레이션이 비어 있는 장면이 있습니다: %s" % s.get("heading"))
        lst = os.path.join(audio_dir, "scene_%03d.txt" % (si + 1))
        with open(lst, "w", encoding="utf-8") as f:
            for j in parts:
                f.write("file '%s'\n" % os.path.abspath(j[1]["wav"]).replace("\\", "/"))
                f.write("file '%s'\n" % os.path.abspath(sil).replace("\\", "/"))
        out = os.path.join(audio_dir, "scene_%03d.wav" % (si + 1))
        _concat_wav(lst, out, ffmpeg)
        dur = probe_duration(out, ffprobe)
        scene_audio.append({"path": out, "duration": round(dur, 3), "text": s["text"]})
        if progress and si % 3 == 0:
            progress(62 + int(16 * si / max(1, len(scenes))), "음성 %d/%d" % (si + 1, len(scenes)))

    # 전체 내레이션 한 트랙 (장면 사이 0.8초 여백)
    gap_file = os.path.join(cache_dir, "_gap%03d.wav" % int(gap * 100))
    if not os.path.isfile(gap_file):
        _silence(gap_file, gap, ffmpeg)
    all_list = os.path.join(audio_dir, "all.txt")
    with open(all_list, "w", encoding="utf-8") as f:
        for i, a in enumerate(scene_audio):
            f.write("file '%s'\n" % os.path.abspath(a["path"]).replace("\\", "/"))
            if i < len(scene_audio) - 1:
                f.write("file '%s'\n" % os.path.abspath(gap_file).replace("\\", "/"))
    raw_full = os.path.join(audio_dir, "narration_raw.wav")
    _concat_wav(all_list, raw_full, ffmpeg)

    # 음량 정규화 (방송 기준 -14 LUFS)
    wav = os.path.join(audio_dir, "narration.wav")
    run([ffmpeg, "-v", "error", "-y", "-i", raw_full, "-af",
         "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "1", wav], check=True)
    total = sum(a["duration"] for a in scene_audio) + gap * (len(scene_audio) - 1)
    log("내레이션 완성: %d장면 · 약 %d분 %02d초 (%s)"
        % (len(scene_audio), int(total // 60), int(total % 60),
           "ElevenLabs" if engine == "elevenlabs" else "무료 edge-tts"))
    if progress:
        progress(100, "음성 완료")
    return {"scenes": scene_audio, "wav": wav, "duration": total, "ffmpeg": ffmpeg,
            "ffprobe": ffprobe, "engine": engine, "gap": gap}
