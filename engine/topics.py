# -*- coding: utf-8 -*-
"""주제 분야와 사건·미스터리 안전 가드 (v2.2.3).

· CATEGORIES       : 화면·주제 추천에 쓰는 분야 목록
· CURATED_TOPICS   : 자료가 없어도 쓸 수 있는 내장 주제 (분야 표시 포함)
· CASE_TOPICS      : 한국 근대·현대(개항기·일제강점기·해방·6·25·1960~2000년대) 사건·재난·미스터리
· case_tone()      : 대본·제목·썸네일 프롬프트에 넣는 노란딱지·명예훼손 회피 지침
· guard_title()    : 제목·썸네일 문구의 자극적 금지어를 중립 표현으로 바꾼다
· audit()          : 남은 금지어 점검 (테스트·로그용)
· image_guard()    : 사건 주제 그림 프롬프트에 붙는 영문 금지 지침
· detect_category(): 제목 → 분야
· category_rotation()/next_category() : 이미 만든 주제를 보고 다음 분야를 돌린다
· topic_memory_*() : 최근 추천·실패 주제 기억 (.history_topics) — 같은 주제 반복 금지
· pick_hints()     : 회차마다 다른 시대·분야 힌트 (AI 주제 추천의 편중 방지)
"""
import json
import os
import random
import re
import time

from . import util

CASE_KEY = "korea_case"
CASE_LABEL = "한국 근대·현대 주요 사건·미스터리"

CATEGORIES = [
    {"key": "world", "label": "세계사",
     "desc": "세계 고대·중세·근대의 사건과 인물, 문명의 반전"},
    {"key": "korea_history", "label": "한국사",
     "desc": "삼국·고려·조선부터 근대까지 한국사의 사건과 유물"},
    {"key": "korea_novel", "label": "한국 대하소설·명작",
     "desc": "토지·태백산맥처럼 30분에 풀어낼 한국 문학 (원문 인용 없이 재해설)"},
    {"key": "korea_city", "label": "한국 도시사",
     "desc": "지명과 사람 냄새가 나는 도시의 100년"},
    {"key": CASE_KEY, "label": CASE_LABEL,
     "desc": "개항기·일제강점기·해방·6·25부터 1960~2000년대까지 실제 사건·재난·미제 사건을 "
             "공식 기록과 보도로 재구성 (다큐 톤)"},
    # v2.3.23 — 우주·심해·사라진 문명 미스터리 (노딱 피하면서 CTR 높이는 수면 미스터리)
    {"key": "mystery", "label": "우주·심해·사라진 문명 미스터리",
     "desc": "우주·심해·사라진 문명의 수수께끼를 자극·낚시 없이 사실과 추정을 구분해 다룬다 (수면 낭독에 좋음)"},
    # v2.3.23 — 기업·재벌·경제사 흥망 (RPM 높은 성인·직장인 타깃)
    {"key": "economy", "label": "기업·재벌·경제사 흥망스토리",
     "desc": "기업·재벌·금융·경제사의 흥망을 구조와 숫자로 풀어낸다 (광고 단가 높은 성인·직장인 타깃)"},
]
CATEGORY_KEYS = tuple(c["key"] for c in CATEGORIES)
CATEGORY_LABEL = {c["key"]: c["label"] for c in CATEGORIES}
MYSTERY_KEY = "mystery"
ECONOMY_KEY = "economy"

