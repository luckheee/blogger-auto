"""
Gemini API(무료 등급)로 일반 생활정보 글 또는 유명인 사주 콘텐츠를 생성한다.
명리 데이터가 검증되지 않은 경우 원국·일주·십성·12운성·오행을 추정하지 않는다.
"""
import os
import json
import re
import time
import requests

GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


def _call_gemini(prompt: str) -> str:
    """Gemini 일시 장애(429/5xx) 시 지수형 대기 후 재시도한다."""
    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    api_key = os.environ["GEMINI_API_KEY"]
    url = GEMINI_URL.format(model=model)
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    last_error = None
    for attempt in range(5):
        try:
            resp = requests.post(
                url, params={"key": api_key}, json=payload, timeout=120
            )
            if resp.status_code == 429 or resp.status_code in (500, 502, 503, 504):
                if attempt < 4:
                    delay = (5, 15, 30, 60)[attempt]
                    print(
                        f"Gemini 일시 오류 HTTP {resp.status_code}; "
                        f"{delay}초 후 재시도 ({attempt + 1}/4)",
                        flush=True,
                    )
                    time.sleep(delay)
                    continue
            resp.raise_for_status()
            data = resp.json()
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_error = exc
            if attempt < 4:
                delay = (5, 15, 30, 60)[attempt]
                print(
                    f"Gemini 연결 오류; {delay}초 후 재시도 ({attempt + 1}/4): {exc}",
                    flush=True,
                )
                time.sleep(delay)
                continue
            raise
    if last_error:
        raise last_error
    raise RuntimeError("Gemini API 재시도 횟수를 초과했습니다.")


def _parse_json(raw: str) -> dict:
    raw = re.sub(r"^\x60\x60\x60(?:json)?", "", raw.strip())
    raw = re.sub(r"\x60\x60\x60$", "", raw.strip())
    return json.loads(raw)


def generate_post(topic: str) -> dict:
    prompt = f"""당신은 한국어 생활정보 블로그 작가입니다. 아래 주제로 블로그 글을 작성하세요.
주제: {topic}
요구사항:
- 검색 의도에 맞는 구체적인 제목
- 본문은 HTML(h2, h3, p, ul, li, strong) 형식, 1200~1800자
- 핵심 요약을 서두에 제시
- 확인되지 않은 통계나 수치를 만들지 말 것
- 마지막에 일반 정보 제공 목적이라는 안내 추가
다른 설명 없이 JSON만 응답: {{"title":"제목","html_body":"HTML 본문","image_query":"영어 이미지 검색어"}}"""
    raw = _call_gemini(prompt)
    return _parse_json(raw)



BRANCH_RELATIONS = {
    "육합": [("子","丑"),("寅","亥"),("卯","戌"),("辰","酉"),("巳","申"),("午","未")],
    "충": [("子","午"),("丑","未"),("寅","申"),("卯","酉"),("辰","戌"),("巳","亥")],
    "파": [("子","酉"),("丑","辰"),("寅","亥"),("卯","午"),("巳","申"),("未","戌")],
    "해": [("子","未"),("丑","午"),("寅","巳"),("卯","辰"),("申","亥"),("酉","戌")],
}
BRANCH_TRINES = [("삼합",("申","子","辰")),("삼합",("亥","卯","未")),("삼합",("寅","午","戌")),("삼합",("巳","酉","丑"))]
BRANCH_SEASONS = [("방합",("亥","子","丑")),("방합",("寅","卯","辰")),("방합",("巳","午","未")),("방합",("申","酉","戌"))]
BRANCH_PUNISHMENTS = [("삼형",("寅","巳","申")),("삼형",("丑","戌","未"))]

def pillar_chars(value: str) -> tuple[str, str]:
    match = re.search(r"([甲乙丙丁戊己庚辛壬癸])([子丑寅卯辰巳午未申酉戌亥])", value)
    if not match:
        raise ValueError(f"명식 기둥을 해석할 수 없습니다: {value}")
    return match.group(1), match.group(2)


