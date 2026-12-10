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
    prompt = f"""당신은 한국어 명리·인물 분석 블로그의 사실 검증 담당 편집자입니다.
아래 인물 데이터만 근거로 글을 작성하세요.
인물 데이터: {json.dumps(person, ensure_ascii=False)}
엄격한 작성 원칙:
- 출생 날짜의 양력/음력 기준이 unknown이면 사주 원국과 일주를 계산하거나 단정하지 마세요.
- 출생 시간이 없으면 시주를 추정하지 마세요.
- 확인되지 않은 십성, 12운성, 12신살, 오행 분포를 만들어내지 마세요.
- 검증 가능한 출생정보의 한계와 명리 분석에 필요한 추가 정보를 독자에게 명확히 설명하세요.
- 인물의 공개 활동과 생애는 사실과 해석을 구분하고, 건강·수명·재물운을 예언하지 마세요.
- 1200~1800자 HTML 글로 작성하고 제목, 본문, 이미지 검색어, 라벨 배열을 JSON으로 반환하세요.
- 라벨은 확인 가능한 명리 특성이 없으면 ["유명인사주", "명리학", "오행", "십성"]만 사용하세요.
- 라벨은 # 기호 없이 작성하세요.
다른 설명 없이 JSON 형식만 응답: {{"title":"제목","html_body":"HTML 본문","image_query":"영어 이미지 검색어","labels":["유명인사주","명리학","오행","십성"]}}"""
    raw = _call_gemini(prompt)
    data = _parse_json(raw)
    allowed = {"유명인사주", "명리학", "오행", "십성", "12운성", "12신살"}
    data["labels"] = [x for x in data.get("labels", []) if x in allowed]
    if not data["labels"]:
        data["labels"] = ["유명인사주", "명리학", "오행", "십성"]
    return data


if __name__ == "__main__":
    import sys
    result = generate_post(sys.argv[1] if len(sys.argv) > 1 else "테스트 주제")
    print(json.dumps(result, ensure_ascii=False, indent=2))
