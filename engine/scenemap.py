# -*- coding: utf-8 -*-
"""v2.3.8 — 가공 대본 ↔ 그림·영상 장면 매핑 점검 (0원 · 규칙 기반).

성재님 2026-12-15 12:03
  "영상이랑 가공대본 잘매핑하고"

무엇이 문제였나
  대본(나레이션)은 3단계에서 새로 쓰이는데, 그림 프롬프트·사진 검색어·카메라 움직임은
  2단계 설계도에서 미리 정해진 것을 그대로 썼다. 그래서 대사가 '로마 원로원'인데 그림은
  한복 입은 동양인 얼굴이거나(지역 불일치), 대사가 1909년인데 프롬프트에 1418년이 박혀
  있거나(시대 불일치), 사람 얼굴 증명사진만 나오고 사건·장소가 사라지는(맥락 상실) 일이 있었다.

이 모듈이 하는 일 (장면마다 1:1)
  ① 대사에서 시대(연도·세기)·지역·장소·인물·사물을 뽑는다 (`scene_facts`).
  ② 그 장면의 그림 프롬프트(imagePromptEn)·사진 검색어(keyword_ko/en)·카메라(camera)를
     대사와 대조해 어긋난 곳을 찾는다 (`check_scene`).
  ③ 어긋나면 그 장면 대사에 맞게 **자동으로 다시 쓴다** (`fix_scene`).
        · 지역 불일치 — 다른 지역 복장·건축 문구를 걷어 내고 그 지역 고증 문구로 바꾼다
        · 시대 불일치 — 틀린 연도 못을 빼고 대사의 연도로 다시 박는다
        · 추상 배경 — 사건·장소가 없는 '그라데이션·텍스처' 프롬프트를 장면 설명으로 다시 세운다
        · 증명사진 — 사건과 무관한 정면 얼굴 클로즈업을 넓은 장면 구도로 바꾼다
        · 사물 누락 — 대사에 나온 사물(편지·장부·지도·검…)이 프롬프트에 없으면 넣는다
        · 검색어 — 대사에 나온 시대·지역·사물이 검색어에 없으면 다시 만든다
  ④ 카메라 움직임을 장면 성격에 맞춘다 — 유물·문서는 옆으로 훑기, 장소·건축은 느린 패닝,
     인물은 천천히 줌인, 군중·전투는 줌아웃 (`camera_for`).

원칙
  · 유료·무료 AI 호출 없음(0원). 같은 입력이면 같은 결과가 나오는 순수 규칙이다.
  · 그림을 새로 지어내지 않는다 — 대사에 있는 것만 넣고, 대사와 어긋난 것만 뺀다.
"""
import re

# ------------------------------------------------------------------ 어휘
# v2.3.11 — 3자리 연도(삼국시대 427·472·660년)도 잡는다. '만에/동안/째'는 기간이라 뺀다.
YEAR_RE = re.compile(r"(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)\s*년?"
                     r"|(?<!\d)([1-9]\d{2})(?!\d)\s*년(?!\s*(?:만|동안|째|전|후|간))")
BC_RE = re.compile(r"기원전\s*(\d{1,4})\s*년?")
CENTURY_RE = re.compile(r"(?<!\d)(\d{1,2})\s*세기")
# 그림 프롬프트의 연도 — 4자리, 또는 'the year 472'처럼 year 뒤에 오는 3자리
PROMPT_YEAR_RE = re.compile(r"(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)"
                            r"|(?:the year\s+)([1-9]\d{2})(?!\d)", re.I)


def prompt_years(text):
    """영문 프롬프트에 박힌 연도들 → [472, ...]."""
    out = []
    for m in PROMPT_YEAR_RE.finditer(str(text or "")):
        v = m.group(1) or m.group(2)
        try:
            out.append(int(v))
        except Exception:
            pass
    return out
PROMPT_ANCHOR_RE = re.compile(r"the year\s+\d{3,4}\s+in\s+[^,]{1,40},?\s*", re.I)

REGIONS = ("korea", "china", "japan", "rome", "greece", "egypt", "persia",
           "europe", "islam", "india", "americas", "world")

REGION_HINTS = {
    "korea": ("조선", "고구려", "백제", "신라", "가야", "고려", "한국", "한국사", "서울", "경성",
              "한양", "한성", "평양", "개성", "경주", "수원", "전주", "삼국", "독립운동", "일제",
              "세종", "영조", "정조", "고종", "광개토", "을지문덕", "주몽", "연개소문", "이순신",
              "불국사", "석굴암", "수강궁", "창경궁", "경복궁", "창덕궁", "한강", "대한제국",
              "한복", "한옥", "판소리", "임진왜란", "동학", "갑오", "6·25", "분단"),
    "china": ("중국", "한나라", "당나라", "명나라", "청나라", "송나라", "진시황", "장안", "북경",
              "한푸", "삼국지", "위촉오", "만리장성", "춘추전국", "한무제", "당태종", "실크로드",
              # v2.3.11 — 삼국시대에 자주 나오는 중국 왕조. 이게 없어서 북위·양나라 조정 장면이
              #   '한국 궁궐'로 판정돼 백제 궁궐처럼 그려졌다(백제 편 검수 지적).
              "북위", "남조", "북조", "양나라", "수나라", "진나라", "낙랑", "한사군", "요동",
              "북위 조정", "황제", "효문제"),
    "japan": ("일본", "에도", "도쿄", "사무라이", "천황", "메이지", "오다 노부나가", "도쿠가와",
              "가마쿠라", "무라마사", "왜국", "야마토", "왜군"),
    "rome": ("로마", "카이사르", "아우구스투스", "콜로세움", "포룸", "원로원", "레기온", "토가",
             "로마인", "판테온", "폼페이", "네로", "트라야누스", "비잔티움"),
    "greece": ("그리스", "아테네", "스파르타", "호플리테스", "아크로폴리스", "플라톤", "소크라테스",
               "알렉산드로스", "마케도니아", "폴리스", "올림피아"),
    "egypt": ("이집트", "파라오", "피라미드", "나일", "클레오파트라", "람세스", "투탕카멘",
              "네메스", "사카라", "아부심벨"),
    "persia": ("페르시아", "아케메네스", "사산", "다리우스", "크세르크세스", "페르세폴리스"),
    "europe": ("유럽", "중세", "십자군", "기사", "백년전쟁", "잔 다르크", "바이킹", "노르망디",
               "마그나 카르타", "르네상스", "신성로마", "프랑크", "카를 대제"),
    "islam": ("이슬람", "오스만", "칼리프", "아랍", "메카", "코란", "술탄", "사파비"),
    "india": ("인도", "무굴", "아소카", "마우리아", "굽타", "갠지스", "타지마할", "카스트"),
    "americas": ("아즈텍", "마야", "잉카", "메소아메리카", "테노치티틀란", "쿠스코", "안데스"),
}

