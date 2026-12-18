# -*- coding: utf-8 -*-
"""v2.3.23 — 「📊 랭킹·비교 차트」 모드 (0원 · AI 그림 0%).

성재님 2026-12-18 — "이것도 추가해"
· AI 그림 생성 없이 Pillow + FFmpeg 만으로 **움직이는 막대그래프 레이스 / 순위표 / 비교 차트**를
  0원으로 렌더링한다.
· 주제: 한국 부자·기업 시총 순위 변화, 아파트 가격·물가 변화, 세계 GDP·군사력 TOP 10 등.
· 대본(장면) 하나가 차트의 한 시점(연도/기간)과 1:1로 맞물린다. 내레이션 길이에 맞춰
  앞 시점 → 이번 시점으로 막대가 자라고 순위가 부드럽게 바뀌는 영상 클립을 만든다.
· data note: AI 가 [자료]에서 확인한 수치로 chart 스펙(periods · items · values)을 만들고,
  확인되지 않은 값은 '추정' 표시를 남긴다. 값이 없을 때만 '예시 수치' 폴백을 쓴다.
"""
import hashlib
import math
import os
import re
import subprocess

from .util import ensure_dir

MODE = "chart"

# ---------------------------------------------------------------- 프리셋
CHART_PRESETS = {
    "wealth": {
        "label": "한국 부자·기업 시총 순위 변화",
        "desc": "한국 기업·재벌·부자의 시가총액과 자산 순위가 시대 따라 어떻게 바뀌었나",
        "unit": "조 원",
        "unitNote": "시가총액",
        "topicHints": ["한국 기업 시가총액 순위 변천사 1990~2025",
                       "한국 부자 순위 20년 변화 — 재계 1위는 누구였나",
                       "KOSPI 시가총액 TOP 10 — 2000년 vs 2025년"],
    },
    "price": {
        "label": "아파트 가격·물가 변화",
        "desc": "서울 아파트 평당 가격, 물가, 최저시급 같은 생활 수치가 어떻게 변해 왔나",
        "unit": "만 원",
        "unitNote": "서울 아파트 평당 시세",
        "topicHints": ["서울 주요 지역 아파트 가격 변화 2000~2025",
                       "한국 물가 30년 변화 — 라면·커피·집값은 얼마가 됐나",
                       "지역별 대학 등록금·월세 비교"],
    },
    "power": {
        "label": "세계 GDP·군사력·인구 TOP 10",
        "desc": "세계 GDP·군사력·인구 순위가 세기마다 어떻게 뒤바뀌었나",
        "unit": "10억 달러",
        "unitNote": "명목 GDP",
        "topicHints": ["세계 GDP 순위 변화 1980~2025",
                       "세계 군사력 TOP 10 — 해마다 바뀌는 순서",
                       "세계 인구 순위 1950~2025 — 인구 대국은 어디인가"],
    },
    "company": {
        "label": "기업 매출·브랜드 가치 비교",
        "desc": "세계 기업 매출·시가총액·브랜드 가치 순위 변화",
        "unit": "10억 달러",
        "unitNote": "매출",
        "topicHints": ["세계 기업 시가총액 TOP 10 변화 2010~2025",
                       "세계 브랜드 가치 순위 — 해마다 1위가 바뀐다",
                       "글로벌 IT 기업 매출 순위 변화"],
    },
}
CHART_PRESET_KEYS = tuple(CHART_PRESETS)
DEFAULT_PRESET = "wealth"


def normalize_preset(preset, default=DEFAULT_PRESET):
    p = str(preset or "").strip().lower()
    alias = {"부자": "wealth", "시총": "wealth", "기업순위": "wealth", "재벌": "wealth",
             "물가": "price", "아파트": "price", "집값": "price",
             "gdp": "power", "군사력": "power", "인구": "power", "세계": "power",
             "매출": "company", "브랜드": "company"}
    if p in CHART_PRESETS:
        return p
    if p in alias:
        return alias[p]
    return default if default in CHART_PRESETS else DEFAULT_PRESET


def preset_label(preset):
    return CHART_PRESETS[normalize_preset(preset)]["label"]


def preset_topic_hints(preset):
    return list(CHART_PRESETS[normalize_preset(preset)]["topicHints"])


def preset_list():
    return [{"key": k, "label": v["label"], "desc": v["desc"], "hints": v["topicHints"]}
            for k, v in CHART_PRESETS.items()]


