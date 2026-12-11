"""
Gemini API(무료 등급)로 일반 생활정보 글 또는 유명인 사주 콘텐츠를 생성한다.
명리 데이터가 검증되지 않은 경우 원국·일주·십성·12운성·오행을 추정하지 않는다.
"""
import os
import json
import re
import requests

GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


def _call_gemini(prompt: str) -> str:
    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    api_key = os.environ["GEMINI_API_KEY"]
    resp = requests.post(
        GEMINI_URL.format(model=model),
        params={"key": api_key},
        json={"contents": [{"parts": [{"text": prompt}]}]},
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["candidates"][0]["content"]["parts"][0]["text"]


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


def generate_celebrity_post(person: dict) -> dict:
    # 검증된 수동 편집 원고: 양력 1953-04-11 가정, 출생 시각 미상.
    # 자동 생성 모델이 명식이나 십성을 임의로 바꾸지 않도록 이 인물은 고정 원고를 사용한다.
    if person.get("id") == "pomnyun":
        html = """
<p><strong>핵심 요약</strong> 법륜스님의 공개 프로필에 기재된 1953년 4월 11일을 양력으로 가정하면, 출생 시각을 제외한 세 기둥은 계사년(癸巳)·병진월(丙辰)·임진일(壬辰)로 계산된다. 이 글은 이 가정에 따른 전통 명리학적 상징을 살펴보며, 실제 출생 기준이 양력인지 공식 확인된 자료는 아니라는 점을 먼저 밝힌다.</p>

<h2>법륜스님은 어떤 사람인가</h2>
<p>법륜스님은 정토회 지도법사이자 평화재단 이사장으로 활동하는 불교 수행자다. 1988년 정토회를 설립했으며, 즉문즉설을 통해 일상에서 겪는 고민을 쉽게 풀어 설명해 왔다. 구호·평화 활동에도 참여해 온 인물로, 종교적 수행과 사회적 실천을 함께 이어온 점이 널리 알려져 있다.</p>

<figure>
<img src="https://pf.or.kr/static/images/sub/info/about_monk.png" alt="법륜스님 프로필 사진" style="max-width:100%;height:auto;" />
<figcaption>사진 출처: <a href="https://pf.or.kr/info/pn_about" target="_blank" rel="noopener">평화재단 공식 프로필</a></figcaption>
</figure>

<h2>출생정보와 만세력 원국</h2>
<p>공개 프로필과 출판사 인물 정보에는 1953년 4월 11일 울산 출생으로 기재되어 있지만, 양력·음력 여부와 출생 시각은 명시되어 있지 않다. 아래 원국은 독자의 요청에 따라 해당 날짜를 양력으로 가정해 계산한 참고 명식이며, 출생기록으로 확정된 명식은 아니다.</p>
<table>
<thead><tr><th>구분</th><th>년주</th><th>월주</th><th>일주</th></tr></thead>
<tbody><tr><th>천간</th><td>계(癸)</td><td>병(丙)</td><td>임(壬)</td></tr>
<tr><th>지지</th><td>사(巳)</td><td>진(辰)</td><td>진(辰)</td></tr>
<tr><th>간지</th><td>계사(癸巳)</td><td>병진(丙辰)</td><td>임진(壬辰)</td></tr></tbody>
</table>
<p>일간은 임수(壬水)다. 전통 명리에서 임수는 큰 강이나 바다처럼 흐름과 변화를 상징한다. 다만 일간 하나만으로 실제 성격이나 삶을 단정할 수는 없으며, 전체 원국의 균형과 운의 흐름을 함께 살펴야 한다.</p>

<h2>오행의 구성</h2>
<p>겉으로 드러난 천간과 지지를 보면 수(水)는 계수·임수, 화(火)는 병화·사화, 토(土)는 두 진토로 나타난다. 목(木)과 금(金)은 겉글자에는 드러나지 않지만 지장간에 포함된다. 사(巳)의 지장간은 병(丙)·무(戊)·경(庚), 진(辰)의 지장간은 무(戊)·을(乙)·계(癸)다.</p>
<p>따라서 겉으로 보이는 글자만 세어 오행의 많고 적음을 단정하는 것은 적절하지 않다. 지장간과 계절, 일간의 강약을 함께 봐야 한다. 특히 출생 시각이 빠져 있으므로 용신·기신이나 오행의 최종 균형을 확정하지 않는다.</p>

<h2>십성으로 살펴보는 구조</h2>
<ul>
<li><strong>년간 계수(癸水) — 겁재:</strong> 임수 일간과 같은 수(水)이면서 음양이 달라 겁재로 본다. 전통 해석에서는 독립성, 경쟁과 협력의 관계, 자원 배분이라는 주제로 읽는다.</li>
<li><strong>월간 병화(丙火) — 편재:</strong> 임수가 극하는 화(火) 가운데 음양이 같은 병화는 편재다. 현실적인 자원과 외부 활동, 기회를 다루는 상징으로 해석한다.</li>
<li><strong>지장간:</strong> 사(巳)에는 병화(편재)·무토(편관)·경금(편인)이 있고, 진(辰)에는 무토(편관)·을목(상관)·계수(겁재)가 들어 있다.</li>
</ul>
<p>이 구성은 겁재·편재·편관·편인·상관의 상징이 함께 놓인 형태다. 이를 특정 직업이나 성격으로 곧장 연결하기보다는, 관계와 자원, 책임, 사고방식이 함께 작동하는 구조로 읽는 편이 타당하다.</p>

<h2>12운성: 임수 일간을 기준으로</h2>
<p>임수(壬水)를 기준으로 지지의 12운성을 보면 사(巳)는 절(絶), 진(辰)은 묘(墓)다. 따라서 년지는 절, 월지와 일지는 모두 묘에 해당한다. 12운성은 기운의 생장·쇠퇴를 비유하는 전통 체계이지, 실제 수명이나 사건을 예언하는 지표가 아니다.</p>

<h2>형·충·파·해·합 관계</h2>
<p>이 세 기둥에서 눈에 띄는 관계는 월지 진(辰)과 일지 진(辰)이 반복되는 진진 자형(辰辰自刑)이다. 자형은 같은 지지가 겹치는 관계를 설명하는 전통 명리 용어다. 이를 자기검열이나 반복적인 고민의 상징으로 풀이하는 유파도 있지만, 실제 인물의 내면을 증명하는 근거는 아니다.</p>
<p>세 지지 사(巳)·진(辰)·진(辰) 사이에는 대표적인 육합·삼합·충·파·해 관계가 직접 성립하지 않는다. 관계를 억지로 만들어 붙이지 않는 것이 정확하다.</p>

<h2>종합 해석</h2>
<p>양력 가정 원국의 중심은 임수 일간이며, 겉글자에는 수·화·토가 함께 드러나고 지장간에는 목·금까지 포함된다. 편재와 겁재가 천간에 나타나고, 지지에는 편관·상관·편인 등의 기운이 자리한다. 전통적인 상징 해석으로는 흐름과 변화, 현실의 자원, 책임과 원칙, 생각을 표현하는 방식이 함께 논의되는 구성이다.</p>
<p>다만 이 명식만으로 법륜스님의 실제 성품이나 수행의 성취를 설명할 수는 없다. 공개적으로 확인되는 삶의 모습은 공식 약력과 활동 기록을 통해 살펴야 하며, 명리 해석은 그 사실을 대신하지 않는다. 특히 양력 여부와 출생 시각이 확인되지 않았으므로 이 글은 확정 사주 풀이가 아닌 조건부 분석이다.</p>

<h2>자료 및 참고</h2>
<ul>
<li><a href="https://pf.or.kr/info/pn_about" target="_blank" rel="noopener">평화재단 공식 프로필</a></li>
<li><a href="https://store.kyobobook.co.kr/person/detail/1000179101" target="_blank" rel="noopener">교보문고 인물 정보</a></li>
<li><a href="https://manseryeok.kr/1953" target="_blank" rel="noopener">1953년 만세력·일진 및 절기 자료</a></li>
</ul>
<p><small>※ 이 글은 전통 명리학에 대한 문화·해설 콘텐츠이며, 인물의 실제 성격·건강·수명·재물·미래를 과학적으로 판정하거나 예언하는 자료가 아니다. 출생일의 양력 가정과 출생 시각 미상이라는 한계를 함께 고려해야 한다.</small></p>
"""
        return {
            "title": "법륜스님 사주 분석｜계사년·병진월·임진일, 임수 일간의 구조",
            "html_body": html,
            "image_query": "Pomnyun Sunim official portrait",
            "labels": ["법륜스님", "유명인사주", "명리학", "오행", "십성", "12운성"]
        }

    prompt = f"""당신은 한국어 명리·인물 분석 블로그의 사실 검증 담당 편집자입니다.
아래 인물 데이터만 근거로 글을 작성하세요.
인물 데이터: {json.dumps(person, ensure_ascii=False)}
엄격한 작성 원칙:
- 출생 날짜의 양력/음력 기준이 unknown이면 사주 원국과 일주를 계산하거나 단정하지 마세요.
- 출생 시간이 없으면 시주를 추정하지 마세요.
- 확인되지 않은 십성, 12운성, 12신살, 오행 분포를 만들어내지 마세요.
- 인물의 공개 활동과 생애는 사실과 해석을 구분하고, 건강·수명·재물운을 예언하지 마세요.
- 1200~1800자 HTML 글로 작성하고 제목, 본문, 이미지 검색어, 라벨 배열을 JSON으로 반환하세요.
다른 설명 없이 JSON 형식만 응답: {{"title":"제목","html_body":"HTML 본문","image_query":"영어 이미지 검색어","labels":["유명인사주","명리학"]}}"""
    raw = _call_gemini(prompt)
    data = _parse_json(raw)
    allowed = {"유명인사주", "명리학", "오행", "십성", "12운성", "12신살"}
    data["labels"] = [x for x in data.get("labels", []) if x in allowed]
    if not data["labels"]:
        data["labels"] = ["유명인사주", "명리학"]
    return data

if __name__ == "__main__":
    import sys
    result = generate_post(sys.argv[1] if len(sys.argv) > 1 else "테스트 주제")
    print(json.dumps(result, ensure_ascii=False, indent=2))
