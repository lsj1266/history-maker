# -*- coding: utf-8 -*-
"""v2.3.77 — 📱 유튜브 쇼츠(9:16) 하단 UI 안전 구역 (성재님 2026-12-30 10:37 실제 폰 캡처 적발).

성재님 안드로이드 YouTube 앱 Shorts 화면 캡처
(`attachments/2026-12-30/3711-25223d57cf6e4d4facdd03a89ce997ca.jpg`)에서 하단 자막 캡슐
`"와이어가 끊어지며, 순식간에 추락합니다!"` 이 유튜브 Shorts UI(`@채널명` · 제목 · `AI` 배지 ·
`▶ 관련 동영상` · 조회수 · `더보기` 버튼)와 완전히 겹쳐 글자가 안 읽히는 문제가 확인됐다.

폰 캡처 실측: 9:16 영상 안에서 UI 는 화면 위에서 약 65% 지점(@채널명)부터 아래 100%까지 차지한다.
그래서 쇼츠(9:16)의 자막·엔딩 훅 칩·CTA 배지·카드 글씨는 모두 **화면 위에서 62% 지점**을 넘지 않는다
(= 화면 아래 38% 는 비워 둔다 → 요구 안전 여백 30~35% 보다 더 여유 있게).

  shorts.safe_bottom(h)      → 9:16 캔버스 높이 h 에서 오버레이 아랫선 한계(px)
  shorts.safe_margin_v(h)    → 9:16 자막 PNG overlay 의 margin_v(하단 여백 px)
  shorts.above_ui(y, h)      → y(아랫선)가 UI 안전선 위인가
"""
SHORTS_UI_TOP_RATIO = 0.65        # 이 비율 아래(65%~100%)는 유튜브 Shorts UI 영역
SHORTS_SAFE_BOTTOM_RATIO = 0.62   # 자막·훅·CTA·카드 글씨 아랫선 한계(위에서부터 비율) — UI 위 3% 여유
SHORTS_SAFE_MARGIN_RATIO = 0.38   # 하단 여백 비율 (= 1 - 0.62)
# 건강(알고보면) 쇼츠 프레임(720×1280)은 자막 아래에 엔딩 훅(칩+CTA ≈ 192px@1080×1920)을 얹으므로
# 자막 박스는 그보다 더 위 — 0.51(1280→653 · 1080×1920 기준 980) 에 둔다. 훅 아랫선은 1172 <= 1190.
HEALTH_SUB_BOTTOM_RATIO = 0.51
HEALTH_SUB_TOP_RATIO = 0.36


def safe_bottom(h):
    """9:16 캔버스 높이 h 에서 자막·훅·CTA 오버레이 아랫선 한계(px)."""
    return int(round(float(h) * SHORTS_SAFE_BOTTOM_RATIO))


def safe_margin_v(h):
    """9:16 자막 PNG overlay 의 margin_v — 자막 박스 아랫선(패딩 포함)이 62% 를 넘지 않게.

    1920 → 730 + 16(박스 아래 패딩 pad_y 14) = 746 → 자막 박스 아랫선 1188 ≤ 1190.
    """
    return int(round(float(h) * SHORTS_SAFE_MARGIN_RATIO)) + 16


def above_ui(y_bottom, h, extra=0.0):
    """오버레이 아랫선 y 가 유튜브 쇼츠 UI 안전선 위인가."""
    return float(y_bottom) + float(extra) <= float(safe_bottom(h)) + 1.0