# 한국 근대·현대 사건·재난·미스터리 — 공식 조사·판결·보도로 확인 가능한 사건만
CASE_TOPICS = [
    # 개항기·대한제국
    {"title": "임오군란", "hook": "1882년 서울, 굶주린 군인들이 무기를 들었다"},
    {"title": "갑신정변 3일", "hook": "1884년 한밤중 정변, 왜 사흘 만에 끝났나"},
    {"title": "동학농민운동", "hook": "1894년 전봉준과 농민군은 무엇을 요구했나"},
    {"title": "을미사변", "hook": "1895년 경복궁 안에서 벌어진 일, 기록은 무엇을 말하나"},
    {"title": "아관파천", "hook": "1896년 왕이 러시아 공사관으로 간 까닭"},
    # 일제강점기·해방
    {"title": "3·1운동", "hook": "1919년 봄, 전국으로 퍼진 만세 소리는 어떻게 시작됐나"},
    {"title": "관동대지진 조선인 학살", "hook": "1923년 일본의 혼란 속에 남겨진 기록"},
    {"title": "윤봉길 의거", "hook": "1932년 상하이, 한 청년의 선택이 남긴 것"},
    {"title": "제주 4·3 사건", "hook": "1948년 섬에서 시작된 비극, 진상은 어떻게 밝혀졌나"},
    {"title": "여순사건", "hook": "1948년 순천·여수, 군인들이 돌아선 밤"},
    {"title": "여운형 암살 사건", "hook": "1947년 서울, 해방 직후의 정치 지형이 바뀐 날"},
    # 6·25 전쟁
    {"title": "인천상륙작전", "hook": "1950년 9월, 조수가 결정한 역전의 순간"},
    {"title": "흥남 철수", "hook": "1950년 겨울, 바다로 향한 사람들"},
    {"title": "노근리 사건", "hook": "1950년 마을 앞 철길에서 무슨 일이 있었나"},
    # 1960년대 이후
    {"title": "와우아파트 붕괴", "hook": "준공 5개월 만에 무너진 15층, 그날의 기록은 무엇을 말하나"},
    {"title": "성수대교 붕괴", "hook": "출근길 다리가 사라진 1994년 가을, 무엇이 먼저 무너졌나"},
    {"title": "삼풍백화점 붕괴", "hook": "개점 5년 만에 무너진 서울의 상징, 마지막까지 남은 사람들"},
    {"title": "실미도 684부대", "hook": "가도 오도 못 간 섬에 남겨진 특수부대의 마지막 선택"},
    {"title": "아웅산 묘소 폭발", "hook": "1983년 해외 순방 중 벌어진 참변, 남은 것은 무엇이었나"},
    {"title": "KAL 858기 폭파", "hook": "폭발 20분 전 내려준 두 사람, 그들은 왜 붙잡혔나"},
    {"title": "KAL 007기 격추", "hook": "밤하늘에서 사라진 여객기, 마지막 교신은 무엇을 말했나"},
    {"title": "1·21 청와대 습격", "hook": "1968년 새벽, 청와대 500미터 앞에서 무슨 일이 있었나"},
    {"title": "화성 연쇄살인 사건", "hook": "33년 만에 DNA가 가리킨 한 사람, 법원은 무엇을 판단했나"},
    {"title": "개구리 소년 실종", "hook": "1991년 봄, 다섯 아이의 마지막 목격은 어디였나"},
    {"title": "박종철 고문치사 사건", "hook": "1987년 1월, 남은 것은 한 장의 진술서였다"},
    {"title": "전태일 분신 사건", "hook": "1970년 평화시장, 한 노동자의 외침이 남긴 것"},
    {"title": "4·19 혁명", "hook": "1960년 봄, 총칼 앞에 앉은 대학생들은 무엇을 요구했나"},
    {"title": "6월 민주항쟁", "hook": "1987년 여름, 거리로 나온 사람들이 바꾼 것"},
    {"title": "대구 지하철 화재", "hook": "2003년, 지하철 한 칸에서 시작된 재난의 기록"},
    {"title": "세월호 참사", "hook": "2014년 봄, 바다에 남은 질문은 무엇인가"},
    {"title": "태안 기름 유출 사고", "hook": "2007년 서해, 검은 파도가 남긴 것"},
    {"title": "숭례문 화재", "hook": "600년 문루가 타 버린 밤, 무엇이 남았나"},
    {"title": "장영자 어음 사기 사건", "hook": "1982년, 종이 한 장이 흔든 금융가의 기록"},
    {"title": "남영동 대공분실", "hook": "1985년, 한 진술서가 드러낸 것은 무엇이었나"},
    {"title": "이태원 참사", "hook": "2022년 10월, 좁은 골목에 모인 사람들"},
]