# 영어 프롬프트에 나타나는 지역 표시 — 다른 지역 표시가 있으면 잘못된 그림이다
PROMPT_REGION_WORDS = {
    "korea": ("hanbok", "joseon", "goryeo", "goguryeo", "silla", "baekje", "hanok", "korean",
              "seoul", "hanyang", "gyeongju", "korea", "changgyeonggung", "gyeongseong"),
    "china": ("china", "chinese", "hanfu", "ming", "qing", "tang dynasty", "han dynasty",
              "beijing", "imperial chinese"),
    "japan": ("japan", "japanese", "samurai", "edo", "tokyo", "kimono", "shogun"),
    "rome": ("rome", "roman", "legionary", "toga", "lorica", "colosseum", "caesar",
             "senate house", "mediterranean forum"),
    "greece": ("greece", "greek", "athens", "sparta", "hoplite", "chiton", "acropolis"),
    "egypt": ("egypt", "egyptian", "pharaoh", "nile", "pyramid", "nemes", "sandstone temple"),
    "persia": ("persia", "persian", "achaemenid", "sassanid", "persepolis"),
    "europe": ("medieval europe", "european", "stone castle", "knight", "chainmail",
               "gothic cathedral", "norman", "crusader"),
    "islam": ("islamic", "ottoman", "arab", "caliph", "mosque", "minaret", "sultan"),
    "india": ("india", "indian", "mughal", "sari", "dhoti", "hindu temple", "taj mahal"),
    "americas": ("aztec", "maya", "inca", "mesoamerica", "native american", "tenochtitlan"),
}

REGION_LOOK_EN = {
    "korea": "authentic Korean architecture, hanbok or period Korean attire, Korean faces",
    "china": "hanfu robes and Chinese timber-frame architecture, East Asian faces",
    "japan": "kimono and Japanese wooden architecture, Japanese faces",
    "rome": "togas, lorica armor and Mediterranean stone forums, Mediterranean faces",
    "greece": "chitons and marble temples, Mediterranean faces",
    "egypt": "linen kilts, nemes headdress and sandstone temples, Egyptian faces",
    "persia": "Persian robes and tiled palaces, Persian faces",
    "europe": "stone castles and period European dress, European faces",
    "islam": "robes, domes and arcades, West Asian faces",
    "india": "dhoti and sandstone palaces, South Asian faces",
    "americas": "feathered dress and stone pyramids, Mesoamerican faces",
    "world": "period-accurate historical setting and clothing",
}
REGION_SHORT_EN = {
    "korea": "Korea", "china": "China", "japan": "Japan", "rome": "ancient Rome",
    "greece": "ancient Greece", "egypt": "ancient Egypt", "persia": "ancient Persia",
    "europe": "medieval Europe", "islam": "the Islamic world", "india": "India",
    "americas": "Mesoamerica", "world": "world history",
}
REGION_KO = {
    "korea": "한국", "china": "중국", "japan": "일본", "rome": "로마", "greece": "그리스",
    "egypt": "이집트", "persia": "페르시아", "europe": "유럽", "islam": "이슬람권",
    "india": "인도", "americas": "아메리카", "world": "세계",
}
# v2.3.9 — 얼굴 뭉개짐 금지(모든 장면). 'close-up portrait' 라는 말 자체는 쓰지 않는다
#   (증명사진 판정·교체가 그 문구를 지우는 규칙과 부딪히지 않게).
FACE_GUARD_EN = ("no distorted or melted faces, no deformed faces, no extra fingers, "
                 "no headshot framing")
# v2.3.9 — 그 지역에 절대 섞이면 안 되는 화풍 (성재님: 일본 기모노·유럽 성·현대 원룸이 섞임)
FORBIDDEN_STYLE = {
    "korea": ("kimono", "yukata", "samurai", "tatami", "gothic fortress", "gothic cathedral",
              "european castle", "european fortress", "medieval castle", "european palace",
              "modern apartment", "modern window", "modern windows", "glass curtain wall"),
    "world": ("modern apartment", "modern window", "modern windows", "glass curtain wall",
              "power line", "street sign"),
}
WRONG_GUARD_EN = {
    "korea": ("no Japanese or Western costume, no kimono, no tatami, no samurai, "
              "no European castle, no Gothic fortress, no modern apartment, no present-day objects"),
    "china": "no Korean hanbok, no Japanese kimono, no present-day objects",
    "japan": "no Korean hanbok, no Chinese hanfu, no present-day objects",
    "rome": "no hanbok, no Korean or East Asian costume, no oriental armor, no present-day objects",
    "greece": "no hanbok, no Roman toga, no present-day objects",
    "egypt": "no hanbok, no Asian or European costume, no present-day objects",
    "persia": "no hanbok, no European plate armor, no present-day objects",
    "europe": "no hanbok, no East Asian costume, no present-day objects",
    "islam": "no hanbok, no European plate armor, no present-day objects",
    "india": "no hanbok, no European dress, no present-day objects",
    "americas": "no hanbok, no European clothing, no present-day objects",
    "world": "no present-day objects",
}
MODERN_GUARD_EN = "no smartphones, no present-day cars, no modern signage of later decades"