def analyze_branch_relations(pillars: dict) -> str:
    positions = [("년지", pillar_chars(pillars["year"])[1]), ("월지", pillar_chars(pillars["month"])[1]), ("일지", pillar_chars(pillars["day"])[1])]
    found = []
    for i in range(len(positions)):
        for j in range(i + 1, len(positions)):
            pa, a = positions[i]
            pb, b = positions[j]
            pair = {a, b}
            for relation, pairs in BRANCH_RELATIONS.items():
                if any(pair == set(candidate) for candidate in pairs):
                    found.append(f"{pa} {a}–{pb} {b}: {relation}")
            if a == b and a in ("辰", "午", "酉", "亥"):
                found.append(f"{pa}·{pb} {a}{b}: 자형")
            if pair == {"子", "卯"}:
                found.append(f"{pa} {a}–{pb} {b}: 형(子卯刑)")
            for relation, pairs in [("형", [("寅","巳"),("巳","申"),("寅","申"),("丑","戌"),("戌","未"),("丑","未")])]:
                if any(pair == set(candidate) for candidate in pairs):
                    found.append(f"{pa} {a}–{pb} {b}: {relation}")
    branches = {branch for _, branch in positions}
    for relation, combos in BRANCH_TRINES + BRANCH_SEASONS + BRANCH_PUNISHMENTS:
        for combo in combos:
            if set(combo).issubset(branches):
                found.append(f"{relation}: {'·'.join(combo)} 세 글자 완성")
    found = list(dict.fromkeys(found))
    return "\n".join(found) if found else ""

ELEMENT_COLORS = {
    "목": ("#DDF3E8", "#176B45"),
    "화": ("#FCE2DE", "#A52D20"),
    "토": ("#FFF1C9", "#805B00"),
    "금": ("#E9EDF2", "#394452"),
    "수": ("#DCEBFA", "#174D83"),
}
STEM_ELEMENTS = {
    "甲":"목","乙":"목","丙":"화","丁":"화","戊":"토",
    "己":"토","庚":"금","辛":"금","壬":"수","癸":"수",
}
BRANCH_ELEMENTS = {
    "子":"수","丑":"토","寅":"목","卯":"목","辰":"토","巳":"화",
    "午":"화","未":"토","申":"금","酉":"금","戌":"토","亥":"수",
}
STEM_NAMES = {"甲":"갑","乙":"을","丙":"병","丁":"정","戊":"무","己":"기","庚":"경","辛":"신","壬":"임","癸":"계"}
BRANCH_NAMES = {"子":"자","丑":"축","寅":"인","卯":"묘","辰":"진","巳":"사","午":"오","未":"미","申":"신","酉":"유","戌":"술","亥":"해"}

TWELVE_STAGE = {
    "甲": ["목욕", "관대", "건록", "제왕", "쇠", "병", "사", "묘", "절", "태", "양", "장생"],
    "乙": ["병", "쇠", "제왕", "건록", "관대", "목욕", "장생", "양", "태", "절", "묘", "사"],
    "丙": ["태", "양", "장생", "목욕", "관대", "건록", "제왕", "쇠", "병", "사", "묘", "절"],
    "丁": ["절", "묘", "사", "병", "쇠", "제왕", "건록", "관대", "목욕", "장생", "양", "태"],
    "戊": ["태", "양", "장생", "목욕", "관대", "건록", "제왕", "쇠", "병", "사", "묘", "절"],
    "己": ["절", "묘", "사", "병", "쇠", "제왕", "건록", "관대", "목욕", "장생", "양", "태"],
    "庚": ["사", "묘", "절", "태", "양", "장생", "목욕", "관대", "건록", "제왕", "쇠", "병"],
    "辛": ["장생", "양", "태", "절", "묘", "사", "병", "쇠", "제왕", "건록", "관대", "목욕"],
    "壬": ["제왕", "쇠", "병", "사", "묘", "절", "태", "양", "장생", "목욕", "관대", "건록"],
    "癸": ["건록", "관대", "목욕", "장생", "양", "태", "절", "묘", "사", "병", "쇠", "제왕"],
}
BRANCH_ORDER = "子丑寅卯辰巳午未申酉戌亥"
BRANCH_HIDDEN_STEMS = {
    "子": ["癸"], "丑": ["己", "癸", "辛"], "寅": ["甲", "丙", "戊"],
    "卯": ["乙"], "辰": ["戊", "乙", "癸"], "巳": ["丙", "戊", "庚"],
    "午": ["丁", "己"], "未": ["己", "丁", "乙"], "申": ["庚", "壬", "戊"],
    "酉": ["辛"], "戌": ["戊", "辛", "丁"], "亥": ["壬", "甲"],
}
STEM_POLARITY = {
    "甲": "양", "丙": "양", "戊": "양", "庚": "양", "壬": "양",
    "乙": "음", "丁": "음", "己": "음", "辛": "음", "癸": "음",
}
def _ten_god(day_stem: str, other_stem: str) -> str:
    day_element, other_element = STEM_ELEMENTS[day_stem], STEM_ELEMENTS[other_stem]
    same = STEM_POLARITY[day_stem] == STEM_POLARITY[other_stem]
    generates = {"목": "화", "화": "토", "토": "금", "금": "수", "수": "목"}
    controls = {"목": "토", "토": "수", "수": "화", "화": "금", "금": "목"}
    if day_element == other_element:
        return "비견" if same else "겁재"
    if generates[day_element] == other_element:
        return "식신" if same else "상관"
    if controls[day_element] == other_element:
        return "편재" if same else "정재"
    if controls[other_element] == day_element:
        return "편관" if same else "정관"
    return "편인" if same else "정인"