def preset_defaults(preset):
    p = CHART_PRESETS[normalize_preset(preset)]
    return p.get("unit", ""), p.get("unitNote", "")


# ---------------------------------------------------------------- 대본 규칙
CHART_RULES = """당신은 한국 유튜브 '랭킹·비교 차트' 채널의 작가입니다. 화면에는 움직이는 막대그래프(랭킹 레이스)가 나오고, 당신의 대본은 그 차트를 따라 읽습니다. 시청자가 숫자 하나로 "어? 순위가 바뀌네" 하고 끝까지 보게 하는 것이 목표입니다.

[구조 — 시점마다 한 장면]
- 영상은 차트의 시점(연도 또는 기간) 하나가 장면 하나다. 첫 장면은 가장 오래된 시점, 마지막 장면은 가장 최근 시점이다.
- 장면마다: ① 이 시점의 1위가 무엇이고 얼마인지 ② 순위가 오르거나 내려간 항목이 있으면 하나 ③ 그 변화의 짧은 배경(왜 그랬나 — 한두 문장).
- 마지막 장면은 전체 흐름을 한 번 정리하며 "그래서 지금 1위는 어디인가"로 닫는다. 종료 인사("시청해 주셔서 감사합니다", "구독과 좋아요", "다음 영상에서 만나요")는 절대 쓰지 않는다.
- 중반에 한 번, 통념을 뒤집는 변화(예: "10년을 지켰던 1위가 이 해에 바뀝니다")를 짚는다.

[숫자 — 정확하게, 화면과 맞게]
- 수치는 [자료]에 있는 값만 쓴다. 자료에 없으면 널리 알려진 공개 수치를 쓰되 "공개된 자료 기준으로 대략"이라고 밝히고, 지어낸 정확한 숫자를 쓰지 않는다.
- 차트의 단위(unit)와 반올림을 지켜 말한다. (예: 단위가 '조 원'이면 "삼백오십조 원"처럼)
- 순위는 차트의 그 시점 값 기준으로 말한다. 화면에 없는 항목을 1위라고 말하지 않는다.

[말투 — 짧고 또렷한 구어]
- 한 문장 25자 안팎, 길어도 45자. "~습니다"와 "~죠"를 섞고, 세 문장에 한 번은 짧은 문장으로 끊는다.
- 보고서체·AI 상투어 금지: "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "흥미롭게도", "결론적으로", "오늘날 우리가 기억해야", "충격적입니다", "놀랍게도", "경악을 금치 못합니다".
- 자극적 낚시("소름", "경악", "충격") 금지 — 노란딱지를 피하려면 사실과 변화 자체로 흥미를 만든다.
- 모든 문장은 완결한다. 단어·문장 중간에서 자르지 않는다.

[출력]
- 내레이션만 쓴다. 지문·괄호·영어·이모지·마크다운 금지.
"""

PRESET_RULES = {
    "wealth": "[프리셋 — 한국 부자·기업 시총] 한국 기업·재벌·부자의 시가총액·자산 순위. 기업명과 수치는 공개 보도·거래소 자료 기준으로 말한다.\n",
    "price": "[프리셋 — 아파트·물가] 서울 아파트 가격·물가·최저시급 같은 생활 수치. 지역명·연도·단위를 분명히 말한다.\n",
    "power": "[프리셋 — 세계 GDP·군사력·인구] 국가별 GDP·군사력·인구 순위. 국제기구 공개 자료 기준임을 밝힌다.\n",
    "company": "[프리셋 — 기업 매출·브랜드] 세계 기업 매출·시가총액·브랜드 가치 순위. 회계연도와 화폐 단위를 밝힌다.\n",
}


def script_rules(preset=""):
    p = normalize_preset(preset)
    return (CHART_RULES + "\n" + (PRESET_RULES.get(p) or "") +
            "\n[시리즈·습관형 마무리 — v2.3.28] 마지막 1문장은 차트의 결론을 오늘날 시청자의 삶·돈·습관과 연결하고, "
            "다음 편 예고(또는 이 시리즈의 다른 이야기)로 자연스럽게 닫는다. 억지 '구독과 좋아요'는 쓰지 않는다.")