# v2.3.11 — 성곽 고증 (백제 편 '526년 웅진성 수축' 장면이 만리장성처럼 나온 지적)
GREAT_WALL_WORDS = ("great wall of china", "great wall", "beacon tower", "watchtower",
                    "endless brick wall", "chinese brick wall", "chinese city wall",
                    "chinese fortress", "japanese castle", "tenshu")
FORTRESS_LOOK = {
    "korea": ("a Korean stone-and-earth fortress wall with a wooden palisade on a Korean "
              "mountain ridge, Korean fortress gate"),
    "china": "a Chinese rammed-earth and brick city wall of that era, wooden gate tower",
    "japan": "a Japanese stone-walled castle base and wooden gate of that era",
    "world": "period-accurate fortification of that country and era",
}
FORTRESS_WORDS = ("성벽", "성곽", "성을 쌓", "성 쌓", "수축", "보루", "성문", "웅진성", "한성",
                  "북성", "산성", "토성", "방어선", "요새", "아차성", "독산성")


def _fortress_scene(text):
    """성곽·축성 이야기인가 (그림에 만리장성이 나오면 안 되는 장면)."""
    return bool(_hits(str(text or ""), FORTRESS_WORDS))

# 대사에 자주 나오는 사물 — 그림에 반드시 보여야 하는 것 (한 글자 말은 낱말 단위로만 센다)
OBJECT_KO_EN = {
    "편지": "a period letter", "장부": "a ledger book", "지도": "a period map",
    "일기": "a handwritten diary", "신문": "a period newspaper", "호외": "a newspaper extra",
    "비석": "a stone stele", "무덤": "an ancient tomb", "고분": "a burial mound",
    "왕관": "a royal crown", "금관": "a golden crown", "갑옷": "period armor",
    "투구": "a helmet", "활": "a bow", "배": "a wooden ship", "수레": "a wooden cart",
    "우물": "a stone well", "다리": "a stone bridge", "성벽": "a fortress wall",
    "성문": "a fortress gate", "궁궐": "a royal palace", "왕궁": "a royal palace",
    "사원": "a temple", "사찰": "a Buddhist temple", "탑": "a stone pagoda",
    "불상": "a Buddha statue", "시장": "a market street", "장터": "a market street",
    "항구": "a harbor", "서책": "old volumes", "그림": "a period painting",
    "초상": "a portrait painting", "지폐": "paper money", "동전": "coins",
    "도자기": "ceramic ware", "항아리": "a ceramic jar", "비단": "silk cloth",
    "갓": "a traditional hat", "촛불": "candles", "횃불": "torches", "깃발": "a banner",
    "군대": "an army", "병사": "soldiers", "장군": "a general", "신하": "court officials",
    "백성": "common people", "농민": "farmers", "상인": "merchants", "승려": "monks",
}
PLACE_KO_EN = {
    "원로원": "the senate house", "광장": "a public square", "성벽": "a fortress wall",
    "성문": "a fortress gate", "궁궐": "a royal palace", "왕궁": "a royal palace",
    "수강궁": "a palace hall", "경복궁": "a royal palace", "창덕궁": "a royal palace",
    "창경궁": "a palace garden", "불국사": "a Buddhist temple", "석굴암": "a stone temple grotto",
    "마당": "a courtyard", "감옥": "a prison cell", "재판정": "a courtroom",
    "전장": "a battlefield", "바다": "the sea", "사막": "a desert", "숲": "a forest",
    "들판": "open fields", "거리": "a street", "마을": "a village", "도시": "a city",
    "항구": "a harbor", "사원": "a temple", "사찰": "a temple", "무덤": "a tomb",
    "피라미드": "a pyramid", "탑": "a pagoda", "다리": "a bridge", "한강": "a river",
}

PORTRAIT_WORDS = ("portrait", "headshot", "passport photo", "face close-up",
                  "close-up of the face", "close-up of a face", "frontal portrait",
                  "looking directly at the camera", "staring at the viewer",
                  "posed portrait", "id photo", "beauty portrait")
WIDE_FRAMING = ("full scene visible, the person about one third of the frame, environment "
                "and architecture fill the picture, face turned toward the scene, "
                "not staring at the viewer")
PLACE_FRAMING = ("wide view of the whole place and its surroundings, architecture and "
                 "landscape fill the picture, no headshot framing")
ABSTRACT_WORDS = ("abstract", "gradient", "texture", "bokeh", "plain background",
                  "empty background", "background only", "vague", "concept art background",
                  "minimalist background", "soft blur")
CONCRETE_WORDS = ("castle", "temple", "palace", "street", "room", "ship", "wall",
                  "mountain", "river", "market", "house", "field", "gate", "bridge",
                  "fortress", "city", "army", "crowd", "village", "courtyard", "hall")

BATTLE_WORDS = ("전투", "전쟁", "싸움", "공격", "침공", "함성", "군대", "병사", "기병", "포위")
CROWD_WORDS = ("군중", "백성", "사람들", "행렬", "축제", "시장", "장터", "의식", "연회")
DOC_WORDS = ("편지", "장부", "지도", "일기", "신문", "기록", "문서", "두루마리", "서책", "비석",
             "그림", "초상", "지폐", "동전", "유물")
PLACE_WORDS = ("궁궐", "성벽", "성문", "사원", "사찰", "탑", "마을", "도시", "거리", "항구",
               "들판", "바다", "사막", "숲", "광장", "다리", "피라미드", "무덤", "전장", "마당",
               "수강궁", "경복궁", "창덕궁", "창경궁", "불국사", "석굴암")
PERSON_WORDS = ("왕", "여왕", "황제", "장군", "장수", "병사", "신하", "선비", "승려", "상인",
                "농민", "백성", "소년", "소녀", "노인", "어머니", "아버지", "카이사르",
                "세종", "영조", "정조", "주몽", "을지문덕", "잔 다르크", "클레오파트라")

