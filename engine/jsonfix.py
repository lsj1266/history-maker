# -*- coding: utf-8 -*-
"""깨진 JSON 자동 복구 (v2.2.3).

Gemini가 돌려주는 JSON은 가끔 아래처럼 조금씩 깨져서 온다.

  · ```json 코드블록 마커가 앞뒤에 붙어 있다
  · 문자열 안에 이스케이프하지 않은 큰따옴표가 있다  "그는 "안녕"이라고 말했다"
  · 문자열 안에 줄바꿈·탭이 그대로 들어 있다
  · 마지막 항목 뒤에 쉼표가 남아 있다 (trailing comma)
  · 작은따옴표로 키·값을 썼다  {'title': 'x'}
  · 주석(//, /* */)이나 파이썬 표기 None/True/False 가 섞여 있다
  · 답변이 잘려서 괄호가 닫히지 않았다

이 모듈은 위 경우를 순서대로 고쳐 json.loads() 를 다시 시도한다.
어떤 경우에도 해석하지 못하면 ValueError 를 올린다 (부르는 쪽이 재요청).

    from engine import jsonfix
    data = jsonfix.loads_loose(text)
"""
import json
import re

_FENCE = re.compile(r"```[ \t]*(?:json|JSON|javascript|js)?[ \t]*\r?\n?")
_LITERALS = (("None", "null"), ("True", "true"), ("False", "false"),
             ("NaN", "null"), ("undefined", "null"))


def strip_fences(text):
    """```json … ``` 마커를 걷어 낸다."""
    t = str(text or "")
    if "```" in t:
        t = _FENCE.sub("", t)
        t = t.replace("```", "")
    return t.strip()


def _slice_outer(text):
    """앞뒤 설명을 잘라 내고 첫 { 또는 [ 부터 마지막 } 또는 ] 까지만 남긴다."""
    t = str(text or "")
    starts = [i for i in (t.find("{"), t.find("[")) if i >= 0]
    if not starts:
        return t
    i = min(starts)
    j = max(t.rfind("}"), t.rfind("]"))
    if j > i:
        return t[i:j + 1]
    return t[i:]