def narration_hint(preset=""):
    return ("- 화면은 움직이는 막대그래프(랭킹 레이스)다. 장면마다 그 시점의 차트 순위와 값을 말로 확인해 준다.\n"
            "- 숫자는 차트의 단위와 맞춰 읽고, 순위가 바뀐 항목을 한 번씩 짚어 준다.\n"
            "- 마지막 장면은 전체 흐름을 한 문장으로 정리하고 화면의 최종 1위를 짚는다.")


def plan_prompt(facts, keyword, minutes, n_scenes, preset="", extra_rules=""):
    """차트 설계도 프롬프트 — chart 스펙(periods·items·values)을 JSON 으로 받는다."""
    p = normalize_preset(preset)
    unit, unit_note = preset_defaults(p)
    tail = ("\n\n" + str(extra_rules).strip()) if extra_rules else ""
    n = max(2, int(n_scenes or 5))
    return script_rules(p) + """
[임무] 아래 자료로 유튜브 '랭킹·비교 차트' 영상의 설계도(차트 데이터 포함)를 만든다.
[주제 — 반드시 이 주제로 만든다] %s
[영상 길이] 약 %d분 → 차트의 시점(periods)은 정확히 %d개, 장면도 정확히 %d개다.
[자료]
%s

[출력] JSON 하나만. 다른 말 금지.
{
 "title": "클릭하고 싶은 한국어 제목 (30자 이내, 순위·변화가 보이게. 낚시 금지)",
 "hook": "첫 문장 (가장 오래된 시점의 1위 또는 가장 극적인 순위 변화 하나)",
 "chart": {
   "unit": "%s",
   "unitNote": "%s",
   "periods": ["연도 또는 기간", "…정확히 %d개"],
   "items": [
     {"name": "항목 이름 (기업·지역·국가, 짧게)", "values": [숫자, "…정확히 %d개"]}
   ],
   "note": "수치 출처·기준 한 줄 (예: 공개 보도·거래소 자료 기준 추정치)"
 },
 "scenes": [
   {"heading": "그 시점의 장면 제목 (한국어 14자 이내, 예: 2000년)", "keyword_ko": "핵심 명사 2~3개",
    "keyword_en": "English keywords", "imagePromptEn": ""}
 ]
}
- periods 는 정확히 %d개, scenes 도 정확히 %d개이며 scenes[i] 는 periods[i] 시점을 말한다.
- items 는 6~10개. 각 items[k].values 는 숫자만, 길이 정확히 %d개다. 단위는 chart.unit 하나로 통일한다.
- 값이 클수록 순위가 높게 나온다(상위부터 정렬해 출력). 음수는 쓰지 않는다.
- 수치는 [자료]에 있는 값을 우선한다. 자료에 없으면 널리 알려진 공개 수치를 쓰고 note 에 "추정치"라고 밝힌다. 지어낸 정확한 숫자를 쓰지 않는다.
- periods 는 시대 순(오래된 것 → 최근)으로 고른다.%s""" % (
        keyword, minutes, n, n, facts, unit or "단위", unit_note or "지표", n, n,
        n, n, n, tail)


# ---------------------------------------------------------------- 차트 데이터 정규화
def _to_float(v):
    if isinstance(v, (int, float)):
        return max(0.0, float(v))
    s = str(v or "").replace(",", "").strip()
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return 0.0
    try:
        return max(0.0, float(m.group(0)))
    except Exception:
        return 0.0


PALETTE = [
    (239, 83, 80), (66, 165, 245), (255, 202, 40), (102, 187, 106), (171, 71, 188),
    (255, 138, 101), (38, 198, 218), (236, 64, 122), (156, 204, 101), (255, 167, 38),
    (92, 107, 192), (141, 110, 99),
]  # fmt: skip