def _colored_pillar_cell(char: str, element: str, ten_god: str, extra: str = "") -> str:
    bg, fg = ELEMENT_COLORS[element]
    return (f'<td style="background:{bg};color:{fg};text-align:center;padding:12px 8px;'
            f'border:1px solid #d8d8d8;vertical-align:middle;">'
            f'<strong>{element}</strong><br><span style="font-size:1.2em;font-weight:700;">{char}</span>'
            f'<br><small>{element} · {ten_god}</small>{extra}</td>')

def build_colored_pillar_table(chart: dict) -> str:
    # 사용자가 지정한 배열: 시주 → 일주 → 월주 → 년주
    keys = ("hour", "day", "month", "year")
    headings = ("시주", "일주", "월주", "년주")
    parsed = [pillar_chars(chart[key]) if chart.get(key) else None for key in keys]
    day_stem = pillar_chars(chart["day"])[0]

    def unknown_cell():
        return '<td style="text-align:center;padding:12px 8px;border:1px solid #d8d8d8;background:#f3f3f3;"><strong style="font-size:1.2em;">X</strong></td>'

    stem_cells, branch_cells, stage_cells = [], [], []
    for pillar in parsed:
        if pillar is None:
            stem_cells.append(unknown_cell())
            branch_cells.append(unknown_cell())
            stage_cells.append(unknown_cell())
            continue
        stem, branch = pillar
        stem_cells.append(_colored_pillar_cell(
            STEM_NAMES[stem], STEM_ELEMENTS[stem], _ten_god(day_stem, stem)))
        hidden_html = "<br>".join(
            f'<small>{STEM_NAMES[item]}: {_ten_god(day_stem, item)}</small>'
            for item in BRANCH_HIDDEN_STEMS[branch])
        branch_cells.append(_colored_pillar_cell(
            BRANCH_NAMES[branch], BRANCH_ELEMENTS[branch],
            "지장간 십성", f'<br>{hidden_html}'))
        stage = TWELVE_STAGE[day_stem][BRANCH_ORDER.index(branch)]
        stage_cells.append(
            f'<td style="text-align:center;padding:8px;border:1px solid #d8d8d8;'
            f'background:#fafafa;"><strong>{stage}</strong></td>')

    heading_cells = "".join(
        f'<th style="padding:9px;border:1px solid #d8d8d8;background:#f5f5f5;">{heading}</th>'
        for heading in headings)
    legend = " ".join(
        f'<span style="display:inline-block;background:{bg};color:{fg};padding:4px 8px;'
        f'margin:3px;border-radius:4px;">{element}</span>'
        for element, (bg, fg) in ELEMENT_COLORS.items())
    return (
        '<h2>출생정보와 만세력</h2>'
        '<p>표 배열은 시주·일주·월주·년주 순서입니다. 출생 시각 미상으로 시주의 천간과 지지는 X로 표시했습니다. '
        '십성은 일간 기준이며 지지는 지장간별 십성을 표시했습니다. 12운성은 일간 기준입니다.</p>'
        '<div style="overflow-x:auto;"><table style="border-collapse:collapse;width:100%;text-align:center;">'
        f'<thead><tr><th style="padding:9px;border:1px solid #d8d8d8;background:#f5f5f5;"></th>{heading_cells}</tr></thead><tbody>'
        f'<tr><th style="padding:9px;border:1px solid #d8d8d8;">천간</th>{"".join(stem_cells)}</tr>'
        f'<tr><th style="padding:9px;border:1px solid #d8d8d8;">지지·지장간</th>{"".join(branch_cells)}</tr>'
        f'<tr><th style="padding:9px;border:1px solid #d8d8d8;">12운성</th>{"".join(stage_cells)}</tr>'
        '</tbody></table></div>'
        f'<p style="margin-top:8px;">오행 색상 범례: {legend}</p>'
    )