def _repair(text):
    """한 번 훑으면서 문자열·주석·리터럴을 JSON 문법에 맞게 고친다."""
    t = str(text or "")
    out = []
    i = 0
    n = len(t)
    in_str = False
    quote = '"'
    esc = False
    while i < n:
        ch = t[i]
        if in_str:
            if esc:
                out.append(ch)
                esc = False
                i += 1
                continue
            if ch == "\\":
                out.append(ch)
                esc = True
                i += 1
                continue
            if ch == quote:
                # 이 따옴표가 문자열의 끝인지, 문자열 안에 잘못 들어온 따옴표인지 본다
                j = i + 1
                while j < n and t[j] in " \t\r\n":
                    j += 1
                nxt = t[j] if j < n else ""
                prev = t[i - 1] if i > 0 else ""
                if quote == "'":
                    # 작은따옴표 문자열은 큰따옴표 문자열로 바꿔 준다
                    closes = (nxt in (",", ":", "}", "]", "") or nxt == quote)
                    if closes:
                        out.append('"')
                        in_str = False
                    else:
                        out.append("\\'")
                    i += 1
                    continue
                if nxt == quote and prev not in "\"'\\":
                    # 닫는 따옴표가 중복된 경우("..."")
                    k = j + 1
                    while k < n and t[k] in " \t\r\n":
                        k += 1
                    after = t[k] if k < n else ""
                    if after in (",", ":", "}", "]", ""):
                        # 뒤 따옴표가 문자열을 닫는다 — 앞 따옴표는 글자 안 인용으로 살린다
                        out.append('\\"')
                        i += 1
                        continue
                    # 앞 따옴표가 닫고, 뒤 따옴표는 버린다
                    out.append('"')
                    in_str = False
                    i = j + 1
                    continue
                closes = (nxt in (",", ":", "}", "]", "") or nxt == quote and prev not in "\"'")
                if closes:
                    out.append('"')
                    in_str = False
                else:
                    out.append('\\"')
                i += 1
                continue
            if ch == "\n":
                out.append("\\n")
                i += 1
                continue
            if ch == "\r":
                out.append("\\r")
                i += 1
                continue
            if ch == "\t":
                out.append("\\t")
                i += 1
                continue
            if ord(ch) < 0x20:
                out.append("\\u%04x" % ord(ch))
                i += 1
                continue
            if ch == '"' and quote == "'":
                out.append('\\"')
                i += 1
                continue
            out.append(ch)
            i += 1
            continue

        # 문자열 밖
        if ch == "/" and i + 1 < n and t[i + 1] == "/":
            while i < n and t[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and t[i + 1] == "*":
            end = t.find("*/", i + 2)
            i = n if end < 0 else end + 2
            continue
        if ch in "\"'":
            in_str = True
            quote = ch
            out.append('"')          # 작은따옴표 문자열도 큰따옴표로 연다
            i += 1
            continue
        if ch.isalpha() or ch == "_":
            m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", t[i:])
            word = m.group(0) if m else ch
            for src, dst in _LITERALS:
                if word == src:
                    word = dst
                    break
            out.append(word)
            i += len(m.group(0)) if m else 1
            continue
        out.append(ch)
        i += 1

    s = "".join(out)
    if in_str:
        s += '"'
    # 남은 쉼표 정리: ,} ,] ,,  그리고 값 없이 콜론만 있는 경우
    s = re.sub(r",(\s*[}\]])", r"\1", s)
    s = re.sub(r",(\s*,)", r"\1", s)
    s = re.sub(r"(\{|\[)(\s*),", r"\1\2", s)
    return s


def _last_comma_outside_string(t):
    """문자열 밖에 있는 마지막 쉼표 위치 (잘린 JSON 을 자를 때 쓴다)."""
    in_str = False
    esc = False
    last = -1
    for i, ch in enumerate(t):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == ",":
            last = i
    return last


def _close_brackets(t):
    """잘린 JSON 의 괄호를 채워 본다 (성공할 수도 있는 후보를 차례로 돌려준다)."""
    stack = []
    in_str = False
    esc = False
    for ch in t:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            stack.append(ch)
        elif ch in "}]" and stack:
            stack.pop()
    pair = {"{": "}", "[": "]"}
    tail = "".join(pair[c] for c in reversed(stack))
    if not tail:
        return []
    cands = []
    if not in_str:
        cands.append(t + tail)
        cut = _last_comma_outside_string(t)
        if cut > 0:
            cands.append(t[:cut] + tail)
    return cands


def loads_loose(text):
    """깨진 JSON 문자열 → dict/list. 해석할 수 없으면 ValueError."""
    if isinstance(text, (dict, list)):
        return text
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("빈 응답입니다")
    # 1) 그대로
    try:
        return json.loads(raw)
    except Exception:
        pass
    # 2) 코드블록·앞뒤 설명 제거 후 그대로
    base = _slice_outer(strip_fences(raw))
    try:
        return json.loads(base)
    except Exception:
        pass
    # 3) 문자열 복구 (한 번, 두 번)
    fixed = _repair(base)
    for cand in (fixed, _repair(fixed)):
        try:
            return json.loads(cand)
        except Exception:
            pass
    # 4) 잘린 JSON 이면 괄호를 채운다
    for cand in (base, fixed):
        for closed in _close_brackets(cand):
            try:
                return json.loads(closed)
            except Exception:
                continue
    raise ValueError("JSON을 해석하지 못했습니다: %s" % raw[:160].replace("\n", " "))


def loads_or(text, default=None):
    """해석 실패해도 예외 없이 default 를 돌려주는 판."""
    try:
        return loads_loose(text)
    except Exception:
        return default