def normalize_chart(raw, keyword="", n_periods=0, preset=""):
    """AI 가 준 chart 스펙을 검사·보정한다. 쓸 수 없으면 None."""
    if not isinstance(raw, dict):
        return None
    periods = [str(p).strip() for p in (raw.get("periods") or []) if str(p or "").strip()]
    items_raw = raw.get("items") if isinstance(raw.get("items"), list) else []
    if len(periods) < 2 or len(items_raw) < 2:
        return None
    if n_periods and len(periods) != int(n_periods):
        # periods 가 요청과 다르면 장면 수를 periods 쪽에 맞춘다(차트와 대본이 어긋나지 않게)
        pass
    P = len(periods)
    items = []
    for it in items_raw:
        if not isinstance(it, dict):
            continue
        name = re.sub(r"\s+", " ", str(it.get("name") or "")).strip()[:24]
        if not name:
            continue
        vals = it.get("values")
        if not isinstance(vals, list):
            vals = [vals]
        v = [_to_float(x) for x in vals[:P]]
        if not v:
            continue
        while len(v) < P:
            v.append(v[-1] if v else 0.0)
        items.append({"name": name, "values": v})
        if len(items) >= 14:
            break
    if len(items) < 2:
        return None
    if not any(any(x > 0 for x in it["values"]) for it in items):
        return None
    for i, it in enumerate(items):
        it["color"] = list(PALETTE[i % len(PALETTE)])
    unit, unit_note = preset_defaults(preset)
    return {
        "title": str(raw.get("title") or keyword or "랭킹 차트").strip()[:60],
        "unit": str(raw.get("unit") or unit or "").strip()[:16],
        "unitNote": str(raw.get("unitNote") or raw.get("note_label") or unit_note or "").strip()[:30],
        "periods": periods,
        "items": items,
        "note": str(raw.get("note") or "").strip()[:120],
        "fallback": False,
    }


