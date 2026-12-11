# -*- coding: utf-8 -*-
"""공통 도구: 경로, 설정, 로그, ffmpeg 탐색/설치, 실행."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(BASE, "tools")
OUTPUT_ROOT = os.path.join(BASE, "영상")
SETTINGS_PATH = os.path.join(BASE, "설정.json")

UA = "HistoryMaker/2.2 (personal offline history documentary tool; python-urllib) python-urllib/3.12"
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def ensure_dir(p):
    os.makedirs(p, exist_ok=True)
    return p


def safe_name(s, limit=60):
    s = re.sub(r"[\\/:*?\"<>|\r\n\t]", " ", str(s))
    s = re.sub(r"\s+", " ", s).strip().strip(".")
    return (s or "영상")[:limit]


def sha1_text(t):
    return hashlib.sha1(t.encode("utf-8")).hexdigest()


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}


def write_json(path, data):
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), prefix=".tmp_", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


# ---------------------------------------------------------------- 설정
DEFAULT_SETTINGS = {
    # 무료 키: 대본·주제 추천 (gemini-*-flash, generateContent)
    "geminiKeys": [],
    # 유료 키: 그림(Nano Banana)·오프닝 영상(Omni Flash) 전용. 무료 키와 절대 섞지 않는다.
    "paidGeminiKey": "",
    "imageEngine": "free",        # free | nano3 | flash
    "imageFallback": True,        # 유료 그림 실패 → 위키백과 사진
    "veoOpening": False,          # 오프닝 움직이는 영상 (유료)
    "voiceEngine": "free",        # free | elevenlabs
    "elevenKey": "",
    "elevenVoiceId": "",
    "elevenModel": "eleven_multilingual_v2",
    "voice": "ko-KR-InJoonNeural",
    "rate": "-4%",
    "pitch": "-2Hz",
    "bgmVolume": 0.11,
    "sceneSec": 12,
    # v2.1 완전 자동 모드 — 마지막으로 고른 값 기억
    "autoCount": 1,
    "autoAction": "local",
    "autoInterval": 1,
    "autoHour": 10,
    # 자동 업데이트 (원격 version.json 확인 → 새 버전이면 자동 적용·재기동)
    "autoUpdate": True,
    # v2.2 원격 명령 (로이가 cmd 브랜치에 올린 remote_cmd.json → 이 PC에서 실행, 0원)
    "remoteCmd": True,
    # v2.2.1 바탕화면 바로가기 생성 여부 (한 번만 만든다)
    "shortcutCreated": False,
    # v2.2.2 색깔 아이콘(.ico)을 바로가기에 적용한 버전 — 낡으면 한 번 갱신
    "shortcutIconVersion": "",
}

ENGINES = ("free", "nano3", "flash")
VOICES = ("free", "elevenlabs")
PACES = (18, 12, 8)


def load_settings():
    s = dict(DEFAULT_SETTINGS)
    s.update(read_json(SETTINGS_PATH, {}) or {})
    if isinstance(s.get("geminiKeys"), str):
        s["geminiKeys"] = [k.strip() for k in re.split(r"[\n,;]+", s["geminiKeys"]) if k.strip()]
    s["geminiKeys"] = [k.strip() for k in (s.get("geminiKeys") or []) if k and k.strip()]
    for k in ("paidGeminiKey", "elevenKey", "elevenVoiceId", "elevenModel", "voice"):
        if s.get(k) is None:
            s[k] = ""
    if s.get("imageEngine") not in ENGINES:
        s["imageEngine"] = "free"
    if s.get("voiceEngine") not in VOICES:
        s["voiceEngine"] = "free"
    try:
        sc = int(s.get("sceneSec", 12))
    except Exception:
        sc = 12
    s["sceneSec"] = sc if sc in PACES else 12
    s["veoOpening"] = bool(s.get("veoOpening"))
    s["autoUpdate"] = bool(s.get("autoUpdate", True))
    s["remoteCmd"] = bool(s.get("remoteCmd", True))
    s["shortcutCreated"] = bool(s.get("shortcutCreated", False))
    s["shortcutIconVersion"] = str(s.get("shortcutIconVersion") or "")
    s["imageFallback"] = bool(s.get("imageFallback", True))
    try:
        s["bgmVolume"] = float(s.get("bgmVolume", 0.11))
    except Exception:
        s["bgmVolume"] = 0.11
    try:
        ac = int(s.get("autoCount", 1))
    except Exception:
        ac = 1
    s["autoCount"] = ac if ac in (1, 3, 5) else 1
    if s.get("autoAction") not in ("local", "unlisted", "scheduled"):
        s["autoAction"] = "local"
    try:
        ai = int(s.get("autoInterval", 1))
    except Exception:
        ai = 1
    s["autoInterval"] = ai if ai in (1, 2, 3) else 1
    try:
        ah = int(s.get("autoHour", 10))
    except Exception:
        ah = 10
    s["autoHour"] = ah if 0 <= ah <= 23 else 10
    return s


def save_settings(s):
    write_json(SETTINGS_PATH, s)


def mask_key(k):
    k = str(k)
    return (k[:6] + "…" + k[-4:]) if len(k) > 12 else "…"


# ---------------------------------------------------------------- 로그
class Logger:
    def __init__(self, sink=None):
        self.sink = sink
        self.lines = []

    def __call__(self, msg):
        line = time.strftime("%H:%M:%S ") + str(msg)
        self.lines.append(line)
        if len(self.lines) > 400:
            self.lines = self.lines[-400:]
        if self.sink:
            try:
                self.sink(line)
            except Exception:
                pass
        try:
            print(line, flush=True)
        except Exception:
            pass


# ---------------------------------------------------------------- 실행
def run(cmd, cwd=None, log=None, timeout=None, check=False, env=None):
    if log:
        log("$ " + " ".join(str(c) for c in cmd[:8]) + (" …" if len(cmd) > 8 else ""))
    e = dict(os.environ)
    if env:
        e.update(env)
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                       encoding="utf-8", errors="replace", env=e)
    if p.returncode != 0:
        tail = (p.stderr or p.stdout or "")[-1200:]
        if log:
            log("! 종료코드 %s: %s" % (p.returncode, tail.replace("\n", " ")[-400:]))
        if check:
            raise RuntimeError("명령 실패: %s" % tail[-600:])
    return p


def popen(cmd, cwd=None, env=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    return subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", env=e,
                            bufsize=1)


def probe_duration(path, ffprobe="ffprobe"):
    try:
        p = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", path],
                           capture_output=True, text=True, timeout=60)
        return float((p.stdout or "0").strip().splitlines()[0])
    except Exception:
        return 0.0


# ---------------------------------------------------------------- ffmpeg
def _ffmpeg_candidates():
    cands = []
    if os.environ.get("FFMPEG_BIN"):
        cands.append(os.environ["FFMPEG_BIN"])
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    for sub in ("ffmpeg/bin", "ffmpeg", "bin"):
        cands.append(os.path.join(TOOLS, sub, exe))
    w = shutil.which("ffmpeg")
    if w:
        cands.append(w)
    return cands


def find_ffmpeg(log=None):
    """(ffmpeg, ffprobe) 경로. 없으면 자동으로 0원 정적 빌드를 내려받는다."""
    for c in _ffmpeg_candidates():
        if c and os.path.isfile(c):
            d = os.path.dirname(c)
            fp = os.path.join(d, "ffprobe.exe" if os.name == "nt" else "ffprobe")
            return c, (fp if os.path.isfile(fp) else "ffprobe")
    ff = download_ffmpeg(log)
    if ff:
        return ff
    raise RuntimeError("ffmpeg를 찾지 못했습니다. 자동 설치도 실패했습니다. "
                       "https://www.gyan.dev/ffmpeg/builds/ 에서 받아 tools\\ffmpeg\\bin 에 넣어 주세요.")


def download_ffmpeg(log=None):
    if os.name != "nt":
        return None
    dest = os.path.join(TOOLS, "ffmpeg")
    ensure_dir(dest)
    urls = [
        "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
        "https://github.com/BtbN/FFmpeg-Builds/releases/latest/download/ffmpeg-master-latest-win64-gpl.zip",
    ]
    zpath = os.path.join(TOOLS, "ffmpeg_download.zip")
    for url in urls:
        try:
            if log:
                log("ffmpeg가 없어 자동으로 내려받습니다 (약 100MB, 1회만)…")
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as r, open(zpath, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                got = 0
                last = 0
                while True:
                    chunk = r.read(1024 * 512)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    if log and total and got - last > total / 10:
                        last = got
                        log("  … %d%%" % int(got * 100 / total))
            with zipfile.ZipFile(zpath) as z:
                for n in z.namelist():
                    base = os.path.basename(n)
                    if base in ("ffmpeg.exe", "ffprobe.exe"):
                        with z.open(n) as src, open(os.path.join(dest, base), "wb") as out:
                            shutil.copyfileobj(src, out)
            try:
                os.remove(zpath)
            except Exception:
                pass
            ff = os.path.join(dest, "ffmpeg.exe")
            fp = os.path.join(dest, "ffprobe.exe")
            if os.path.isfile(ff):
                if log:
                    log("ffmpeg 준비 완료: " + ff)
                return ff, (fp if os.path.isfile(fp) else "ffprobe")
        except Exception as ex:
            if log:
                log("ffmpeg 내려받기 실패(%s): %s" % (url.split("/")[2], ex))
    return None


_VER = {}


def ffmpeg_version(ffmpeg):
    if ffmpeg in _VER:
        return _VER[ffmpeg]
    v = (0, 0)
    try:
        p = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, timeout=30)
        m = re.search(r"ffmpeg version n?(\d+)\.(\d+)", p.stdout or "")
        if m:
            v = (int(m.group(1)), int(m.group(2)))
    except Exception:
        pass
    _VER[ffmpeg] = v
    return v


def filter_script_args(ffmpeg, path):
    """ffmpeg 버전에 맞는 필터 스크립트 인자."""
    v = ffmpeg_version(ffmpeg)
    if v >= (7, 0):
        return ["-/filter_complex", path]
    return ["-filter_complex_script", path]