STOP_KO = ("그리고", "그러나", "그런데", "하지만", "이제", "그때", "그날", "여기", "저기",
           "우리", "여러분", "이야기", "장면", "모습", "당시", "이후", "이전", "때문", "정도",
           "무엇", "누구", "어떤", "다시", "아직", "바로", "모두", "서로", "가장", "너무",
           "매우", "아주", "조금", "계속", "결국", "마침내", "그러면", "따라서", "또한", "특히",
           "그것", "이것", "저것", "입니다", "했습니다", "있었습니다")

CAMERA_MAP = {"zoom_in": 0, "zoom_out": 1, "pan_right": 2, "pan_left": 3,
              "drift_left": 4, "diagonal": 5, "pan_down": 6, "pan_up": 7}
CAMERA_KO = {"zoom_in": "천천히 줌인", "zoom_out": "천천히 줌아웃", "pan_right": "왼쪽→오른쪽 패닝",
             "pan_left": "오른쪽→왼쪽 패닝", "drift_left": "줌아웃 + 흐르는 패닝",
             "diagonal": "대각선 줌인", "pan_down": "위→아래 패닝", "pan_up": "아래→위 패닝"}

ERA_KO = {"ancient": "고대", "medieval": "중세", "early_modern": "근세", "modern": "근대",
          "contemporary": "현대", "": ""}
PROMPT_MAX = 620


# ------------------------------------------------------------------ 대사 → 사실
def _hits(text, words):
    """낱말 찾기 — 한 글자 말(성·궁·칼)은 앞이 한글이 아닐 때만 센다(완성·화성 오인 방지)."""
    t = str(text or "")
    out = []
    for w in words:
        if not w:
            continue
        if len(w) == 1:
            if re.search(r"(?<![가-힣])%s" % re.escape(w), t):
                out.append(w)
        elif w in t:
            out.append(w)
    return out


def region_of(*texts):
    """대사·제목 → 지역 이름. 표시가 없으면 'world'."""
    blob = " ".join(str(t or "") for t in texts)
    best, best_n = "world", 0
    for name, words in REGION_HINTS.items():
        n = len(_hits(blob, words))
        if n > best_n:
            best, best_n = name, n
    return best


# v2.3.11 — 장면마다 그 화면에 보이는 나라·정권 (설계도의 scene['polity']).
#   백제 사신이 북위 조정에 간 장면은 그림도 북위(중국) 조정이어야 한다.
POLITY_REGION = {
    "고구려": "korea", "백제": "korea", "신라": "korea", "가야": "korea", "고려": "korea",
    "조선": "korea", "발해": "korea", "부여": "korea", "삼한": "korea", "한국": "korea",
    "북위": "china", "남조": "china", "북조": "china", "양": "china", "진": "china",
    "수": "china", "당": "china", "한": "china", "송": "china", "명": "china",
    "청": "china", "중국": "china", "낙랑": "china",
    "왜": "japan", "왜국": "japan", "야마토": "japan", "일본": "japan",
    "로마": "rome", "이집트": "egypt", "페르시아": "persia", "그리스": "greece",
}


def polity_region(polity):
    """'북위' · '백제' → 지역 이름(korea/china/…). 모르면 빈 문자열."""
    p = re.sub(r"[^가-힣A-Za-z]", "", str(polity or ""))
    if not p:
        return ""
    if p in POLITY_REGION:
        return POLITY_REGION[p]
    for name, region in POLITY_REGION.items():
        if name and name in p:
            return region
    low = p.lower()
    for region, words in PROMPT_REGION_WORDS.items():
        if any(w in low for w in words):
            return region
    return ""


def era_label(year=0, century=0, bc=False):
    """연도 → 시대 이름."""
    if bc:
        return "ancient"
    y = int(year or 0)
    if not y:
        if century:
            y = max(1, century) * 100
        else:
            return ""
    if y < 500:
        return "ancient"
    if y < 1450:
        return "medieval"
    if y < 1800:
        return "early_modern"
    if y < 1945:
        return "modern"
    return "contemporary"


def is_modern(era):
    return str(era or "") in ("modern", "contemporary")


def look_en(region, era=""):
    """그 시대·지역의 그림 고증 문구."""
    region = region if region in REGION_LOOK_EN else "world"
    if is_modern(era):
        return ("period-accurate early 20th century clothing and street, "
                "buildings of that era, historical documentary look")
    return REGION_LOOK_EN[region]


def guard_en(region, era=""):
    base = MODERN_GUARD_EN if is_modern(era) else WRONG_GUARD_EN.get(
        region, WRONG_GUARD_EN["world"])
    return base + ", " + FACE_GUARD_EN