# ------------------------------------------------------------------ 주요 사건 (v2.2.5)
# 성재님: "주요사건중심으로 주제를잡고" — 추상적 개념·시대 요약·사소한 일화·유물 한 점 소개 대신
# 역사의 흐름을 바꾼 굵직한 사건과 전환점(전쟁·정변·침략·조약·재난·개혁)만 모았다.
# 시대 순서대로 놓아 내장 주제 선택에서도 앞쪽에 나온다.
MAJOR_EVENTS = [
    # 고대·삼국
    {"title": "살수대첩, 강을 버린 장수", "hook": "적이 강을 다 건널 때까지 기다린 이유", "category": "korea_history"},
    {"title": "안시성 88일", "hook": "성을 나오지 않은 사람들이 대군을 돌려보낸 날", "category": "korea_history"},
    {"title": "황산벌, 백제의 마지막 날", "hook": "다섯 천이 만을 세 번 이긴 싸움", "category": "korea_history"},
    # 고려
    {"title": "왕건과 궁예", "hook": "한 장수의 선택이 새 나라를 열었다", "category": "korea_history"},
    {"title": "서희의 담판", "hook": "싸우지 않고 땅을 되찾은 협상", "category": "korea_history"},
    {"title": "귀주대첩", "hook": "천 리를 걸어온 군대가 강에서 무너진 날", "category": "korea_history"},
    {"title": "무신정변", "hook": "궁궐 문을 지키던 사람들이 권력을 바꾼 밤", "category": "korea_history"},
    {"title": "삼별초의 항쟁", "hook": "수도가 항복한 뒤에도 바다로 간 사람들", "category": "korea_history"},
    {"title": "위화도 회군", "hook": "건너라는 명령, 강 위에서 방향을 바꾼 군대", "category": "korea_history"},
    # 조선
    {"title": "계유정난", "hook": "사흘 만에 뒤집힌 왕의 자리", "category": "korea_history"},
    {"title": "한산도 대첩", "hook": "바다를 반원으로 접은 진법", "category": "korea_history"},
    {"title": "병자호란 47일", "hook": "남한산성, 성 안의 겨울", "category": "korea_history"},
    {"title": "홍경래의 난", "hook": "이길 수 없다고 알면서도 일어난 사람들", "category": "korea_history"},
    # 근현대 — 사건·전환점
    {"title": "5·18 광주민주화운동", "hook": "열흘 동안 도시가 스스로를 지킨 방법", "category": CASE_KEY},
    {"title": "10·26 사건", "hook": "저녁 식사가 끝난 뒤, 한밤의 권력 공백", "category": CASE_KEY},
    {"title": "12·12 사태", "hook": "하룻밤에 바뀐 군의 지휘권", "category": CASE_KEY},
    {"title": "IMF 외환위기", "hook": "한 나라의 달러가 바닥난 1997년 겨울", "category": CASE_KEY},
    {"title": "국채보상운동", "hook": "담배를 끊고 금반지를 내놓은 사람들", "category": CASE_KEY},
    # 세계사의 전환점
    {"title": "1453 콘스탄티노플 함락", "hook": "천 년 성벽이 무너진 53일", "category": "world"},
    {"title": "바스티유 함락", "hook": "감옥에 갇힌 사람은 일곱 명이었다", "category": "world"},
    {"title": "나폴레옹의 러시아 원정", "hook": "겨울이 이긴 전쟁", "category": "world"},
    {"title": "1917 러시아 혁명", "hook": "전쟁을 끝내려고 시작한 혁명", "category": "world"},
    {"title": "베를린 장벽이 열린 밤", "hook": "서른여 년의 벽이 하루아침에 사라졌다", "category": "world"},
    {"title": "헤이스팅스 전투", "hook": "하루 만에 바뀐 잉글랜드의 주인", "category": "world"},
    {"title": "진의 중국 통일", "hook": "여섯 나라가 한 나라가 된 해", "category": "world"},
    {"title": "카이사르 암살", "hook": "원로원 문 앞에서 끝난 마지막 순간", "category": "world"},
]
MAJOR_TITLES = tuple(t["title"] for t in MAJOR_EVENTS)

# v2.3.23 — 우주·심해·사라진 문명 미스터리 내장 주제 (수면 낭독·다큐 공용)
MYSTERY_TOPICS = [
    {"title": "보이저 1호와 금빛 레코드", "hook": "성간 우주로 떠난 인류의 인사말"},
    {"title": "마리아나 해구 깊이의 바다", "hook": "빛이 닿지 않는 곳에도 삶은 있었다"},
    {"title": "사라진 크메르의 수도 앙코르", "hook": "정글에 묻힌 100만 명의 도시"},
    {"title": "마야 문명이 사라진 이유", "hook": "달력과 피라미드를 남기고 숲으로 돌아간 사람들"},
    {"title": "아틀란티스 전설의 출처", "hook": "플라톤의 대화 두 편에서 시작된 2,400년의 질문"},
    {"title": "화성의 말라 포스", "hook": "한때 물이 흐르던 붉은 계곡"},
    {"title": "심해 열수구의 생명", "hook": "햇빛 없이 살아가는 생물들의 세계"},
    {"title": "이스터섬 모아이의 비밀", "hook": "돌상은 어떻게 섬 끝까지 옮겨졌나"},
    {"title": "페루 나스카의 그림들", "hook": "하늘에서만 보이는 거대한 선"},
    {"title": "사라진 나바호의 고대 도시·차코", "hook": "도로는 있는데 바퀴가 없던 도시"},
    {"title": "블랙홀의 첫 사진", "hook": "지구 크기 망원경이 잡은 그림자"},
    {"title": "심해 탐사선의 침묵", "hook": "빛도 소리도 닿지 않는 지구의 마지막 미지"},
    {"title": "세계 심해의 심연 — 유리해파리와 심해 생물", "hook": "잠자리에서 듣는 깊은 바다 이야기"},
    {"title": "고대 이집트 피라미드의 건축기", "hook": "수천 년 전 돌을 쌓아 올린 기술"},
]

# v2.3.23 — 기업·재벌·경제사 흥망스토리 내장 주제 (RPM 높은 성인·직장인 타깃)
ECONOMY_TOPICS = [
    {"title": "조선 후기 보부상과 장시 경제", "hook": "전국 8도를 이어 준 보따리 상인들의 네트워크"},
    {"title": "1930년대 경성의 백화점 전쟁", "hook": "근대 소비 시장을 먼저 연 세 회사"},
    {"title": "네덜란드 동인도회사 200년", "hook": "주식회사의 원형은 어떻게 만들어졌나"},
    {"title": "1929년 대공황과 뉴딜", "hook": "세계 경제가 무너진 가을"},
    {"title": "1960년대 한국 재벌의 탄생", "hook": "수출 장려금이 만든 대기업의 얼굴"},
    {"title": "IMF 외환위기와 한국 기업의 재편", "hook": "1997년 겨울, 달러가 바닥난 나라"},
    {"title": "일본 버블 경제와 잃어버린 30년", "hook": "땅값이 오르면 나라가 부유해진다는 믿음"},
    {"title": "코닥 — 필름 제국의 몰락", "hook": "세계 최대 필름 회사가 디지털을 먼저 발명하고도 무너진 이유"},
    {"title": "미국 철도 재벌들의 시대", "hook": "대륙을 가로지른 철길에 돈이 쏠렸다"},
    {"title": "동인도 회사의 주식 투기와 남해 거품", "hook": "18세기 초 런던의 첫 주식 열풍"},
    {"title": "한국 반도체 산업의 출발", "hook": "반도체가 한국의 대표 수출품이 되기까지"},
    {"title": "석유 재벌 록펠러의 스탠더드 오일", "hook": "정유 하나로 미국 산업을 흔든 사람"},
    {"title": "전후 일본 상사와 한국 경제", "hook": "전후 무역이 나라를 세운 이야기"},
    {"title": "저축은행·제2금융 위기", "hook": "고금리가 부른 그림자 금융"},
    {"title": "알리바바·아마존의 플랫폼 경제", "hook": "가게 없는 시장이 세계를 바꿨다"},
]


