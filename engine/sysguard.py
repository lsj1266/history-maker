# -*- coding: utf-8 -*-
"""v2.3.15 — 0원 로컬 AI 도구(Whisper·Real-ESRGAN) 공용 안전 가드.

· 남은 메모리 확인(CPU 4GB PC에서도 안전하게 동작·부족하면 건너뜀)
· pip 자동 설치(시간 제한 · 실패해도 예외를 던지지 않음)
· 오래 걸리는 호출을 데몬 스레드 + 시간 제한으로 감싸 제작이 멈추지 않게 함
"""
import ctypes
import importlib
import os
import subprocess
import sys
import threading
import time


def _linux_meminfo():
    out = {}
    try:
        with open("/proc/meminfo", encoding="utf-8", errors="replace") as f:
            for line in f:
                k, _, v = line.partition(":")
                v = v.strip().split()
                if v and v[0].isdigit():
                    out[k.strip()] = int(v[0]) / 1024.0 / 1024.0   # GB
    except Exception:
        pass
    return out


def mem_available_gb():
    """지금 쓸 수 있는 메모리(GB). 모르면 넉넉하다고(4.0) 본다."""
    try:
        info = _linux_meminfo()
        if "MemAvailable" in info:
            return float(info["MemAvailable"])
    except Exception:
        pass
    try:
        if os.name == "nt":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return float(st.ullAvailPhys) / (1024.0 ** 3)
    except Exception:
        pass
    try:
        import shutil
        page = os.sysconf("SC_AVPHYS_PAGES")
        size = os.sysconf("SC_PAGE_SIZE")
        return float(page * size) / (1024.0 ** 3)
    except Exception:
        pass
    return 4.0


def total_mem_gb():
    try:
        info = _linux_meminfo()
        if "MemTotal" in info:
            return float(info["MemTotal"])
    except Exception:
        pass
    if os.name == "nt":
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return float(st.ullTotalPhys) / (1024.0 ** 3)
        except Exception:
            pass
    return mem_available_gb()


def has_module(name):
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        try:
            importlib.import_module(name)
            return True
        except Exception:
            return False


def install_allowed():
    """시험(unittest) 안에서는 자동 설치를 하지 않는다 — 실제 프로그램만 설치한다."""
    if str(os.environ.get("HM_AUTO_INSTALL") or "") == "0":
        return False
    if "unittest" in sys.modules:
        return False
    return True


def pip_install(args, timeout=300, log=None):
    """pip 설치(시간 제한). 성공하면 True. 실패·시간 초과는 False(예외 없음)."""
    cmd = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    cmd += list(args)
    try:
        if log:
            log("자동 설치 시도: %s" % " ".join(list(args)[:3]))
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=max(10, int(timeout)))
        return True
    except Exception as ex:
        if log:
            log("자동 설치 실패(%s): %s" % (" ".join(list(args)[:2]), str(ex)[:100]))
        return False


def call_with_timeout(fn, timeout, default=None):
    """fn() 을 데몬 스레드에서 실행하고 timeout 초까지 기다린다.

    돌려주는 값: (끝났는가, 결과). 시간 초과·오류면 (False, default).
    """
    box = {"done": False, "result": default, "error": None}

    def _run():
        try:
            box["result"] = fn()
        except Exception as ex:
            box["error"] = ex
        finally:
            box["done"] = True

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(max(0.1, float(timeout)))
    if not box["done"]:
        return False, default
    return True, box["result"]


def run_async(fn, name="hm-ai-tool"):
    """오래 걸리는 설치·준비를 백그라운드 데몬으로 — 제작을 막지 않는다."""
    t = threading.Thread(target=fn, name=name, daemon=True)
    t.start()
    return t