def generate_celebrity_post(person: dict) -> dict:
    chart = person.get("chart")
    if not chart or not all(chart.get(k) for k in ("year", "month", "day")):
        raise ValueError(f"{person.get('name')}의 검증된 년주·월주·일주 자료가 없어 발행을 중단합니다.")

    birth_date = person.get("birth_date")
    calendar_note = person.get("birth_information_note", "")
    role_sources = person.get("current_role_sources", [])
    chart_source = chart.get("source", "")
    sources = person.get("sources", [])
    branch_relations = analyze_branch_relations(chart)
    prompt = f"""당신은 한국어 유명인 명리 분석 블로그의 사실 검증 담당 편집자입니다.
아래에 제공된 인물 정보와 이미 검증된 명식만 사용해 글을 작성하세요.

[격국 분석 참고 기준: 자평진전 계열 10정격]
아래 기준은 사용자가 제공한 편집 참고자료를 바탕으로 한 자평진전 계열의 기본 분류다. 모든 명리 학파가 동일하게 적용하는 절대 규칙으로 서술하지 말고, 학파별 차이가 있을 수 있음을 유의한다.
- 10정격은 정관격·편관격·정인격·편인격·식신격·상관격·정재격·편재격의 8격과 건록격·양인격을 합한 체계로 다룬다.
- 기본 판정은 월지의 지장간을 기준으로 한다. 월지 지장간 중 천간에 투간한 글자의 십성을 우선 살피고, 투간이 없으면 본기를 참고한다. 복수 투간이나 본기·중기·여기가 경합하는 경우에는 본기 우선 등을 하나의 참고 원칙으로 제시하되, 학파 차이가 있어 단정하지 않는다.
- 일간 기준 십성의 오행·음양 관계: 같은 오행은 같은 음양 비견/다른 음양 겁재, 내가 생하는 오행은 같은 음양 식신/다른 음양 상관, 내가 극하는 오행은 같은 음양 편재/다른 음양 정재, 나를 극하는 오행은 같은 음양 편관/다른 음양 정관, 나를 생하는 오행은 같은 음양 편인/다른 음양 정인이다.
- 식신격: 월지에서 식신이 격을 이루는 경우. 갑목 일간의 병화가 예시. 상관격: 상관이 격을 이루는 경우. 갑목 일간의 정화가 예시.
- 편재격: 편재가 격을 이루는 경우. 갑목 일간의 무토가 예시. 정재격: 정재가 격을 이루는 경우. 갑목 일간의 기토가 예시.
- 편관격(칠살격): 편관이 격을 이루는 경우. 갑목 일간의 경금이 예시. 정관격: 정관이 격을 이루는 경우. 갑목 일간의 신금이 예시.
- 편인격(효신격): 편인이 격을 이루는 경우. 갑목 일간의 임수가 예시. 정인격: 정인이 격을 이루는 경우. 갑목 일간의 계수가 예시.
- 건록격: 월지가 해당 일간의 건록 자리인지 확인한다. 대표 관계는 甲-寅, 乙-卯, 丙-巳, 丁-午, 戊-巳, 己-午, 庚-申, 辛-酉, 壬-亥, 癸-子다. 戊·己는 화토동법에 따라 丙·丁과 록 자리를 공유하는 전통 체계를 참고한다.
- 양인격: 양간 甲·丙·戊·庚·壬에 한해 월지가 양인 자리인지 확인한다. 대표 관계는 甲-卯, 丙-午, 戊-午, 庚-酉, 壬-子다. 戊는 화토동법을 적용한다. 음간에는 양인격을 부여하지 않는다.
- 격국 성립 여부만으로 성격·직업·성공을 사실처럼 예측하지 않는다. 성격(成格)·파격(破格)은 격을 돕거나 손상하는 구조가 실제 명식에서 확인될 때만 근거를 제시한다. 예: 식신격에서 편인이 식신을 극하는 효신탈식.
- 격국별 용신 방향은 고정 공식처럼 제시하지 않는다. 신강·신약, 투간·통근, 제화·생조, 전체 명식과 대운을 함께 보아야 하며 출생 시각이 없는 명식에서는 용신을 확정하지 않는다.
- 격국을 판정할 자료가 부족하거나 복수 후보가 경합하면 '격국 판정 보류' 또는 '격국 후보'라고 명시하고, 임의로 하나를 선택하지 않는다.
- 글에 격국을 언급할 경우 월지, 해당 지장간, 투간 여부, 일간 기준 십성이라는 판정 근거를 함께 적는다.

[인물 기본 정보]
이름: {person.get('name')}
분야: {person.get('category')}
출생일: {birth_date} ({person.get('birth_date_calendar')})
출생지: {person.get('birth_place', '미상')}
출생정보 주의: {calendar_note}
현재 직업/공적 역할(기준일 {person.get('current_role_checked_at')}): {person.get('current_role')}
현재 직업 출처: {json.dumps(role_sources, ensure_ascii=False)}

[검증된 사주 원국]
년주: {chart['year']}
월주: {chart['month']}
일주: {chart['day']}
시주: 출생 시각 미상으로 제외
명식 출처: {chart_source}

[반드시 포함할 구성]
1. 인물 소개: 이름과 현재 직업·활동을 사실에 근거해 약 3문장으로 소개.
2. 출생정보와 만세력: 반드시 시주·일주·월주·년주 순으로 열을 배치한다. 출생 시각 미상인 경우에도 시주 열을 삭제하지 말고 시주의 천간·지지 칸에 각각 X를 표시한다. 천간·지지·지장간 십성·12운성을 표시한다. 천간 십성은 일간 기준으로 표시하고, 지지는 지장간 각각의 십성을 표시한다. 12운성은 일간 기준으로 시지(미상 X)·일지·월지·년지 각각을 표시한다. 각 글자의 오행 색상(목 연녹색, 화 연한 빨강, 토 연노랑, 금 연회색, 수 연파랑)과 범례를 유지한다.
3. 오행 분석: 제공된 세 기둥의 천간·지지와 지장간을 구분. 원국의 여섯 글자만 단순 집계해 최종 오행 강약·용신을 단정하지 말 것.
4. 십성 분석: 일간을 기준으로 각 천간과 지장간의 십성을 계산해 설명. 자신 없거나 계산 근거가 없는 항목은 만들어내지 말 것.
5. 12운성 분석: 일간 기준으로 년지·월지·일지의 12운성을 설명. 확신할 수 없으면 생략하고 근거 부족을 명시.
6. 형·충·파·해·합: 계산 결과에 실제로 존재하는 관계만 별도 소제목으로 다룬다. 관계가 하나도 없으면 이 섹션 자체를 만들지 않는다. 관계가 있으면 해당 지지와 관계명을 정확히 밝히고, 전통 명리학에서 그 관계에 부여하는 상징적 특징을 구체적으로 풀어 쓴다. 예를 들어 진진자형이 있으면 "진진자형이 있어 전통 명리학에서는 …한 경향으로 해석하기도 한다"처럼 원국과 해석을 연결한다. 실제 인물의 성격·행동·정신건강을 사실처럼 판정하지 말고 가능성·상징 해석으로 표현한다. 계산 결과에 없는 관계는 추가하지 않는다.
7. 현재 활동과 사주 원국 비교: 먼저 현재 직업·역할의 객관적 사실을 정리한 뒤, 원국의 확인된 구성과 전통 명리학 상징을 비교. 실제 직업적 성공의 원인이 사주라고 주장하거나 인물의 성격·능력·건강·정치적 성향을 사주로 판정하지 말 것. 유사점은 해석적 관찰로만 표현.
8. 종합 해석: 확인된 원국에 한정해 균형 있게 설명.
9. 격국 분석(자료가 충분할 때만): 자평진전 계열 10정격 기준으로 월지·지장간·투간·일간 기준 십성을 확인한다. 판정 근거가 명확하면 격국과 상징적 의미를 설명하고, 불충분하거나 복수 후보면 판정을 보류한다. 10. 자료 및 참고: 아래 링크를 본문 하단에 표시.
출생 시각 미상임을 명확히 적고, 시주·대운 시작 나이·용신을 확정하지 말 것.

[자료 URL]
{json.dumps(sources, ensure_ascii=False)}

작성 규칙:
- 1300~2000자 내외의 충실한 한국어 HTML. h2, h3, p, ul, li, table, strong 사용.
- 만세력 원국은 반드시 위 제공값 그대로 사용. 바꾸거나 새로 계산하지 말 것.
- 현재 직업은 제공된 역할과 출처 범위에서만 설명. 최신 상태를 임의로 확대하지 말 것.
- 정치인은 정책 평가·지지·반대 없이 직책과 공개 약력만 사실적으로 설명.
- 명리학은 전통적 상징 해석이며 과학적 인과관계나 미래 예측이 아니라는 고지를 포함.
- 기업인은 재벌 총수·그룹 창업자·주요 기업 창업자도 포함한다. 기업 활동과 직책은 출처에 확인된 역사적 사실만 쓴다.
- image_query는 인물 또는 분야와 관련된 영어 검색어로 작성.
- labels에는 '유명인사주','명리학'과 분야별 라벨 중 적절한 것을 포함.
다른 설명 없이 JSON만 응답:
{{"title":"제목","html_body":"HTML 본문","image_query":"English image query","labels":["유명인사주","명리학"]}}"""
    data = None
    parse_error = None
    for attempt in range(2):
        retry_instruction = (
            "\\n\\n중요: 반드시 유효한 JSON 객체 하나만 출력하세요. "
            "모든 문자열 내부의 큰따옴표와 줄바꿈은 JSON 규칙에 맞게 이스케이프하세요. "
            "마크다운 코드펜스나 JSON 앞뒤 설명은 절대 넣지 마세요."
            if attempt else ""
        )
        raw = _call_gemini(prompt + retry_instruction)
        try:
            data = _parse_json(raw)
            break
        except json.JSONDecodeError as exc:
            parse_error = exc
            print(f"Gemini JSON 파싱 실패, 재생성 시도 {attempt + 1}/2: {exc}", file=sys.stderr)
    if data is None:
        raise ValueError(f"Gemini가 두 차례 유효한 JSON을 반환하지 않았습니다: {parse_error}")
    if not data.get("title") or not data.get("html_body"):
        raise ValueError("Gemini가 제목 또는 본문을 생성하지 못했습니다.")
    if "현재 활동과 사주 원국 비교" not in data["html_body"]:
        raise ValueError("필수 섹션 '현재 활동과 사주 원국 비교'가 누락되어 발행을 중단합니다.")
    # 만세력 표는 모델의 임의 서식에 맡기지 않고 검증된 원국 데이터로 직접 구성한다.
    colored_table = build_colored_pillar_table(chart)
    manse_section = re.compile(
        r"<h[23][^>]*>\s*출생정보와\s*만세력\s*</h[23]>.*?(?=<h[23][^>]*>|$)",
        flags=re.I | re.S,
    )
    if manse_section.search(data["html_body"]):
        data["html_body"] = manse_section.sub(colored_table, data["html_body"], count=1)
    else:
        first_heading = re.search(r"<h[23][^>]*>", data["html_body"], flags=re.I)
        insert_at = first_heading.start() if first_heading else 0
        data["html_body"] = data["html_body"][:insert_at] + colored_table + data["html_body"][insert_at:]
    if branch_relations.strip():
        relation_rows = "".join(
            f"<tr><td>{line}</td></tr>" for line in branch_relations.splitlines()
        )
        if "원국 지지의 형·충·파·해·합" not in data["html_body"]:
            data["html_body"] += (
                "<h2>원국 지지의 형·충·파·해·합</h2>"
                "<table><tbody>" + relation_rows + "</tbody></table>"
            )
    source_items = []
    for url in dict.fromkeys(sources + role_sources + ([chart_source] if chart_source else [])):
        source_items.append(f'<li><a href="{url}" target="_blank" rel="noopener">{url}</a></li>')
    data["html_body"] += "<h2>자료 및 참고</h2><ul>" + "".join(source_items) + "</ul>"
    allowed = {"유명인사주", "명리학", "오행", "십성", "12운성", "12신살", "정치인", "운동선수", "연예인", "기업인"}
    category_label = {"politician": "정치인", "athlete": "운동선수", "entertainer": "연예인", "businessperson": "기업인"}.get(person.get("category"))
    labels = [x for x in data.get("labels", []) if x in allowed]
    for required in ("유명인사주", "명리학", category_label):
        if required and required not in labels:
            labels.append(required)
    data["labels"] = labels
    return data

if __name__ == "__main__":
    import sys
    result = generate_post(sys.argv[1] if len(sys.argv) > 1 else "테스트 주제")
    print(json.dumps(result, ensure_ascii=False, indent=2))