# 기존 내장 주제 — 분야 표시를 붙여 그대로 유지 (화면·추천 순서도 그대로)
_BASE_TOPICS = [
    ("경주 신라 로마 유리잔", "1,500년 전 신라 무덤에서 왜 로마 유리잔이 나왔을까", "korea_history"),
    ("정복자 티무르", "유라시아를 피로 물들인 외눈 사내의 마지막 선택", "world"),
    ("타이타닉 침몰의 비밀", "빙산보다 먼저 배를 죽인 것은 무엇이었나", "world"),
    ("스파르타 멸망의 진짜 이유", "300 용사의 나라는 왜 흔적도 없이 사라졌나", "world"),
    ("명량해전 13척의 비밀", "330척을 막은 것은 용기가 아니라 조류였다", "korea_history"),
    ("이집트 피라미드 건설자", "노예가 아니라 월급 받는 정규직 기술자였다", "world"),
    ("십자군 전쟁의 진실", "성전이라 불린 전쟁의 진짜 목적지", "world"),
    ("바그다드 몽골 침공", "세계 지식의 수도가 7일 만에 사라진 날", "world"),
    ("네덜란드 튤립 광풍", "꽃 한 송이가 집 한 채 값이던 1637년", "world"),
    ("흑사병과 월급의 탄생", "인구 절반이 죽고 나서 세상이 바뀌었다", "world"),
    ("폼페이 최후의 날", "화산 폭발 마지막 2시간의 기록", "world"),
    ("1차 세계대전 크리스마스 휴전", "적군끼리 축구를 한 그 밤", "world"),
    ("조선왕조실록 사관의 비밀", "왕도 볼 수 없게 막아 둔 기록의 힘", "korea_history"),
    ("잉카 제국 황금의 비극", "방 하나를 금으로 채우면 풀어주겠다는 약속", "world"),
    ("콜럼버스보다 500년 빠른 바이킹", "아메리카에 먼저 닿았던 북유럽 사람들", "world"),
    ("임진왜란 명량해전 13척", "물길이 좁아지는 순간 모든 것이 뒤집혔다", "korea_history"),
    ("체르노빌 지하의 결사대", "유럽 절반을 구한 3명의 다이버", "world"),
    ("알렉산드리아 도서관의 최후", "진짜 범인은 카이사르가 아니었다", "world"),
    ("1918년 스페인 독감", "스페인에서 시작된 게 아닌 이유", "world"),
    ("남극 샤클턴 28명의 생환", "배가 부서지고도 전원 살아 돌아온 기적", "world"),
    ("버뮤다 삼각지대 19편대", "실종 사건의 실제 항해 기록", "world"),
    ("로마 제국 붕괴의 진짜 원인", "화폐 조작과 내부 사기", "world"),
    # 한국 대하소설·명작 (원문 인용 없이 재해설)
    ("박경리 토지 20권 한눈에", "최참판댁에서 시작된 60년, 한 여자의 일생", "korea_novel"),
    ("조정래 태백산맥 핵심 줄거리", "빨치산과 토벌대, 같은 마을 사람들이었던 사람들", "korea_novel"),
    ("이광수 무정, 100년 전 서울", "경성의 전차 소리와 첫 자유연애", "korea_novel"),
    ("염상섭 삼대, 한집안의 몰락", "조상의 돈과 아들의 명예가 부딪힌 순간", "korea_novel"),
    # 한국 도시사
    ("하동·통영 도시 이야기", "섬과 강이 만든 두 도시의 100년", "korea_city"),
    ("경주, 천 년 수도의 탄생", "왜 하필 이 땅이었나", "korea_city"),
    ("부산 피란 도시의 탄생", "전쟁이 만든 대한민국 최대 항구도시", "korea_city"),
    ("전주·군산 근대 도시 이야기", "쌀과 철도가 바꾼 두 도시", "korea_city"),
]