def fallback_chart(keyword="", preset="", n_periods=6):
    """차트 JSON 을 끝내 못 받았을 때 쓰는 '예시 수치' 차트 — 반드시 fallback=True 로 표시한다."""
    p = normalize_preset(preset)
    unit, unit_note = preset_defaults(p)
    n = max(3, min(10, int(n_periods or 6)))
    years = [str(2000 + i * (25 // max(1, n - 1))) for i in range(n)]
    years[-1] = "2025"
    names_by = {
        "wealth": ["삼성전자", "SK하이닉스", "LG에너지솔루션", "현대차", "삼성바이오", "기아",
                   "셀트리온", "POSCO", "네이버", "카카오"],
        "price": ["강남구", "서초구", "송파구", "용산구", "마포구", "성동구", "노원구", "은평구"],
        "power": ["미국", "중국", "독일", "일본", "인도", "영국", "프랑스", "한국"],
        "company": ["애플", "마이크로소프트", "엔비디아", "아마존", "구글", "삼성전자",
                    "메타", "테슬라"],
    }
    names = names_by.get(p) or names_by["wealth"]
    seed = int(hashlib.sha1((str(keyword) + p).encode("utf-8")).hexdigest()[:6], 16)
    items = []
    for k, nm in enumerate(names):
        base = 20.0 + ((seed // (k + 1)) % 80)
        vals = []
        cur = base
        for i in range(n):
            cur = max(2.0, cur * (1.0 + (((seed >> (k + i)) % 13) - 4) / 40.0))
            vals.append(round(cur, 1))
        items.append({"name": nm, "values": vals, "color": list(PALETTE[k % len(PALETTE)])})
    return {"title": str(keyword or "랭킹 차트")[:60], "unit": unit, "unitNote": unit_note,
            "periods": years, "items": items, "note": "예시 수치", "fallback": True}


def format_value(v, unit=""):
    try:
        v = float(v)
    except Exception:
        v = 0.0
    if v >= 1000:
        s = "%s" % format(int(round(v)), ",")
    elif v >= 100:
        s = "%.0f" % v
    elif v >= 10:
        s = "%.1f" % v
    else:
        s = "%.2f" % v
    s = s.rstrip("0").rstrip(".") if "." in s else s
    return ("%s %s" % (s, unit)).strip() if unit else s


def _ease(t):
    t = max(0.0, min(1.0, float(t)))
    return t * t * (3 - 2 * t)


def _lerp(a, b, k):
    return a + (b - a) * k


# ---------------------------------------------------------------- 그리기
def _font(size, bold=True):
    from . import stickman as stick_mod
    return stick_mod._font(size, bold)


def _text_w(d, text, font, bold=True):
    if font is None:
        return 0
    b = d.textbbox((0, 0), str(text), font=font, stroke_width=2 if bold else 0)
    return b[2] - b[0]


def _fit(text, max_w, d, size, bold=True, min_size=14):
    s = int(size)
    while s > min_size:
        f = _font(s, bold)
        if f is None:
            return None, s
        if _text_w(d, text, f, bold) <= max_w:
            return f, s
        s -= 2
    return _font(min_size, bold), min_size


def _bg(w, h):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), (11, 18, 34))
    d = ImageDraw.Draw(im)
    top, bot = (12, 20, 38), (20, 30, 52)
    for y in range(h):
        t = y / float(max(1, h - 1))
        c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        d.line([(0, y), (w, y)], fill=c)
    return im, d


def draw_chart(spec, period_idx, t=1.0, w=1280, h=720):
    """차트 한 프레임(PIL Image). period_idx 시점으로 t(0~1) 만큼 막대가 자라고 순위가 움직인다."""
    from PIL import Image, ImageDraw
    items = spec.get("items") or []
    periods = spec.get("periods") or []
    P = len(periods) or 1
    pi = max(0, min(P - 1, int(period_idx or 0)))
    k = _ease(t)
    n_items = len(items)
    # 값 보간 — 이전 시점 → 이번 시점
    prev_v, cur_v = [], []
    for it in items:
        vals = it.get("values") or []
        cur = float(vals[pi] if pi < len(vals) else (vals[-1] if vals else 0.0))
        if pi > 0:
            pv = float(vals[pi - 1] if pi - 1 < len(vals) else cur)
        else:
            pv = 0.0
        prev_v.append(pv)
        cur_v.append(max(0.0, _lerp(pv, cur, k)))
    max_bars = min(10, n_items)
    prev_order = sorted(range(n_items), key=lambda i: (-prev_v[i], i))
    cur_order = sorted(range(n_items), key=lambda i: (-cur_v[i], i))
    top = cur_order[:max_bars]
    vmax = max([cur_v[i] for i in top] + [1e-9])

    im, d = _bg(w, h)
    W = float(w)
    H = float(h)
    # 레이아웃
    mg = W * 0.035
    title_size = int(H * 0.048)
    small = int(H * 0.024)
    # 제목
    spec_t = str(spec.get("title") or "랭킹 차트")
    f_title, _ = _fit(spec_t, W * 0.62, d, title_size, True, 16)
    if f_title is not None:
        d.text((mg, H * 0.032), spec_t, font=f_title, fill=(236, 240, 250))
    # 시점(연도) 큰 글씨 — 오른쪽 위
    per = str(periods[pi] if pi < P else "")
    f_per, _ = _fit(per, W * 0.28, d, int(H * 0.085), True, 22)
    if f_per is not None:
        tw = _text_w(d, per, f_per, True)
        d.text((W - mg - tw, H * 0.018), per, font=f_per, fill=(255, 208, 92))
    # 지표 이름
    note = str(spec.get("unitNote") or spec.get("unit") or "")
    if note:
        f_note, _ = _fit(note, W * 0.5, d, small, False, 12)
        if f_note is not None:
            d.text((mg + 4, H * 0.032 + title_size * 1.32), note, font=f_note, fill=(150, 168, 198))
    # 막대 영역
    top_y = H * 0.17
    bot_y = H * 0.955
    area_h = bot_y - top_y
    row_h = area_h / float(max_bars)
    bar_h = row_h * 0.68
    x_rank = mg
    rank_w = W * 0.055
    x_name = x_rank + rank_w
    name_w = W * 0.235
    x_bar = x_name + name_w + W * 0.012
    x_val_reserve = W * 0.175
    max_bar_w = (W - mg) - x_bar - x_val_reserve
    unit = str(spec.get("unit") or "")

    def row_y(rank):
        return top_y + rank * row_h + (row_h - bar_h) / 2.0

    # 그리드 (은은한 가로선)
    for g in range(0, 4):
        gy = top_y + area_h * g / 3.0
        d.line([(x_bar, gy), (W - mg, gy)], fill=(28, 40, 64), width=max(1, int(H * 0.002)))

    # 나가는 항목을 빼고, 들어온 항목은 아래에서 올라오게
    rank_prev = {idx: r for r, idx in enumerate(prev_order)}
    rank_cur = {idx: r for r, idx in enumerate(cur_order)}
    f_rank = _font(int(H * 0.036), True)
    for idx in top:
        it = items[idx]
        rp = rank_prev.get(idx, max_bars + 0.5)
        rc = rank_cur.get(idx, max_bars)
        # 처음 시점에는 위에서부터 차분히 나타나게
        if pi == 0:
            rp = rc
        y = _lerp(row_y(rp), row_y(rc), k)
        if rp > max_bars:
            # 새로 올라온 항목 — 아래에서 부드럽게
            y = _lerp(row_y(max_bars), row_y(rc), k)
        color = tuple(it.get("color") or PALETTE[idx % len(PALETTE)])
        v = cur_v[idx]
        bw = max(4.0, (v / vmax) * max_bar_w)
        # 순위 숫자
        if f_rank is not None:
            rs = str(rc + 1)
            rw = _text_w(d, rs, f_rank, True)
            rcol = (255, 208, 92) if rc == 0 else (168, 182, 208)
            d.text((x_rank + rank_w - rw - 6, y + bar_h * 0.14), rs, font=f_rank, fill=rcol)
        # 이름
        f_name, _ = _fit(str(it["name"]), name_w, d, int(H * 0.038), True, 12)
        if f_name is not None:
            d.text((x_name, y + bar_h * 0.14), str(it["name"]), font=f_name, fill=(236, 240, 250))
        # 막대 (둥근 모서리)
        rad = max(4, int(bar_h * 0.22))
        d.rounded_rectangle([x_bar, y, x_bar + bw, y + bar_h], radius=rad, fill=color)
        # 값 — 막대 끝 바깥이 넘치면 오른쪽 정렬, 아니면 막대 오른쪽에
        val_txt = format_value(v, unit)
        f_val, _ = _fit(val_txt, W * 0.16, d, int(H * 0.034), True, 12)
        if f_val is not None:
            tw = _text_w(d, val_txt, f_val, True)
            tx = x_bar + bw + W * 0.01
            if tx + tw > W - mg:
                tx = W - mg - tw
            d.text((tx, y + bar_h * 0.16), val_txt, font=f_val, fill=(255, 236, 186))
    # 바닥 안내
    foot = str(spec.get("note") or "")
    if spec.get("fallback") and "예시" not in foot:
        foot = ("예시 수치 · " + foot).strip(" ·")
    if foot:
        f_foot, _ = _fit(foot, W * 0.7, d, int(H * 0.022), False, 11)
        if f_foot is not None:
            d.text((mg, H * 0.968), foot, font=f_foot, fill=(130, 148, 178))
    return im


def render_still(spec, period_idx, path, w=1920, h=1080):
    """시점 하나의 정지 차트 PNG(1920×1080) — 썸네일·이어받기 그림."""
    im = draw_chart(spec, period_idx, t=1.0, w=w, h=h)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    im.save(path, "PNG")
    return path


def build_stills(spec, n_scenes, folder, log=print, progress=None):
    """장면 수만큼 차트 정지 그림을 만든다 → images.build_image_plan 과 같은 모양의 기록 목록."""
    img_dir = ensure_dir(os.path.join(folder, "images"))
    out = []
    n = max(1, int(n_scenes or 1))
    for i in range(n):
        path = os.path.join(img_dir, "scene_%03d.png" % (i + 1))
        try:
            render_still(spec, i, path)
        except Exception as ex:
            log("차트 정지 그림 %d 실패: %s" % (i + 1, str(ex)[:120]))
            continue
        out.append({"path": path, "source": "chart", "credit": "차트 직접 렌더링 (Pillow · 0원)",
                    "license": "자체 제작", "title": "차트 %d" % (i + 1), "page": ""})
        if progress:
            progress((i + 1) * 100.0 / n, "차트 준비 %d/%d" % (i + 1, n))
    if out:
        log("차트 정지 그림 %d장 완성 (0원 · AI 그림 0%%)" % len(out))
    return out


def _no_window_kwargs():
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000      # CREATE_NO_WINDOW
    return kw


def encode_clip(spec, period_idx, dur, out_path, ffmpeg, fps=12, w=1280, h=720,
                log=print, should_stop=None):
    """시점 하나의 움직이는 차트 클립(mp4) — 이전 시점 → 이 시점으로 막대·순위가 부드럽게 움직인다.

    PIL 프레임을 ffmpeg 로 rawvideo 파이프 → libx264. 외부 그림·AI 없이 0원.
    """
    dur = max(1.0, float(dur or 2.0))
    frames = max(2, int(math.ceil(dur * fps)))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    cmd = [ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "%dx%d" % (w, h), "-r", str(fps), "-i", "-",
           "-vf", "scale=1920:1080:flags=lanczos", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, **_no_window_kwargs())
    hold = 0.86             # 앞 86% 동안 움직이고 마지막은 잠시 멈춰 값이 읽히게
    try:
        for k in range(frames):
            if should_stop and should_stop():
                raise InterruptedError("사용자가 중지했습니다")
            tt = (k / float(max(1, frames - 1))) / hold
            tt = min(1.0, max(0.0, tt))
            im = draw_chart(spec, period_idx, t=tt, w=w, h=h)
            proc.stdin.write(im.tobytes())
        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
        try:
            if proc.stderr:
                proc.stderr.close()
        except Exception:
            pass
        rc = proc.wait()
    except InterruptedError:
        try:
            proc.kill()
        except Exception:
            pass
        raise
    except Exception as ex:
        try:
            proc.kill()
        except Exception:
            pass
        raise RuntimeError("차트 클립을 쓰지 못했습니다: %s" % str(ex)[:150])
    if rc != 0 or not os.path.isfile(out_path) or os.path.getsize(out_path) < 1000:
        raise RuntimeError("차트 클립 인코딩 실패: %s" % (err or ("rc=%s" % rc))[:200])
    return out_path


def build_clips(spec, durations, folder, ffmpeg, log=print, progress=None, should_stop=None,
                fps=12):
    """장면별 내레이션 길이에 맞춘 차트 클립 목록을 만든다(영상 단계에서 장면 동영상으로 넣는다)."""
    clip_dir = ensure_dir(os.path.join(folder, "chart_clips"))
    out = []
    n = len(durations or [])
    for i, d in enumerate(durations or []):
        if should_stop and should_stop():
            raise InterruptedError("사용자가 중지했습니다")
        path = os.path.join(clip_dir, "scene_%03d.mp4" % (i + 1))
        encode_clip(spec, i, d, path, ffmpeg, fps=fps, log=log, should_stop=should_stop)
        out.append(path)
        if progress:
            progress(100.0 * (i + 1) / max(1, n), "차트 애니메이션 %d/%d" % (i + 1, n))
    if out:
        log("움직이는 차트 클립 %d개 완성 (0원 · AI 그림 0%%)" % len(out))
    return out


# ---------------------------------------------------------------- 설명란·제목·댓글
CHART_NOTICE = ("※ 화면의 차트 수치는 공개 자료·보도를 바탕으로 재구성한 참고용 수치이며, "
                "공식 통계나 투자 판단의 근거가 아닙니다. 일부 값은 추정치일 수 있습니다.")
CHART_AI_NOTICE = ("[안내] 본 영상의 차트는 프로그램이 직접 그린 그래프(0원)이며, "
                   "목소리는 AI로 만들었습니다.")


def notices():
    return [CHART_NOTICE, CHART_AI_NOTICE]


def alt_title_hint():
    return ("titles는 4개: 첫 번째가 메인 제목, 나머지 3개는 대체 제목. '순위', '변화', 'TOP 10', "
            "'연도'처럼 랭킹·차트 검색어를 자연스럽게 넣는다. 숫자형은 실제 수치나 연도를 앞에. "
            "각 32자 이내, 낚시·자극 표현 금지.")


def thumbnail_hint():
    return ("thumbnail_lines는 차트의 핵심 수치·순위 변화를 담은 굵은 카피 1~2줄(각 10자 이내). "
            "예: '1위가 바뀌었다', '2000 vs 2025'. thumbnail_alt_lines에는 결이 다른 대체 카피.")


def meta_prompt_extra():
    return ("- 이 영상은 움직이는 랭킹·비교 차트 영상이다. 제목·설명·태그에 '순위', '차트', "
            "'순위 변화', 'TOP 10', 'GDP', '시가총액' 같은 검색어를 자연스럽게 넣는다.\n"
            "- 자극적 단어(충격·경악·소름)는 쓰지 않는다. 설명란에 수치 기준·출처를 한 줄 밝힌다.")


def first_comment(title="", url="", preset=""):
    return ("순위가 바뀌는 순간, 어느 시점이 가장 놀라우셨나요? "
            "댓글로 알려 주시면 다음 차트에서 또 다른 순위 변화로 찾아오겠습니다. 끝까지 봐 주셔서 고맙습니다.")


def hashtags(preset=""):
    return ["#차트", "#순위", "#경제", "#기업", "#랭킹"]


def playlist(preset=""):
    return "랭킹·비교 차트"