def year_anchor(year=0, bc=False, region="world", bc_year=0, era=""):
    """'the year 1418 in Korea' · 'the 1st century BC in ancient Rome'."""
    look = REGION_SHORT_EN.get(region or "world", REGION_SHORT_EN["world"])
    if bc:
        y = int(bc_year or 0)
        if not y:
            return "the ancient era in %s" % look
        century = max(1, int((y - 1) // 100) + 1)
        return "the %d%s century BC in %s" % (
            century, "st" if century == 1 else ("nd" if century == 2 else
                                                ("rd" if century == 3 else "th")), look)
    try:
        y = int(year)
    except Exception:
        return ""
    if not y:
        return ""
    return "the year %d in %s" % (y, look)


def scene_facts(*texts, polity=""):
    """대사(들) → {year, bc, bc_year, century, era, region, objects, places, people, ...}.

    v2.3.11 — polity(그 화면에 보이는 나라)를 주면 대사에서 짐작한 지역보다 그쪽을 믿는다.
    """
    blob = " ".join(str(t or "") for t in texts)
    year, bc, bc_year, century = 0, False, 0, 0
    m = YEAR_RE.search(blob)
    if m:
        year = int(m.group(1) or m.group(2))
    mb = BC_RE.search(blob)
    if mb:
        bc = True
        bc_year = int(mb.group(1))
        year = 0
    mc = CENTURY_RE.search(blob)
    if mc:
        century = int(mc.group(1))
    era = era_label(year, century, bc)
    region = region_of(blob)
    p_region = polity_region(polity)
    if p_region:
        region = p_region
    return {
        "year": year, "bc": bc, "bc_year": bc_year, "century": century, "era": era,
        "region": region, "polity": str(polity or ""),
        "polityRegion": p_region,
        "objects": _hits(blob, tuple(OBJECT_KO_EN.keys())),
        "places": _hits(blob, tuple(PLACE_KO_EN.keys())),
        "people": _hits(blob, PERSON_WORDS),
        "battle": bool(_hits(blob, BATTLE_WORDS)),
        "crowd": bool(_hits(blob, CROWD_WORDS)),
        "doc": bool(_hits(blob, DOC_WORDS)),
        "night": bool(_hits(blob, ("밤", "달빛", "횃불", "촛불", "불길", "새벽", "석양"))),
    }


def _positive_clauses(text):
    """'no …' 금지 토막을 뺀 긍정 토막만 — 금지 문구가 지역·화풍 판정을 오염시키지 않게 (v2.3.9)."""
    out = []
    for part in str(text or "").split(","):
        p = part.strip()
        if p.lower().startswith("no "):
            continue
        out.append(p)
    return ", ".join(out)


def _prompt_regions(prompt):
    """프롬프트에 박혀 있는 지역 표시 → 집합."""
    low = _positive_clauses(prompt).lower()
    found = set()
    for name, words in PROMPT_REGION_WORDS.items():
        for w in words:
            if re.search(r"(?<![a-z])%s(?![a-z])" % re.escape(w.lower()), low):
                found.add(name)
                break
    return found


def _keep_clause(text):
    return len(re.sub(r"[^a-z가-힣]", "", str(text or "").lower())) >= 3


def _drop_clauses(text, words):
    """쉼표 토막 중 words 가 들어간 토막을 뺀다."""
    words = tuple(str(w).lower() for w in (words or ()) if w)
    keep = []
    for part in str(text or "").split(","):
        low = part.lower()
        if any(w in low for w in words):
            continue
        if _keep_clause(part):
            keep.append(part.strip())
    return ", ".join(keep)


def _scrub(prompt, wrong_words):
    """틀린 지역의 낱말만 걷어 내고 문장(장면 설명)은 살린다.

    'a Korean man in hanbok standing in a palace courtyard' → 'a man standing in a palace courtyard'
    """
    wrong_words = [str(w) for w in (wrong_words or ()) if w]
    out = []
    for clause in str(prompt or "").split(","):
        low = clause.lower().strip()
        if low.startswith("no ") and any(w.lower() in low for w in wrong_words):
            continue                      # 틀린 지역의 금지 문구는 새 금지 문구로 바꾼다
        c = clause
        for w in wrong_words:
            c = re.sub(r"\bin\s+(?:a\s+|an\s+|the\s+)?%s\b" % re.escape(w), "", c, flags=re.I)
            c = re.sub(r"(?<![a-z])%s(?![a-z])" % re.escape(w), "", c, flags=re.I)
        c = re.sub(r"\b(?:a|an|the)\s+(?=(?:man|woman|people|soldier|official)\b)", "", c,
                   flags=re.I) if False else c
        c = re.sub(r"\s{2,}", " ", c).strip(" .,-·")
        if _keep_clause(c):
            out.append(c)
    return ", ".join(out)


def _prefix_anchor(prompt, anchor):
    p = str(prompt or "").strip(" ,.")
    if not anchor:
        return p
    if p.lower().startswith(anchor.lower()[:14]):
        return p
    return "%s, %s" % (anchor, p)


def _ensure_guard(prompt, guard):
    p = str(prompt or "").strip(" ,.")
    if not guard:
        return p
    first = guard.split(",")[0].strip().lower()
    if first and first in p.lower():
        return p
    return "%s, %s" % (p, guard)


def _add_positive(prompt, text):
    """긍정 요소를 'no …' 금지 문구 앞에 넣는다(그림 모델은 금지 문구 뒤를 덜 듣는다)."""
    parts = [x.strip() for x in str(prompt or "").split(",") if x.strip()]
    add = [x.strip() for x in str(text or "").split(",") if x.strip()]
    at = len(parts)
    for i, p in enumerate(parts):
        if p.lower().startswith("no "):
            at = i
            break
    return ", ".join(parts[:at] + add + parts[at:])


def _cap(prompt, limit=PROMPT_MAX):
    p = re.sub(r"\s+", " ", str(prompt or "")).strip(" ,")
    if len(p) <= limit:
        return p
    parts = [x.strip() for x in p.split(",") if x.strip()]
    keep, acc = [], 0
    for x in parts:
        if acc + len(x) > limit and keep:
            break
        keep.append(x)
        acc += len(x) + 2
    return ", ".join(keep)[:limit].rstrip(" ,")


# ------------------------------------------------------------------ 점검
def check_scene(scene):
    """장면 1개 → {'ok', 'issues':[이름], 'facts'}.

    issues 이름: no_prompt · region · region_missing · year · year_missing ·
                 abstract · portrait · object · keyword
    """
    scene = scene or {}
    narration = str(scene.get("text") or "")
    prompt = str(scene.get("imagePromptEn") or "")
    facts = scene_facts(narration, scene.get("heading") or "", scene.get("keyword_ko") or "",
                        polity=scene.get("polity") or "")
    issues = []
    if not prompt.strip():
        issues.append("no_prompt")
    else:
        low = prompt.lower()
        p_regions = _prompt_regions(prompt)
        target = facts["region"]
        wrong = {r for r in p_regions if r not in ("world", target)}
        if target != "world" and wrong:
            issues.append("region")
        elif target != "world" and not p_regions and len(prompt) > 20:
            issues.append("region_missing")
        pyears = prompt_years(prompt)
        v = -facts["bc_year"] if facts["bc"] else facts["year"]
        if v and pyears and all(abs(y - v) > 60 for y in pyears):
            issues.append("year")
        elif (facts["year"] or facts["bc"]) and not pyears:
            issues.append("year_missing")
        # 금지 문구('no kimono…')는 세지 않는다 — 그림에 그리라는 긍정 토막만 본다 (v2.3.9)
        positive = _positive_clauses(prompt).lower()
        style_words = FORBIDDEN_STYLE.get(target) or FORBIDDEN_STYLE["world"]
        if any(w in positive for w in style_words):
            issues.append("cross_style")
        if any(w in positive for w in ABSTRACT_WORDS):
            concrete = sum(1 for w in CONCRETE_WORDS if w in low)
            if concrete < 2:
                issues.append("abstract")
        # v2.3.11 — 성곽 장면에 만리장성·중국식 벽돌 성벽이 들어갔는가 (백제 웅진성 수축 장면 지적)
        if _fortress_scene(narration) and any(w in positive for w in GREAT_WALL_WORDS):
            issues.append("fortress")
        if any(w in positive for w in PORTRAIT_WORDS) and (facts["places"] or facts["objects"]
                                                         or facts["battle"] or facts["crowd"]):
            issues.append("portrait")
        wanted = [OBJECT_KO_EN[o] for o in (facts["objects"] or [])[:3]]
        if wanted and not any(w.split(" ")[-1].lower() in positive for w in wanted):
            issues.append("object")
    if _keyword_issue(scene, facts):
        issues.append("keyword")
    return {"ok": not issues, "issues": issues, "facts": facts}


def _keyword_issue(scene, facts):
    """검색어가 대사의 시대·지역·사물과 어긋나는가."""
    ko = str((scene or {}).get("keyword_ko") or "").strip()
    en = _positive_clauses(str((scene or {}).get("keyword_en") or "").strip())
    if not en:
        en = str((scene or {}).get("keyword_en") or "").strip()
    if not ko and not en:
        return True
    target = facts["region"]
    if en:
        p_regions = _prompt_regions(en)
        if target != "world" and {r for r in p_regions if r not in ("world", target)}:
            return True
    blob = (ko + " " + en).lower()
    for o in facts["objects"][:2]:
        if o.lower() not in blob:
            return True
    return False


# ------------------------------------------------------------------ 다시 쓰기
def _en_subjects(facts, limit=3):
    """대사의 사물·장소 → 영어 장면 요소(중복 제거)."""
    out, seen = [], set()
    for src, table in (("objects", OBJECT_KO_EN), ("places", PLACE_KO_EN)):
        for ko in facts.get(src) or []:
            v = table.get(ko)
            if not v:
                continue
            key = re.sub(r"^(a|an|the)\s+", "", v.lower())
            if key in seen:
                continue
            seen.add(key)
            out.append(v)
    return out[:limit]


def fix_scene(scene, check=None, index=0):
    """어긋난 장면 1개를 대사에 맞게 다시 쓴다 → (장면, 바뀐 issues)."""
    scene = dict(scene or {})
    chk = check or check_scene(scene)
    facts = chk.get("facts") or scene_facts(scene.get("text") or "",
                                            polity=scene.get("polity") or "")
    issues = list(chk.get("issues") or [])
    prompt = str(scene.get("imagePromptEn") or "").strip()
    region = facts["region"] if facts["region"] in REGION_LOOK_EN else "world"
    anchor = year_anchor(facts["year"], facts["bc"], region, facts["bc_year"]) \
        if (facts["year"] or facts["bc"]) else ""
    place = str(scene.get("placeEn") or "").strip()
    if place and anchor:
        anchor = anchor + ", " + place
    subjects = _en_subjects(facts, 3)

    if "no_prompt" in issues:
        prompt = ", ".join(x for x in (anchor, look_en(region, facts["era"]),
                                       *subjects,
                                       "wide cinematic historical documentary scene") if x)
    if "year" in issues:
        prompt = PROMPT_ANCHOR_RE.sub("", prompt)
        prompt = PROMPT_YEAR_RE.sub("", prompt)
        prompt = re.sub(r"\s*,\s*,", ",", prompt).strip(" ,")
        prompt = _prefix_anchor(prompt, anchor)
    elif "year_missing" in issues:
        prompt = _prefix_anchor(prompt, anchor)
    if "region" in issues or "region_missing" in issues:
        others = [r for r in _prompt_regions(prompt) if r not in ("world", region)]
        for r in others:
            prompt = _scrub(prompt, PROMPT_REGION_WORDS.get(r, ()))
        prompt = _prefix_anchor(prompt, look_en(region, facts["era"]))
    if "cross_style" in issues:
        # 한국사에 기모노·유럽 성·현대 원룸이 섞였다 → 그 토막을 지우고 고증 가드를 다시 붙인다
        for wrong in (FORBIDDEN_STYLE.get(region) or FORBIDDEN_STYLE["world"]):
            prompt = re.sub(r"\b(?:in|with|wearing|at|of)\s+(?:a\s+|an\s+|the\s+)?%s"
                            % re.escape(wrong), "", prompt, flags=re.I)
            prompt = re.sub(r"(?<![a-z])%s(?![a-z])" % re.escape(wrong), "", prompt, flags=re.I)
        prompt = re.sub(r"\b(?:in front|in|with|wearing|at|of)\s*(?=,|$)", "", prompt, flags=re.I)
        prompt = re.sub(r",\s*,+", ", ", prompt)
        prompt = re.sub(r"\s{2,}", " ", prompt).strip(" ,.")
        prompt = _ensure_guard(prompt, guard_en(region, facts["era"]))
    if "abstract" in issues:
        base = ", ".join(x for x in (look_en(region, facts["era"]), *subjects) if x)
        prompt = _prefix_anchor(base, anchor)
    if "fortress" in issues:
        # 만리장성 같은 성벽을 지우고 그 나라 축성 양식으로 다시 세운다 (v2.3.11)
        prompt = _drop_clauses(prompt, GREAT_WALL_WORDS)
        prompt = _add_positive(prompt, FORTRESS_LOOK.get(region, FORTRESS_LOOK["world"]))
        prompt = _ensure_guard(prompt, "no Great Wall of China, no endless brick wall, no beacon towers")
    if "portrait" in issues:
        prompt = _drop_clauses(prompt, PORTRAIT_WORDS)
        low = prompt.lower()
        if "full scene visible" not in low and "one third of the frame" not in low:
            prompt = "%s, %s" % (prompt.strip(" ,"),
                                 WIDE_FRAMING if facts["people"] else PLACE_FRAMING)
        scene["shot"] = "wide establishing shot"
    if "object" in issues and subjects:
        low = prompt.lower()
        missing, seen_tail = [], set()
        for ko in facts["objects"][:3]:
            s = OBJECT_KO_EN.get(ko) or ""
            tail = s.split(" ")[-1].lower() if s else ""
            if not tail or tail in low or tail in seen_tail:
                continue
            seen_tail.add(tail)
            missing.append(s)
        if missing:
            prompt = _add_positive(prompt, ", ".join(missing))
    if region != "world" and not _prompt_regions(prompt):
        prompt = _prefix_anchor(prompt, look_en(region, facts["era"]))
    if region != "world":
        prompt = _ensure_guard(prompt, guard_en(region, facts["era"]))
    # 시대·지역 못은 맨 앞에 둔다 — FLUX·Gemini 모두 앞 단어를 가장 세게 듣는다
    if anchor:
        prompt = re.sub(r"%s,?\s*" % re.escape(anchor), "", prompt, flags=re.I)
        prompt = _prefix_anchor(prompt, anchor)
    prompt = _cap(prompt)
    if prompt:
        scene["imagePromptEn"] = prompt

    if "keyword" in issues or not (scene.get("keyword_ko") or "").strip():
        ko, en = _rewrite_keywords(scene, facts)
        scene["keyword_ko"] = ko
        scene["keyword_en"] = en
    scene["searchQuery"] = _search_query(scene, facts)
    scene["camera"] = camera_for(scene, facts, index)
    scene["map"] = {"year": facts["year"], "bc": facts["bc"], "era": facts["era"],
                    "region": facts["region"], "objects": facts["objects"][:4],
                    "places": facts["places"][:4], "people": facts["people"][:4],
                    "camera": scene["camera"]}
    return scene, issues


def _rewrite_keywords(scene, facts):
    """대사 → 검색어(한국어·영어). 시대·지역·사물을 반드시 넣는다."""
    ko, en = [], []

    def add(seq, v):
        v = str(v or "").strip()
        if v and v.lower() not in [x.lower() for x in seq]:
            seq.append(v)

    if facts["region"] != "world":
        add(ko, REGION_KO.get(facts["region"], ""))
        add(en, REGION_SHORT_EN.get(facts["region"], ""))
    head = re.sub(r"^\d{3,4}년\s*[·:]?\s*", "", str(scene.get("heading") or "").strip())
    if head and len(head) <= 20 and REGION_KO.get(facts["region"], "") not in head:
        add(ko, head)
    for o in (facts["objects"] + facts["places"])[:3]:
        add(ko, o)
        add(en, re.sub(r"^(a|an|the)\s+", "", OBJECT_KO_EN.get(o) or PLACE_KO_EN.get(o) or ""))
    if facts["year"]:
        add(en, str(facts["year"]))
        add(ko, "%d년" % facts["year"])
    old_ko = str(scene.get("keyword_ko") or "").strip()
    old_en = str(scene.get("keyword_en") or "").strip()
    if old_ko and not _prompt_regions(old_ko) and len(ko) < 3:
        add(ko, old_ko)
    if old_en and not _prompt_regions(old_en) and len(en) < 3:
        add(en, old_en)
    if not ko:
        ko = _noun_tokens(scene.get("text") or "", 3)
    if not en:
        en = [REGION_SHORT_EN.get(facts["region"] or "world", "history")]
    return ", ".join(ko[:4])[:80], ", ".join(en[:4])[:80]


def _noun_tokens(text, limit=3):
    """한국어 낱말 후보 — 한글 2~6자, 흔한 말은 뺀다."""
    out = []
    for w in re.findall(r"[가-힣]{2,6}", str(text or "")):
        if w in STOP_KO or any(w.startswith(s) for s in STOP_KO):
            continue
        if w not in out:
            out.append(w)
        if len(out) >= limit:
            break
    return out


def _search_query(scene, facts):
    """사진(옛 사진·커먼즈) 검색어 — 영어 우선, 시대·지역·장소를 앞에."""
    pieces = []
    if facts["year"] and 1839 <= facts["year"] <= 1975:
        pieces.append(str(facts["year"]))
    elif facts["era"]:
        pieces.append({"ancient": "ancient", "medieval": "medieval",
                       "early_modern": "early modern", "modern": "modern",
                       "contemporary": "modern"}.get(facts["era"], ""))
    if facts["region"] != "world":
        pieces.append(REGION_SHORT_EN.get(facts["region"], ""))
    for p in (facts["places"] + facts["objects"])[:2]:
        pieces.append(re.sub(r"^(a|an|the)\s+", "",
                             PLACE_KO_EN.get(p) or OBJECT_KO_EN.get(p) or ""))
    q = ", ".join(x for x in pieces if x)
    if not q:
        q = str(scene.get("keyword_en") or "").strip()
    return q[:80]


def camera_for(scene, facts=None, index=0):
    """장면 성격 → 카메라 움직임 이름(engine/video.py 의 _motion 종류)."""
    facts = facts or scene_facts((scene or {}).get("text") or "")
    if facts.get("doc"):
        return "pan_right"          # 문서·유물은 옆으로 훑어 읽는 느낌
    if facts.get("battle") or facts.get("crowd"):
        return "zoom_out"           # 전투·군중은 넓게 물러나며
    if facts.get("places") and not facts.get("people"):
        return "pan_left"           # 장소·건축은 느린 패닝
    if facts.get("people"):
        return "zoom_in"            # 인물은 천천히 가까이
    return ("zoom_in", "pan_left", "pan_right", "zoom_out")[int(index or 0) % 4]


# ------------------------------------------------------------------ 여러 장면
CAMERA_CYCLE = ("zoom_in", "pan_left", "zoom_out", "pan_right")


def balance_cameras(scenes):
    """v2.3.15 — 카메라가 한 가지(예: 줌인)로 몰리지 않게 이웃 장면과 부드럽게 교차시킨다.

    성재님: "모든 장면을 똑같은 줌인만 하지 않고 줌인/줌아웃/좌우 패닝을 부드럽게 교차".
    대사 성격의 힌트(camera_for)는 살리되, 같은 움직임이 연달아 겹치거나
    한 종류가 절반을 넘으면 다른 움직임으로 바꾼다.
    """
    scenes = scenes if isinstance(scenes, list) else []
    n = len(scenes)
    cams = []
    for i, sc in enumerate(scenes):
        c = str((sc or {}).get("camera") or "").strip().lower()
        if c not in CAMERA_CYCLE:
            c = CAMERA_CYCLE[i % len(CAMERA_CYCLE)]
        cams.append(c)
    for i in range(1, n):
        if cams[i] == cams[i - 1]:
            for k in range(1, len(CAMERA_CYCLE) + 1):
                cand = CAMERA_CYCLE[(CAMERA_CYCLE.index(cams[i - 1]) + k) % len(CAMERA_CYCLE)]
                if i + 1 < n and cand == cams[i + 1]:
                    continue
                cams[i] = cand
                break
    counts = {}
    for c in cams:
        counts[c] = counts.get(c, 0) + 1
    if n >= 4 and counts:
        top = max(counts, key=counts.get)
        if counts[top] >= max(2, n * 0.5):
            alt = [k for k in CAMERA_CYCLE if k != top]
            ai = 0
            turn = 0
            for i in range(n):
                if cams[i] != top:
                    continue
                turn += 1
                if turn % 2 == 0:
                    cand = alt[ai % len(alt)]
                    ai += 1
                    if (i > 0 and cand == cams[i - 1]) or (i + 1 < n and cand == cams[i + 1]):
                        cand = alt[ai % len(alt)]
                        ai += 1
                    cams[i] = cand
    for i, sc in enumerate(scenes):
        if isinstance(sc, dict):
            sc["camera"] = cams[i]
    return cams


def enforce(scenes, log=None, category="", mode="", preset=""):
    """대본의 모든 장면을 점검·보정한다 (원본 목록을 그대로 고친다).

    반환: {'scenes','fixed','issues':{이름:수},'examples':[(장면번호, 이유)],'cameras':{}}
    """
    scenes = scenes if isinstance(scenes, list) else list(scenes or [])
    stats = {"scenes": len(scenes), "fixed": 0, "issues": {},
             "examples": [], "cameras": {}}
    if not scenes:
        return stats
    for i, sc in enumerate(scenes):
        try:
            chk = check_scene(sc)
        except Exception as ex:
            if log:
                log("장면 %d 매핑 점검을 건너뜁니다: %s" % (i + 1, str(ex)[:80]))
            continue
        for name in chk["issues"]:
            stats["issues"][name] = stats["issues"].get(name, 0) + 1
        if chk["issues"]:
            try:
                fixed, _iss = fix_scene(sc, chk, i)
            except Exception as ex:
                if log:
                    log("장면 %d 프롬프트를 다시 쓰지 못했습니다: %s" % (i + 1, str(ex)[:80]))
                continue
            fixed["no"] = sc.get("no") or (i + 1)
            scenes[i] = fixed
            stats["fixed"] += 1
            if len(stats["examples"]) < 4:
                stats["examples"].append((fixed["no"], ",".join(chk["issues"])))
        else:
            try:
                sc["camera"] = camera_for(sc, chk["facts"], i)
                if not (sc.get("searchQuery") or "").strip():
                    sc["searchQuery"] = _search_query(sc, chk["facts"])
            except Exception:
                sc.setdefault("camera", camera_for(sc, None, i))
        cam = scenes[i].get("camera") or "zoom_in"
        stats["cameras"][cam] = stats["cameras"].get(cam, 0) + 1
    # v2.3.15 — 같은 카메라만 몰리지 않게 교차(인물 장면이 많으면 줌인만 반복되던 문제)
    try:
        balance_cameras(scenes)
        stats["cameras"] = {}
        for sc in scenes:
            c = str((sc or {}).get("camera") or "")
            stats["cameras"][c] = stats["cameras"].get(c, 0) + 1
    except Exception:
        pass
    return stats


def map_text(stats):
    """로그 한 줄 — '장면 매핑 점검: 25장면 중 4장면을 대사에 맞게 다시 씀 (…)'"""
    stats = stats or {}
    n = int(stats.get("scenes") or 0)
    fixed = int(stats.get("fixed") or 0)
    if not n:
        return "장면 매핑 점검: 장면이 없습니다"
    if not fixed:
        return "장면 매핑 점검: %d장면 모두 대사와 그림 프롬프트·검색어가 맞습니다" % n
    label = {"region": "지역", "region_missing": "지역", "year": "시대", "cross_style": "화풍",
             "year_missing": "시대", "abstract": "추상배경", "portrait": "증명사진",
             "object": "사물누락", "keyword": "검색어", "no_prompt": "프롬프트없음"}
    merged = {}
    for k, v in (stats.get("issues") or {}).items():
        if not v:
            continue
        name = label.get(k, k)
        merged[name] = merged.get(name, 0) + int(v)
    parts = ["%s %d" % (k, v) for k, v in merged.items()]
    return ("장면 매핑 점검: %d장면 중 %d장면의 그림 프롬프트·검색어를 대사에 맞게 다시 썼습니다 (%s)"
            % (n, fixed, " · ".join(parts)))