CURATED_TOPICS = ([dict(t) for t in MAJOR_EVENTS]
                  + [{"title": t, "hook": h, "category": c} for t, h, c in _BASE_TOPICS]
                  + [dict(t, category=CASE_KEY) for t in CASE_TOPICS]
                  + [dict(t, category=MYSTERY_KEY) for t in MYSTERY_TOPICS]
                  + [dict(t, category=ECONOMY_KEY) for t in ECONOMY_TOPICS])


# ------------------------------------------------------------------ 안전 가드
# 노란딱지(광고 제한)·명예훼손을 부르는 자극적·선정적 표현
GUARD_WORDS = ("충격", "경악", "소름", "섬뜩", "피바다", "잔혹", "참혹", "잔인", "엽기",
               "선정적", "선정성", "유혈", "시신", "사체", "혈흔", "살인마", "괴물",
               "악마", "미치광이", "공포", "처참", "끔찍", "피투성이")

# 제목·썸네일용 중립 표현 (긴 표현부터 바꿔 준다)
REPLACEMENTS = {
    "충격적": "", "충격": "", "경악": "", "소름": "", "섬뜩": "", "피바다": "",
    "잔혹": "", "참혹": "", "잔인": "", "엽기": "", "선정적": "", "선정성": "",
    "유혈": "", "시신": "희생자", "사체": "희생자", "혈흔": "현장",
    "살인마": "가해자", "괴물": "", "악마": "", "미치광이": "", "공포": "긴장",
    "처참한": "비극적인", "처참": "비극적", "끔찍한": "비극적인", "끔찍": "비극적",
    "피투성이": "",
}

CASE_TONE = """
[사건·미스터리 편 — 노란딱지·명예훼손 회피 규칙]
- 실제로 일어난 한국 근대·현대의 사건·재난·미제 사건을 다룬다. 공식 조사보고서, 법원 판결·수사 기록, 국가기록원·통계청 자료, 당시 언론 보도로 확인된 사실만 쓴다.
- 확인되지 않은 의혹·추측은 '~라는 의혹이 제기됐다', '~로 추정된다', '아직 밝혀지지 않았다'로만 말한다. 원인과 책임을 단정하지 않는다.
- 유죄가 확정되지 않은 사람은 실명·얼굴·직업·가족을 특정하지 않는다. 판결이 끝난 사건도 '법원은 ~로 판단했다'처럼 절차와 판결 내용으로만 전한다.
- 피해자와 유족을 존중한다. 신상·사생활을 캐지 않고, 희생자를 '피해자'·'당시 희생자'로 부른다.
- 잔혹·선정 묘사 금지: 피, 시신, 상해, 절규, 고통을 직접 묘사하지 않는다. 사건의 무게는 현장의 침묵, 남겨진 기록과 물건, 사람들의 표정으로 전한다.
- '충격', '경악', '소름', '피바다', '잔혹', '참혹', '엽기', '선정적' 같은 낚시·자극 표현을 쓰지 않는다. 사실과 질문으로 긴장을 만든다.
- 폭력·성·약물을 미화하거나 방법을 설명하지 않는다. 범행 수법·도구·시간 순서를 상세히 재현하지 않는다.
- 제목과 썸네일도 같은 기준이다. 확인된 사실만, 추모와 기록의 태도로, 낚시성 표현 없이 쓴다.
- 마지막은 희생자와 남은 사람을 향한 존중, 그리고 '기록으로 남긴다'는 태도로 맺는다.
""".strip()

# 영문 그림 프롬프트에 붙는 금지 지침 (사건·재난 편)
CASE_IMAGE_NEGATIVE = ("restrained documentary reconstruction, respectful and somber mood, "
                       "no blood, no gore, no visible injury, no corpses, no weapons aimed at people, "
                       "no graphic violence, no sensational reenactment, no distressed faces in close-up")

# v2.3.23 — 우주·심해·사라진 문명 미스터리 전용 지침 (노딱 방지 + CTR)
MYSTERY_TONE = """
[우주·심해·사라진 문명 미스터리 편 — 노딱 회피 + 신뢰]
- 우주·심해·고대 문명의 수수께끼를 다룬다. 확인된 과학 사실과 학계의 추정을 분명히 구분한다.
- 추정은 '학자들은 ~로 추정합니다', '아직 밝혀지지 않았습니다', '~라는 해석이 있습니다'로만 말하고 사실처럼 단정하지 않는다.
- 외계인·음모론 같은 미검증 주장은 소개만 하고 사실로 말하지 않는다.
- 노란딱지·수익 제한을 부르는 자극 표현('충격', '경악', '소름', '섬뜩', '공포', '미스터리 과몰입')을 제목·썸네일·대본에 쓰지 않는다. 호기심은 구체적인 사실과 숫자로 만든다.
- 잠자리에서 듣기 좋은 잔잔한 톤과 감정을 섞을 수 있다(수면 낭독 모드). 폭력·재난의 참혹한 묘사는 금지한다.
""".strip()

# v2.3.23 — 기업·재벌·경제사 흥망스토리 전용 지침 (RPM 높은 성인·직장인 타깃)
ECONOMY_TONE = """
[기업·재벌·경제사 흥망스토리 편 — 성인·직장인 타깃]
- 기업·재벌·금융·산업·경제사의 흥망을 사건·숫자·구조로 풀어낸다.
- 연도·금액·규모·점유율·고용은 [자료]에 있는 값만 쓴다. 없으면 '당시 기록으로는 정확한 액수를 확인하기 어렵습니다'로 쓴고, 계산 구조로 설명한다.
- 특정 기업·개인을 명예훼손하는 단정('횡령했다', '사기쳤다')은 쓰지 않는다. 확정된 판결·보도·공식 발표 범위 안에서만 평가한다.
- 성공과 몰락의 이유를 같게 설명하고, 조롱·선동·정치 편향을 피한다. 경제 용어는 처음 나올 때 짧게 풀어 쓴다.
- 제목·썸네일에 '기업', '재벌', '경제사', '시가총액', '흥망' 같은 검색어를 자연스럽게 쓸 수 있다. 자극 낚시는 금지한다.
""".strip()

# v2.3.23 — 분야별 지침 (수면·다큐 대본·메타 프롬프트에 공통으로 붙는다)
MYSTERY_HINTS = ("우주", "심해", "마리아나", "블랙홀", "외계", "보이저", "화성", "달 탐사",
                 "사라진 문명", "앙코르", "마야", "아즈텍", "이스터섬", "나스카", "아틀란티스",
                 "피라미드", "심연", "블랙홀", "은하", "우주선", "심해 생물", "고대 문명")
ECONOMY_HINTS = ("기업", "재벌", "시가총액", "시총", "주가", "경제", "경제사", "금융", "은행",
                 "금리", "환율", "물가", "인플레이션", "부동산", "아파트 값", "세금", "재정",
                 "무역", "수출", "반도체", "대기업", "벤처", "스타트업", "주식", "채권", "보험",
                 "파산", "부도", "흥망", "재벌가", "회장", "그룹", "백화점", "공장", "산업화")


def mystery_tone():
    return MYSTERY_TONE


def economy_tone():
    return ECONOMY_TONE


def category_tone(category=""):
    """분야별 대본 지침 — 사건·미스터리, 우주·심해 미스터리, 기업·재벌·경제사."""
    cat = str(category or "").strip()
    if cat == CASE_KEY:
        return CASE_TONE
    if cat == MYSTERY_KEY:
        return MYSTERY_TONE
    if cat == ECONOMY_KEY:
        return ECONOMY_TONE
    return ""

CASE_HINTS = ("삼풍", "성수대교", "와우아파트", "실미도", "아웅산", "KAL 858", "KAL 858기",
              "KAL 007", "1·21", "1.21", "화성 연쇄", "개구리 소년", "박종철", "전태일",
              "4·19", "4.19", "6월 민주", "대구 지하철", "세월호", "태안", "숭례문",
              "장영자", "남영동", "이태원 참사",
              "임오군란", "갑신정변", "동학", "을미사변", "아관파천", "3·1운동", "3.1운동",
              "관동대지진", "윤봉길", "제주 4·3", "여순", "여운형", "인천상륙", "흥남",
              "노근리", "한국전쟁", "6·25")

# v2.3.20 — 내장 주제 목록에 없는 한국사 주제(인경궁·쌍성총관부…)도 분야를 한국사로 잡는다.
#   (분야가 비어 있으면 그림 프롬프트가 한국사 고증 가드 없이 돌아, 현대·애니풍 그림이 섞였다)
KOREA_HISTORY_HINTS = ("고구려", "백제", "신라", "가야", "발해", "고려", "조선", "한양", "한성",
                       "임진왜란", "병자호란", "광개토", "을지문덕", "의자왕", "계백", "왕건",
                       "공민왕", "세종대왕", "정조", "영조", "광해군", "인조반정", "인경궁",
                       "경복궁", "창덕궁", "창경궁", "경희궁", "훈민정음", "조선왕조실록",
                       "삼국시대", "고조선", "단군", "주몽", "온조", "박혁거세", "김유신",
                       "장보고", "견훤", "궁예", "이순신", "정약용", "동학농민", "갑오개혁",
                       "한국사", "쌍성총관부", "조선시대", "고려시대")


def _norm(t):
    return re.sub(r"[\s\W_]+", "", str(t or "")).lower()


# ------------------------------------------------------------------ 주제 기억
# 최근에 추천했거나 만들다 실패한 주제 — 프로그램 폴더의 .history_topics (JSON)
TOPIC_MEMORY_FILE = ".history_topics"
TOPIC_MEMORY_MAX = 300


def topic_memory_path(path=None):
    return path or os.path.join(util.BASE, TOPIC_MEMORY_FILE)


def load_topic_memory(path=None):
    """[{"title":…, "at":…, "status":…}] — 파일이 없거나 깨졌으면 빈 목록."""
    d = util.read_json(topic_memory_path(path), [])
    if isinstance(d, dict):
        d = d.get("topics") or []
    if not isinstance(d, list):
        return []
    out = []
    for it in d:
        if isinstance(it, dict) and str(it.get("title") or "").strip():
            out.append({"title": str(it["title"]).strip(),
                        "at": str(it.get("at") or ""),
                        "status": str(it.get("status") or "")})
        elif isinstance(it, str) and it.strip():
            out.append({"title": it.strip(), "at": "", "status": ""})
    return out


def remember_topics(titles, status="suggested", path=None):
    """주제를 기억한다 — 같은 제목은 최신 기록 하나만 남기고 뒤로 옮긴다."""
    rows = load_topic_memory(path)
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    for t in ([titles] if isinstance(titles, str) else list(titles or [])):
        title = str(t or "").strip()
        key = _norm(title)
        if not key:
            continue
        rows = [r for r in rows if _norm(r["title"]) != key]
        rows.append({"title": title[:120], "at": now, "status": str(status or "")})
    rows = rows[-TOPIC_MEMORY_MAX:]
    try:
        util.write_json(topic_memory_path(path), rows)
    except Exception:
        pass
    return rows


def topic_memory_titles(limit=60, path=None):
    """최근에 다룬·실패한 주제 제목 (최신 limit개)."""
    rows = load_topic_memory(path)
    return [r["title"] for r in rows[-int(limit or 60):]]


def forget_topic(title, path=None):
    """기억에서 하나 지운다 (테스트·수동 정리용)."""
    key = _norm(title)
    rows = [r for r in load_topic_memory(path) if _norm(r["title"]) != key]
    try:
        util.write_json(topic_memory_path(path), rows)
    except Exception:
        pass
    return rows


# ------------------------------------------------------------------ 회차 힌트
def pick_hints(seed=None):
    """회차마다 다른 시대·분야 힌트 — AI 주제 추천이 한 소재에 머무는 것을 막는다."""
    r = random.Random(seed)
    return {"era": r.choice(ERA_HINTS), "field": r.choice(FIELD_HINTS),
            "seed": r.randint(1000, 99999)}


ERA_HINTS = (
    "선사·고대", "삼국·통일신라", "고려", "조선 전기", "조선 후기", "개항기·대한제국",
    "일제강점기", "해방·6·25", "1960~70년대", "1980~90년대", "2000년대 이후",
    "고대 문명", "중세 유럽", "근대 세계",
)

FIELD_HINTS = (
    "전쟁과 외교", "돈과 시장", "법과 재판", "재난과 안전", "인물의 선택", "유물과 발굴",
    "도시와 사람", "문학과 작품", "종교와 사상", "과학과 기술", "이주와 국경",
)


def norm_title(t):
    """중복 비교용 제목 정규화 (script·auto에서 같이 쓴다)."""
    return _norm(t)


_INDEX = {_norm(t["title"]): t["category"] for t in CURATED_TOPICS}


# v2.3.20 — 원격 명령·화면이 분야를 한글 이름으로 보내도 받아 준다 (“세계사” → world).
#   hm-02 가 category:"세계사" 를 보냈는데 is_category 가 키만 받아 분야가 통째로 버려졌다.
_CATEGORY_ALIASES = {
    "세계사": "world", "세계": "world", "세계역사": "world", "world_history": "world",
    "한국사": "korea_history", "국내사": "korea_history", "한국역사": "korea_history",
    "한국 대하소설·명작": "korea_novel", "한국 대하소설": "korea_novel", "대하소설": "korea_novel",
    "한국 도시사": "korea_city", "도시사": "korea_city",
    CASE_LABEL: CASE_KEY, "한국 근대·현대": CASE_KEY, "사건": CASE_KEY,
    "사건·미스터리": CASE_KEY, "근현대 사건": CASE_KEY,
    # v2.3.23 — 새 분야 별칭
    "미스터리": MYSTERY_KEY, "우주": MYSTERY_KEY, "심해": MYSTERY_KEY, "사라진 문명": MYSTERY_KEY,
    "우주 미스터리": MYSTERY_KEY, "우주·심해": MYSTERY_KEY, "우주·심해·사라진 문명": MYSTERY_KEY,
    "경제": ECONOMY_KEY, "경제사": ECONOMY_KEY, "기업": ECONOMY_KEY, "재벌": ECONOMY_KEY,
    "기업사": ECONOMY_KEY, "기업·재벌": ECONOMY_KEY, "기업·재벌·경제사": ECONOMY_KEY,
    "기업·재벌·경제사 흥망스토리": ECONOMY_KEY,
}


def normalize_category(value):
    """분야 표기 → 분야 키(world · korea_history · …). 모르면 빈 문자열."""
    v = str(value or "").strip()
    if not v:
        return ""
    if v in CATEGORY_KEYS:
        return v
    if v in _CATEGORY_ALIASES:
        return _CATEGORY_ALIASES[v]
    low = v.lower().replace(" ", "")
    for k in CATEGORY_KEYS:
        if low == k.lower().replace(" ", ""):
            return k
    for c in CATEGORIES:
        lab = str(c["label"]).replace(" ", "")
        if low and (low == lab or low in lab or lab in low):
            return c["key"]
    return ""


def is_category(key):
    return bool(normalize_category(key))


def is_case(key):
    return str(key or "").strip() == CASE_KEY


def category_of(title):
    """내장 주제 제목 → 분야. 모르면 빈 문자열."""
    key = _norm(title)
    if not key:
        return ""
    if key in _INDEX:
        return _INDEX[key]
    for k, cat in _INDEX.items():
        if len(k) >= 4 and (k in key or key in k):
            return cat
    return ""


def detect_category(title, explicit=""):
    """제목·키워드로 분야를 알아낸다. 화면에서 고른 분야가 있으면 그것을 먼저 쓴다."""
    explicit = normalize_category(explicit)
    if explicit:
        return explicit
    cat = category_of(title)
    if cat:
        return cat
    key = _norm(title)
    for h in CASE_HINTS:
        if _norm(h) and _norm(h) in key:
            return CASE_KEY
    for h in MYSTERY_HINTS:
        if _norm(h) and _norm(h) in key:
            return MYSTERY_KEY
    for h in ECONOMY_HINTS:
        if _norm(h) and _norm(h) in key:
            return ECONOMY_KEY
    for h in KOREA_HISTORY_HINTS:
        if _norm(h) and _norm(h) in key:
            return "korea_history"
    return ""


def pool(category=""):
    """분야별 내장 주제. 분야가 없으면 전체."""
    category = str(category or "").strip()
    if not category:
        return list(CURATED_TOPICS)
    return [t for t in CURATED_TOPICS if t["category"] == category]


def usage(exclude=None):
    """이미 만든 주제들의 분야별 개수."""
    counts = {k: 0 for k in CATEGORY_KEYS}
    for t in (exclude or []):
        cat = category_of(t)
        if cat:
            counts[cat] = counts.get(cat, 0) + 1
    return counts


def category_rotation(exclude=None, first=""):
    """적게 다룬 분야부터 순서대로. first가 있으면 그 분야를 맨 앞에."""
    counts = usage(exclude)
    order = sorted(CATEGORY_KEYS, key=lambda k: (counts.get(k, 0), CATEGORY_KEYS.index(k)))
    first = str(first or "").strip()
    if first in order:
        order.remove(first)
        order.insert(0, first)
    return order


def next_category(exclude=None):
    """다음에 고를 분야 — 가장 적게 다룬 분야(같으면 기본 순서)."""
    return category_rotation(exclude)[0]


def ordered_pool(exclude=None):
    """내장 주제 선택 순서 — 주요 사건을 먼저, 그다음 분야 순환 순서로 (v2.2.5)."""
    out = [dict(t) for t in MAJOR_EVENTS]
    major = {_norm(t["title"]) for t in MAJOR_EVENTS}
    for cat in category_rotation(exclude):
        out.extend(t for t in CURATED_TOPICS
                   if t["category"] == cat and _norm(t["title"]) not in major)
    return out


def is_major(title):
    """주요 사건(전환점) 주제인지 — 로그·테스트용."""
    key = _norm(title)
    if not key:
        return False
    for t in MAJOR_TITLES:
        k = _norm(t)
        if len(k) >= 4 and (k in key or key in k):
            return True
    return False


def major_pool():
    """내장 주요 사건 목록 (분야 표시 포함)."""
    return [dict(t) for t in MAJOR_EVENTS]


def case_tone():
    return CASE_TONE


def image_guard(category=""):
    return CASE_IMAGE_NEGATIVE if is_case(category) else ""

def audit(text):
    """남아 있는 자극적 금지어 목록."""
    t = str(text or "")
    return [w for w in GUARD_WORDS if w in t]


def guard_title(text, limit=40, fallback=""):
    """제목·썸네일 문구에서 자극적 금지어를 중립 표현으로 바꾼다."""
    t = str(text or "")
    for w in sorted(REPLACEMENTS, key=len, reverse=True):
        t = t.replace(w, REPLACEMENTS[w])
    t = re.sub(r"[!！]{2,}", "!", t)
    t = re.sub(r"\s+", " ", t).strip(" -·,;:!?\"'")
    if not t:
        t = str(fallback or "기록으로 남은 사건").strip()
    return t[:limit].strip()


def guard_text(text, limit=26):
    """서브 태그·하단 박스 같은 짧은 문구 — 금지어만 중립화하고, 비면 빈 문자열.

    guard_title 은 비었을 때 '기록으로 남은 사건'을 박아 넣는데, 썸네일 서브 태그와
    하단 박스에는 그 고정 문구가 두 번 겹쳐 보이면 안 된다(v2.3.17).
    """
    t = str(text or "")
    for w in sorted(REPLACEMENTS, key=len, reverse=True):
        t = t.replace(w, REPLACEMENTS[w])
    t = re.sub(r"[!！]{2,}", "!", t)
    t = re.sub(r"\s+", " ", t).strip(" -·,;:!?\"'")
    return t[:limit].strip()


def guard_lines(lines, limit=12, count=2):
    """썸네일 문구 목록 — 금지어 제거 후 짧게."""
    out = []
    for ln in (lines or []):
        g = guard_title(ln, limit)
        if g and g not in out:
            out.append(g)
        if len(out) >= count:
            break
    return out
