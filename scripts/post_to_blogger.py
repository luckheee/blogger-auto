"""
환경변수 POST_MODE=general|celebrity 에 따라 Blogger 글을 생성·발행한다.
유명인 모드에서는 scripts/people.json의 인물 데이터를 사용한다.
"""
import os
import sys
import json
import datetime
import random
import time
import re
import requests
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(__file__))
from generate_post import generate_post, generate_celebrity_post, build_colored_pillar_table

BASE_DIR = os.path.dirname(__file__)
KEYWORDS_PATH = os.path.join(BASE_DIR, "keywords.json")
PEOPLE_PATH = os.path.join(BASE_DIR, "people.json")
BLOGGER_POST_URL = "https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts/"
TOKEN_URL = "https://oauth2.googleapis.com/token"
UNSPLASH_URL = "https://api.unsplash.com/photos/random"


def pick_todays_topic() -> str:
    with open(KEYWORDS_PATH, "r", encoding="utf-8") as f:
        topics = json.load(f)["topics"]
    now = datetime.datetime.utcnow() + datetime.timedelta(hours=9)
    day_index = now.timetuple().tm_yday
    slot = 0 if now.hour < 12 else 1
    return topics[(day_index * 2 + slot) % len(topics)]


def load_person(person_id: str) -> dict:
    with open(PEOPLE_PATH, "r", encoding="utf-8") as f:
        people = json.load(f)
    if person_id not in people:
        raise ValueError(f"등록되지 않은 인물 ID: {person_id}")
    return people[person_id]


def load_all_people() -> dict:
    with open(PEOPLE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def person_name_aliases(person: dict) -> list[str]:
    names = [person.get("name", "")]
    if person.get("id") == "iu":
        names += ["이지은", "아이유"]
    return [name for name in names if name]


def find_already_used_person_ids(access_token: str, people: dict) -> set[str]:
    """Blogger 글 제목 또는 내부 인물 ID 메타데이터로 이미 사용된 인물을 확인한다."""
    blog_id = os.environ["BLOGGER_BLOG_ID"]
    url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts"
    params = {"access_token": access_token, "maxResults": 500, "status": ["LIVE", "SCHEDULED", "DRAFT"]}
    used = set()
    page_token = None
    while True:
        query = dict(params)
        if page_token:
            query["pageToken"] = page_token
        response = requests.get(url, params=query, timeout=30)
        response.raise_for_status()
        data = response.json()
        for post in data.get("items", []):
            title = post.get("title", "").casefold()
            content = post.get("content", "")
            for person_id in people:
                if f"blogger-auto-person-id:{person_id}".casefold() in content.casefold():
                    used.add(person_id)
            for person_id, person in people.items():
                if any(alias.casefold() in title for alias in person_name_aliases(person)):
                    used.add(person_id)
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    print(f"기존 발행·예약·초안 제목/메타데이터에서 확인된 인물: {len(used)}명")
    return used


def remove_duplicate_scheduled_people(access_token: str, people: dict) -> int:
    """예약 중복을 점검만 한다. 기존 예약 글은 자동 삭제하지 않는다."""
    blog_id = os.environ["BLOGGER_BLOG_ID"]
    base_url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts"
    params = {"access_token": access_token, "maxResults": 500, "status": ["SCHEDULED"]}
    posts = []
    page_token = None
    while True:
        query = dict(params)
        if page_token:
            query["pageToken"] = page_token
        response = requests.get(base_url, params=query, timeout=30)
        response.raise_for_status()
        data = response.json()
        posts.extend(data.get("items", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break

    seen_people = {}
    seen_slots = {}
    warnings = 0
    from zoneinfo import ZoneInfo
    for post in posts:
        title = post.get("title", "").casefold()
        content = post.get("content", "")
        matched_ids = [
            person_id for person_id, person in people.items()
            if f"blogger-auto-person-id:{person_id}".casefold() in content.casefold()
            or any(alias.casefold() in title for alias in person_name_aliases(person))
        ]
        published = post.get("published")
        try:
            scheduled_at = datetime.datetime.fromisoformat(published.replace("Z", "+00:00")).astimezone(ZoneInfo("Asia/Seoul"))
            slot_key = scheduled_at.strftime("%Y-%m-%d %H:%M")
        except (AttributeError, ValueError):
            slot_key = None
        if len(matched_ids) == 1:
            person_id = matched_ids[0]
            if person_id in seen_people:
                warnings += 1
                print(f"중복 인물 예약 감지(삭제하지 않음): {person_id} / {post.get('title')}")
            else:
                seen_people[person_id] = post.get("id")
        elif len(matched_ids) > 1:
            warnings += 1
            print(f"인물 식별이 모호한 예약(삭제하지 않음): {post.get('title')}")
        if slot_key:
            if slot_key in seen_slots:
                warnings += 1
                print(f"예약 시각 중복 감지(삭제하지 않음): {slot_key} / {post.get('title')}")
            else:
                seen_slots[slot_key] = post.get("id")
    print(f"기존 예약 점검: {len(posts)}건 / 중복·모호성 경고 {warnings}건 / 자동 삭제 0건")
    return 0


def find_reserved_publish_times(access_token: str) -> set[str]:
    """이미 예약된 발행 시각을 KST 기준으로 반환한다."""
    from zoneinfo import ZoneInfo
    blog_id = os.environ["BLOGGER_BLOG_ID"]
    url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts"
    params = {"access_token": access_token, "maxResults": 500, "status": ["SCHEDULED"]}
    reserved = set()
    page_token = None
    kst = ZoneInfo("Asia/Seoul")
    while True:
        query = dict(params)
        if page_token:
            query["pageToken"] = page_token
        response = requests.get(url, params=query, timeout=30)
        response.raise_for_status()
        data = response.json()
        for post in data.get("items", []):
            published = post.get("published")
            if not published:
                continue
            try:
                scheduled_at = datetime.datetime.fromisoformat(published.replace("Z", "+00:00")).astimezone(kst)
                reserved.add(scheduled_at.strftime("%Y-%m-%d %H:%M"))
            except ValueError:
                continue
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return reserved


def choose_random_person(excluded_ids: set[str] | None = None) -> dict:
    people = load_all_people()
    excluded_ids = excluded_ids or set()
    eligible = [
        p for p in people.values()
        if p.get("category") in ("politician", "athlete", "entertainer", "businessperson", "professional")
        and p.get("chart") and all(p["chart"].get(k) for k in ("year", "month", "day"))
        and p.get("id") not in excluded_ids
    ]
    if not eligible:
        raise ValueError("중복되지 않은 발행 가능 인물이 없습니다. 인물 데이터베이스를 먼저 확장해야 합니다.")
    person = random.SystemRandom().choice(eligible)
    print(f"중복 제외 후 인물 선정: {person.get('category')} / {person['name']}")
    return person



# 사주 원국에서 비교·검색용 Blogger 라벨을 결정적으로 생성한다.
STEM_ELEMENT = {
    "甲": "목", "乙": "목", "丙": "화", "丁": "화",
    "戊": "토", "己": "토", "庚": "금", "辛": "금",
    "壬": "수", "癸": "수",
}
STEM_KOREAN = {"甲": "갑목", "乙": "을목", "丙": "병화", "丁": "정화", "戊": "무토", "己": "기토", "庚": "경금", "辛": "신금", "壬": "임수", "癸": "계수"}
STEM_POLARITY = {
    "甲": "양", "丙": "양", "戊": "양", "庚": "양", "壬": "양",
    "乙": "음", "丁": "음", "己": "음", "辛": "음", "癸": "음",
}
BRANCH_ELEMENT = {"子":"수","丑":"토","寅":"목","卯":"목","辰":"토","巳":"화","午":"화","未":"토","申":"금","酉":"금","戌":"토","亥":"수"}
BRANCH_HIDDEN_STEMS = {
    "子": ["癸"], "丑": ["己", "癸", "辛"], "寅": ["甲", "丙", "戊"],
    "卯": ["乙"], "辰": ["戊", "乙", "癸"], "巳": ["丙", "戊", "庚"],
    "午": ["丁", "己"], "未": ["己", "丁", "乙"], "申": ["庚", "壬", "戊"],
    "酉": ["辛"], "戌": ["戊", "辛", "丁"], "亥": ["壬", "甲"],
}
# 일간별 12운성. 각 행의 순서는 子丑寅卯辰巳午未申酉戌亥.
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


def ten_god(day_stem: str, other_stem: str) -> str:
    day_element = STEM_ELEMENT[day_stem]
    other_element = STEM_ELEMENT[other_stem]
    same_polarity = STEM_POLARITY[day_stem] == STEM_POLARITY[other_stem]
    generates = {"목": "화", "화": "토", "토": "금", "금": "수", "수": "목"}
    controls = {"목": "토", "토": "수", "수": "화", "화": "금", "금": "목"}
    if day_element == other_element:
        return "비견" if same_polarity else "겁재"
    if generates[day_element] == other_element:
        return "식신" if same_polarity else "상관"
    if controls[day_element] == other_element:
        return "편재" if same_polarity else "정재"
    if controls[other_element] == day_element:
        return "편관" if same_polarity else "정관"
    return "편인" if same_polarity else "정인"


def pillar_chars(value: str) -> tuple[str, str]:
    # 입력 형식 예: 임진(壬辰) 또는 壬辰
    import re
    match = re.search(r"([甲乙丙丁戊己庚辛壬癸])([子丑寅卯辰巳午未申酉戌亥])", value)
    if not match:
        raise ValueError(f"명식 기둥을 해석할 수 없습니다: {value}")
    return match.group(1), match.group(2)


STEM_KOREAN_CHAR = {
    "甲": "갑", "乙": "을", "丙": "병", "丁": "정", "戊": "무",
    "己": "기", "庚": "경", "辛": "신", "壬": "임", "癸": "계",
}
BRANCH_KOREAN_CHAR = {
    "子": "자", "丑": "축", "寅": "인", "卯": "묘", "辰": "진", "巳": "사",
    "午": "오", "未": "미", "申": "신", "酉": "유", "戌": "술", "亥": "해",
}


def build_astrology_labels(person: dict) -> list[str]:
    """12운성 → 일주 → 십성 → 오행 → 직업 순서로 대표 라벨을 생성한다."""
    chart = person.get("chart") or {}
    pillars = [chart.get(k) for k in ("year", "month", "day")]
    category_label = person.get("profession_label") or {
        "politician": "정치인", "athlete": "운동선수", "entertainer": "연예인", "businessperson": "기업인"
    }.get(person.get("category"))
    if not all(pillars):
        return [category_label] if category_label else []

    parsed = [pillar_chars(value) for value in pillars]
    day_stem, day_branch = parsed[2]
    labels = []

    # 12운성
    day_stage = TWELVE_STAGE[day_stem][BRANCH_ORDER.index(day_branch)]
    labels.append("12운성-" + day_stage)

    # 일주
    labels.append(STEM_KOREAN_CHAR[day_stem] + BRANCH_KOREAN_CHAR[day_branch] + "일주")

    # 대표 십성·오행만 선택한다. 세부 분포 전체를 라벨로 나열하지 않는다.
    element_counts = {element: 0 for element in ("목", "화", "토", "금", "수")}
    ten_god_counts = {name: 0 for name in (
        "비견", "겁재", "식신", "상관", "편재", "정재", "편관", "정관", "편인", "정인"
    )}
    for pillar_index, (stem, branch) in enumerate(parsed):
        element_counts[STEM_ELEMENT[stem]] += 1
        if pillar_index != 2:
            ten_god_counts[ten_god(day_stem, stem)] += 1
        element_counts[BRANCH_ELEMENT[branch]] += 1
        for hidden in BRANCH_HIDDEN_STEMS[branch]:
            element_counts[STEM_ELEMENT[hidden]] += 1
            ten_god_counts[ten_god(day_stem, hidden)] += 1

    # 십성 → 오행
    if any(ten_god_counts.values()):
        max_god = max(ten_god_counts, key=ten_god_counts.get)
        labels.append(max_god + "강세")
    max_element = max(element_counts, key=element_counts.get)
    if element_counts[max_element] > 0:
        labels.append(max_element + "기운")

    # 직업/분야 라벨은 항상 마지막에 둔다.
    if category_label:
        labels.append(category_label)
    return list(dict.fromkeys(label for label in labels if label))

def get_access_token() -> str:
    resp = requests.post(TOKEN_URL, data={
        "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }, timeout=30)
    resp.raise_for_status()
    return resp.json()["access_token"]


def fetch_image(query: str) -> dict | None:
    access_key = os.environ.get("UNSPLASH_ACCESS_KEY")
    if not access_key:
        return None
    resp = requests.get(
        UNSPLASH_URL,
        params={"query": query, "orientation": "landscape"},
        headers={"Authorization": f"Client-ID {access_key}"},
        timeout=30,
    )
    if resp.status_code != 200:
        print("Unsplash 이미지 검색 실패:", resp.status_code, file=sys.stderr)
        return None
    data = resp.json()
    return {
        "url": data["urls"]["regular"],
        "photographer": data["user"]["name"],
        "photographer_url": data["user"]["links"]["html"],
    }


# ============================================================================
# [다른 AI/개발자에게] 인물 실제 사진 자동 삽입 — 현재 미구현 (의도적으로 비활성화)
# ============================================================================
# fetch_image()는 Unsplash에서 "글 분위기에 맞는 범용 상징 이미지"만 가져온다
# (예: 오행/동양철학 분위기 이미지). 유명인/인물 본인의 실제 얼굴 사진을
# 구글 검색·나무위키 등에서 자동으로 가져와 삽입하는 기능은 포함되어 있지 않다.
#
# 구현 전에 검토할 리스크:
# 1. 초상권 — 한국 헌법 제10조 기반 인격권으로 법원이 인정. 실존 인물의 얼굴을
#    동의 없이 광고 수익 목적 블로그에 쓰면 침해 소지. 유명인은 퍼블리시티권도 별도 문제.
# 2. 저작권 — 보도사진은 "사실 전달"이 아니라 사진저작물로 보호되는 경우가 대부분이며
#    기자/언론사/소속사가 저작권을 가진다. 보도용 배포 사진도 재사용 허락 범위가 한정적.
#
# 구현하려면 대략 아래 형태의 함수를 추가하고, main()에서 fetch_image() 대신
# (또는 함께) 호출하도록 연결하면 된다:
#
#   def fetch_person_photo(person: dict) -> dict | None:
#       """
#       TODO: person["name"] 기준으로 사진 URL을 찾아 {"url":..., "source":...} 반환.
#       현재 미구현 — 호출 시 NotImplementedError 발생.
#       """
#       raise NotImplementedError
#
# ============================================================================
PHOTO_CACHE: dict[str, dict | None] = {}


def _commercial_reuse_license(license_name: str) -> bool:
    """상업적 이용이 명시적으로 허용되는 표준 라이선스만 통과시킨다."""
    value = (license_name or "").casefold().replace(" ", "")
    if "nc" in value or "nd" in value:
        return False
    return ("cc0" in value or "publicdomain" in value or "ccby" in value
            or "kogltype1" in value or "공공누리제1유형" in value)


def resolve_person_photo(person: dict) -> dict | None:
    """상업적 재사용이 명시적으로 허용된 Wikimedia Commons 사진만 반환한다."""
    cache_key = person.get("id") or person.get("name", "")
    if cache_key in PHOTO_CACHE:
        return PHOTO_CACHE[cache_key]

    if person.get("photo_url"):
        license_name = person.get("photo_license", "")
        if _commercial_reuse_license(license_name) and person.get("photo_source"):
            result = {"url": person["photo_url"], "source": person["photo_source"],
                      "credit": person.get("photo_credit", ""), "license": license_name}
            PHOTO_CACHE[cache_key] = result
            return result
        print(f"상업적 이용 라이선스 미확인으로 사진 제외: {person.get('name')}")
        PHOTO_CACHE[cache_key] = None
        return None

    endpoint = "https://commons.wikimedia.org/w/api.php"
    headers = {"User-Agent": "BloggerSajuPublisher/1.0 (commercially licensed image lookup)"}
    for alias in person_name_aliases(person):
        try:
            search = requests.get(endpoint, params={
                "action": "query", "format": "json", "list": "search",
                "srnamespace": 6, "srlimit": 10, "srsearch": f'"{alias}"',
            }, headers=headers, timeout=12)
            search.raise_for_status()
            titles = [item.get("title") for item in search.json().get("query", {}).get("search", [])
                      if item.get("title", "").startswith("File:")]
            if not titles:
                continue
            info = requests.get(endpoint, params={
                "action": "query", "format": "json", "prop": "imageinfo",
                "iiprop": "url|extmetadata", "titles": "|".join(titles),
            }, headers=headers, timeout=12)
            info.raise_for_status()
            for page in info.json().get("query", {}).get("pages", {}).values():
                image_info = (page.get("imageinfo") or [{}])[0]
                metadata = image_info.get("extmetadata", {})
                license_name = metadata.get("LicenseShortName", {}).get("value", "")
                if not _commercial_reuse_license(license_name):
                    continue
                title_text = page.get("title", "")
                description = metadata.get("ImageDescription", {}).get("value", "")
                if alias.casefold() not in (title_text + " " + description).casefold():
                    continue
                image_url = image_info.get("url")
                if not image_url or not image_url.startswith("https://"):
                    continue
                source_url = "https://commons.wikimedia.org/wiki/" + requests.utils.quote(title_text.replace(" ", "_"), safe=":_")
                credit = (metadata.get("Attribution", {}).get("value")
                          or metadata.get("Artist", {}).get("value")
                          or metadata.get("Credit", {}).get("value") or "원저작자 표기 참조")
                result = {"url": image_url, "source": source_url,
                          "credit": credit, "license": license_name}
                PHOTO_CACHE[cache_key] = result
                print(f"상업적 이용 허용 사진 확인: {person.get('name')} / {license_name}")
                return result
        except (requests.RequestException, ValueError) as exc:
            print(f"Commons 사진 검색 실패(계속 진행): {person.get('name')} / {exc}", file=sys.stderr)

    PHOTO_CACHE[cache_key] = None
    print(f"상업적 이용 허용 사진 없음: {person.get('name')}")
    return None


def build_html(body: str, image: dict | None, person: dict | None = None) -> str:
    # 유명인 사진은 people.json의 지정 URL 또는 위키백과 대표 이미지 URL을 사용한다.
    if person and person.get("photo_url") and _commercial_reuse_license(person.get("photo_license", "")):
        source_url = person.get("photo_source", "")
        credit = person.get("photo_credit", "")
        license_name = person.get("photo_license", "")
        attribution = ""
        if credit or license_name:
            attribution = f'사진 제공: {credit} · 이용 조건: {license_name}. '
        source_html = (
            f'<figcaption style="font-size:12px;color:#777;">{attribution}'
            f'<a href="{source_url}" target="_blank" rel="noopener">사진 출처 및 라이선스</a></figcaption>'
            if source_url else ""
        )
        return (
            f'<figure><img src="{person["photo_url"]}" alt="{person["name"]} 사진" '
            f'style="max-width:100%;height:auto;" loading="lazy" />'
            f'{source_html}</figure>' + body
        )
    if not image:
        return body
    img_html = (
        f'<p><img src="{image["url"]}" alt="본문 이미지" style="max-width:100%;height:auto;" /></p>'
        f'<p style="font-size:12px;color:#888;">Photo by '
        f'<a href="{image["photographer_url"]}?utm_source=blogger&utm_medium=referral" target="_blank" rel="noopener">{image["photographer"]}</a> on '
        f'<a href="https://unsplash.com/?utm_source=blogger&utm_medium=referral" target="_blank" rel="noopener">Unsplash</a></p>'
    )
    return img_html + body


def delete_existing_post_by_url(access_token: str, target_url: str) -> None:
    if not target_url:
        return
    blog_id = os.environ["BLOGGER_BLOG_ID"]
    list_url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts"
    params = {"access_token": access_token, "maxResults": 500, "status": ["LIVE", "SCHEDULED", "DRAFT"]}
    resp = requests.get(list_url, params=params, timeout=30)
    resp.raise_for_status()
    for old in resp.json().get("items", []):
        if old.get("url") == target_url:
            post_id = old["id"]
            delete_url = f"{list_url}/{post_id}"
            deleted = requests.delete(delete_url, params={"access_token": access_token}, timeout=30)
            deleted.raise_for_status()
            print(f"기존 테스트 글 삭제 완료: {target_url}")
            return
    print(f"삭제 대상 글을 찾지 못함(새 글 발행은 계속): {target_url}")

def blogger_post_with_retry(url: str, *, params: dict, json_payload: dict | None = None) -> requests.Response:
    """Blogger의 명시적 rateLimitExceeded(429)에 한해 대기 후 재시도한다."""
    delays = (20, 40, 80, 120)
    for attempt in range(len(delays) + 1):
        response = requests.post(url, params=params, json=json_payload, timeout=45)
        if response.status_code != 429 or attempt == len(delays):
            return response
        retry_after = response.headers.get("Retry-After")
        try:
            wait_seconds = max(float(retry_after), delays[attempt]) if retry_after else delays[attempt]
        except (TypeError, ValueError):
            wait_seconds = delays[attempt]
        print(f"Blogger 요청 한도(429). {wait_seconds:.0f}초 대기 후 재시도 ({attempt + 1}/{len(delays)})")
        time.sleep(wait_seconds)
    raise RuntimeError("Blogger 요청 재시도 루프가 비정상 종료되었습니다.")


def create_blogger_post(access_token: str, title: str, content: str, labels: list[str] | None = None, publish_at: datetime.datetime | None = None) -> dict:
    """
    Blogger에 먼저 초안으로 저장한 뒤, 예약 시간이 지정된 경우 publish API로 예약한다.
    SCHEDULE_HOURS_FROM_NOW가 없으면 안전하게 초안 상태로 남긴다.
    """
    blog_id = os.environ["BLOGGER_BLOG_ID"]
    params = {"access_token": access_token, "isDraft": "true"}
    payload = {"kind": "blogger#post", "title": title, "content": content}
    if labels:
        payload["labels"] = labels

    resp = blogger_post_with_retry(
        BLOGGER_POST_URL.format(blog_id=blog_id),
        params=params,
        json_payload=payload,
    )
    if resp.status_code == 400 and payload.get("labels"):
        # Blogger API는 블로그에 아직 등록되지 않은 새 라벨이 포함되면
        # INVALID_ARGUMENT(400)로 posts.insert를 거부하는 사례가 있다.
        # 글 자체가 누락되지 않도록 라벨 없이 초안을 다시 저장한다.
        print(
            "Blogger 라벨 포함 저장이 거부되어 라벨을 제외하고 재시도합니다:",
            resp.text,
            file=sys.stderr,
        )
        payload.pop("labels", None)
        resp = blogger_post_with_retry(
            BLOGGER_POST_URL.format(blog_id=blog_id),
            params=params,
            json_payload=payload,
        )
        if resp.status_code < 300:
            print("주의: 글은 저장했지만 Blogger가 새 라벨을 거부해 이번 글의 라벨은 비워 두었습니다.")
    if resp.status_code >= 300:
        print("Blogger 초안 저장 오류:", resp.status_code, resp.text, file=sys.stderr)
        resp.raise_for_status()

    draft = resp.json()
    post_id = draft.get("id")
    if not post_id:
        raise RuntimeError("Blogger가 초안 ID를 반환하지 않았습니다.")

    publish_url = f"{BLOGGER_POST_URL.format(blog_id=blog_id)}{post_id}/publish"
    if os.environ.get("PUBLISH_IMMEDIATELY", "").lower() == "true":
        published = requests.post(
            publish_url,
            params={"access_token": access_token},
            timeout=30,
        )
        if published.status_code >= 300:
            print("Blogger 즉시 발행 오류:", published.status_code, published.text, file=sys.stderr)
            published.raise_for_status()
        result = published.json()
        print("즉시 발행 완료:", result.get("published", result.get("url", post_id)))
        return result

    schedule_hours = os.environ.get("SCHEDULE_HOURS_FROM_NOW")
    if publish_at is None and schedule_hours:
        publish_at = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=float(schedule_hours))
    if publish_at is None:
        print(f"초안 저장 완료 (post_id={post_id}). 발행 설정이 없어 초안 상태 유지.")
        return draft
    if publish_at.tzinfo is None:
        publish_at = publish_at.replace(tzinfo=datetime.timezone.utc)
    publish_at = publish_at.astimezone(datetime.timezone.utc)
    scheduled = requests.post(
        publish_url,
        params={
            "access_token": access_token,
            "publishDate": publish_at.isoformat(timespec="seconds").replace("+00:00", "Z"),
        },
        timeout=30,
    )
    if scheduled.status_code >= 300:
        print("Blogger 예약 설정 오류:", scheduled.status_code, scheduled.text, file=sys.stderr)
        scheduled.raise_for_status()

    result = scheduled.json()
    print("예약 발행 설정 완료:", result.get("published", publish_at.isoformat()))
    return result

def publish_times_until_next_sunday() -> list[datetime.datetime]:
    """현재 시점부터 다음 주 일요일 19시까지 남은 발행 시간을 계산한다."""
    from zoneinfo import ZoneInfo
    kst = ZoneInfo("Asia/Seoul")
    now = datetime.datetime.now(kst)
    last_day = now.date() + datetime.timedelta(days=13 - now.weekday())
    slots = []
    day = now.date()
    while day <= last_day:
        for hour in (9, 19):
            candidate = datetime.datetime.combine(day, datetime.time(hour, 0), tzinfo=kst)
            if candidate > now:
                slots.append(candidate)
        day += datetime.timedelta(days=1)
    return slots


def next_two_publish_times_after_last_reserved(access_token: str) -> list[datetime.datetime]:
    """가장 늦게 예약된 날짜의 다음 날 09시·19시를 반환한다."""
    from zoneinfo import ZoneInfo
    kst = ZoneInfo("Asia/Seoul")
    blog_id = os.environ["BLOGGER_BLOG_ID"]
    url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts"
    params = {"access_token": access_token, "maxResults": 500, "status": ["SCHEDULED"]}
    posts, page_token = [], None
    while True:
        query = dict(params)
        if page_token:
            query["pageToken"] = page_token
        response = requests.get(url, params=query, timeout=30)
        response.raise_for_status()
        data = response.json()
        posts.extend(data.get("items", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    scheduled_dates = []
    for post in posts:
        published = post.get("published")
        if published:
            try:
                value = datetime.datetime.fromisoformat(published.replace("Z", "+00:00")).astimezone(kst)
                scheduled_dates.append(value.date())
            except ValueError:
                continue
    now = datetime.datetime.now(kst)
    if scheduled_dates:
        first_day = max(scheduled_dates) + datetime.timedelta(days=1)
    else:
        first_day = now.date() + (datetime.timedelta(days=1) if now.hour >= 19 else datetime.timedelta())
    slots = [datetime.datetime.combine(first_day, datetime.time(hour, 0), tzinfo=kst) for hour in (9, 19)]
    print(f"기존 예약글 {len(posts)}편 중 가장 늦은 예약일: {max(scheduled_dates) if scheduled_dates else '없음'}")
    print(f"신규 예약 날짜: {first_day} (09:00, 19:00 KST)")
    return slots


def next_three_publish_times_after_last_reserved(access_token: str) -> list[datetime.datetime]:
    """우선 지정 인물 3명을 가장 늦은 예약일 다음 날부터 순서대로 배치한다."""
    from zoneinfo import ZoneInfo
    kst = ZoneInfo("Asia/Seoul")
    blog_id = os.environ["BLOGGER_BLOG_ID"]
    url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts"
    params = {"access_token": access_token, "maxResults": 500, "status": ["SCHEDULED"]}
    posts, page_token = [], None
    while True:
        query = dict(params)
        if page_token:
            query["pageToken"] = page_token
        response = requests.get(url, params=query, timeout=30)
        response.raise_for_status()
        data = response.json()
        posts.extend(data.get("items", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    scheduled_dates = []
    for post in posts:
        published = post.get("published")
        if published:
            try:
                scheduled_dates.append(datetime.datetime.fromisoformat(
                    published.replace("Z", "+00:00")).astimezone(kst).date())
            except ValueError:
                continue
    now = datetime.datetime.now(kst)
    first_day = (max(scheduled_dates) + datetime.timedelta(days=1)) if scheduled_dates else (
        now.date() + (datetime.timedelta(days=1) if now.hour >= 19 else datetime.timedelta()))
    slots = [
        datetime.datetime.combine(first_day + datetime.timedelta(days=offset),
            datetime.time(hour, 0), tzinfo=kst)
        for offset, hour in ((0, 9), (0, 19), (1, 9))
    ]
    print(f"우선 인물 예약용 발행 시각: {', '.join(x.isoformat() for x in slots)}")
    return slots


def next_week_publish_times() -> list[datetime.datetime]:
    """매주 금요일 실행 시 다음 주 월요일부터 일요일까지 14개 발행 시간을 계산한다."""
    from zoneinfo import ZoneInfo
    kst = ZoneInfo("Asia/Seoul")
    now = datetime.datetime.now(kst)
    first_day = now.date() + datetime.timedelta(days=7 - now.weekday())
    slots = []
    for offset in range(7):
        day = first_day + datetime.timedelta(days=offset)
        for hour in (9, 19):
            slots.append(datetime.datetime.combine(day, datetime.time(hour, 0), tzinfo=kst))
    return slots




def create_celebrity_post_for_schedule(access_token: str, person: dict, publish_at: datetime.datetime) -> None:
    print(f"예약 글 생성: {person['name']} / {publish_at.isoformat()}")
    post = generate_celebrity_post(person)
    generated_text = (post.get("title", "") + "\\n" + post.get("html_body", "")).casefold()
    if not any(alias.casefold() in generated_text for alias in person_name_aliases(person)):
        raise ValueError(f"생성된 글에서 대상 인물 '{person['name']}'을 확인할 수 없어 발행을 중단합니다.")
    person_for_html = dict(person)
    photo = resolve_person_photo(person)
    if photo:
        person_for_html["photo_url"] = photo["url"]
        person_for_html["photo_source"] = photo["source"]
        person_for_html["photo_credit"] = photo.get("credit", "")
        person_for_html["photo_license"] = photo.get("license", "")
    html = f"<!-- blogger-auto-person-id:{person['id']} -->" + build_html(post["html_body"], None, person_for_html)
    labels = build_astrology_labels(person)
    result = create_blogger_post(access_token, post["title"], html, labels, publish_at=publish_at)
    print("예약 등록 완료:", result.get("url", result))
    print("적용 라벨:", labels)


def repair_scheduled_post_photos(access_token: str) -> None:
    """예약글의 기존 인물 사진을 재검증하고, 상업적 이용 허용 사진만 남긴다."""
    blog_id = os.environ["BLOGGER_BLOG_ID"]
    base_url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts"
    params = {"access_token": access_token, "maxResults": 500, "status": ["SCHEDULED"]}
    with open(PEOPLE_PATH, "r", encoding="utf-8") as f:
        people = json.load(f)

    posts = []
    page_token = None
    while True:
        query = dict(params)
        if page_token:
            query["pageToken"] = page_token
        response = requests.get(base_url, params=query, timeout=30)
        response.raise_for_status()
        data = response.json()
        posts.extend(data.get("items", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break

    updated = 0
    skipped = 0
    for post in posts:
        content = post.get("content", "")
        title = post.get("title", "").casefold()
        matched = []
        for person in people.values():
            marker = f"blogger-auto-person-id:{person.get('id', '')}".casefold()
            if marker in content.casefold() or any(
                alias.casefold() in title for alias in person_name_aliases(person)
            ):
                matched.append(person)
        if len(matched) != 1:
            print(f"사진 라이선스 점검 건너뜀(인물 식별 불명확): {post.get('title')}")
            skipped += 1
            continue

        person = matched[0]
        # 자동 생성 사진은 본문 맨 앞의 figure 또는 img 문단에 삽입되므로 해당 블록만 제거한다.
        cleaned = re.sub(r'^\\s*<figure\\b[^>]*>.*?</figure>\\s*', '', content, count=1, flags=re.I | re.S)
        cleaned = re.sub(
            r'^\\s*<p\\b[^>]*>\\s*<img\\b[^>]*>\\s*</p>\\s*(?:<p\\b[^>]*>.*?Unsplash.*?</p>\\s*)?',
            '', cleaned, count=1, flags=re.I | re.S
        )

        photo = resolve_person_photo(person)
        if photo:
            person_for_html = dict(person)
            person_for_html.update({
                "photo_url": photo["url"], "photo_source": photo["source"],
                "photo_credit": photo.get("credit", ""), "photo_license": photo.get("license", ""),
            })
            figure_html = build_html("", None, person_for_html)
            marker = f"<!-- blogger-auto-person-id:{person['id']} -->"
            new_content = marker + figure_html + cleaned
        else:
            marker = f"<!-- blogger-auto-person-id:{person['id']} -->"
            new_content = marker + cleaned
            if "<img" in content.casefold():
                print(f"라이선스 확인 불가 사진 제거: {person.get('name')} / {post.get('title')}")

        if new_content == content:
            skipped += 1
            continue
        patch = requests.patch(
            f"{base_url}/{post.get('id')}",
            params={"access_token": access_token},
            json={"content": new_content},
            timeout=45,
        )
        if patch.status_code >= 300:
            print(f"사진 라이선스 보정 실패: {post.get('title')} / {patch.status_code} {patch.text}", file=sys.stderr)
            patch.raise_for_status()
        updated += 1
        print(f"예약 글 사진 라이선스 점검 완료: {post.get('title')} / " +
              (f"허용 라이선스 적용: {photo.get('license')}" if photo else "검증 가능한 사진 없음"))
        time.sleep(2)

    print(f"예약 글 사진 라이선스 점검 결과: 수정 {updated}건 / 건너뜀 {skipped}건 / 전체 {len(posts)}건")


def repair_existing_post_labels(access_token: str) -> None:
    """기존 LIVE/SCHEDULED/DRAFT 글의 라벨을 인물 원국 자료 기준으로 일괄 보정한다."""
    blog_id = os.environ["BLOGGER_BLOG_ID"]
    base_url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts"
    params = {
        "access_token": access_token,
        "maxResults": 500,
        "status": ["LIVE", "SCHEDULED", "DRAFT"],
    }
    with open(PEOPLE_PATH, "r", encoding="utf-8") as f:
        people = json.load(f)
    posts = []
    page_token = None
    while True:
        query = dict(params)
        if page_token:
            query["pageToken"] = page_token
        response = requests.get(base_url, params=query, timeout=30)
        response.raise_for_status()
        data = response.json()
        posts.extend(data.get("items", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break

    updated = 0
    skipped = 0
    failed = []
    for post in posts:
        title = post.get("title", "")
        content = post.get("content", "")
        matched = None
        for person in people.values():
            names = [person.get("name", "")]
            if person.get("id") == "iu":
                names.append("이지은")
            if any(name and (name in title or name in content) for name in names):
                matched = person
                break

        if matched:
            if matched.get("chart") and all(matched["chart"].get(k) for k in ("year", "month", "day")):
                labels = build_astrology_labels(matched)
            else:
                category_label = matched.get("profession_label") or {
                    "politician": "정치인", "athlete": "운동선수", "entertainer": "연예인", "businessperson": "기업인"
                }.get(matched.get("category"))
                labels = [category_label] if category_label else []
        else:
            # 인물 식별 근거가 없는 글은 인물/분야 라벨을 추정하지 않는다.
            skipped += 1
            print(f"인물 식별 불가로 라벨 수정 보류: {title}")
            continue

        labels = list(dict.fromkeys(x for x in labels if x))
        patch_url = f"{base_url}/{post['id']}"
        patch = requests.patch(
            patch_url,
            params={"access_token": access_token},
            json={"labels": labels},
            timeout=30,
        )
        if patch.status_code == 400 and len(labels) > 20:
            # Blogger 라벨 수 제한에 대비해 핵심 분류부터 20개로 축소한다.
            patch = requests.patch(
                patch_url,
                params={"access_token": access_token},
                json={"labels": labels[:20]},
                timeout=30,
            )
            if patch.status_code < 300:
                labels = labels[:20]
        if patch.status_code >= 300:
            failed.append(f"{title} ({patch.status_code}: {patch.text[:300]})")
            print(f"라벨 수정 실패: {failed[-1]}", file=sys.stderr)
            continue
        updated += 1
        print(f"라벨 수정 완료: {title} -> {', '.join(labels)}")

    print(f"기존 글 라벨 수정 결과: 전체 {len(posts)}편 / 수정 {updated}편 / 인물 식별 보류 {skipped}편 / 실패 {len(failed)}편")
    if failed:
        raise RuntimeError("일부 기존 글의 라벨 수정 실패: " + " | ".join(failed))



def repair_existing_manse_tables(access_token: str) -> None:
    """기존 LIVE/SCHEDULED 유명인 글의 만세력 표만 최신 형식으로 교체한다."""
    blog_id = os.environ["BLOGGER_BLOG_ID"]
    base_url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts"
    params = {"access_token": access_token, "maxResults": 500, "status": ["LIVE", "SCHEDULED"]}
    people = load_all_people()
    posts, page_token = [], None
    while True:
        query = dict(params)
        if page_token:
            query["pageToken"] = page_token
        response = requests.get(base_url, params=query, timeout=45)
        response.raise_for_status()
        data = response.json()
        posts.extend(data.get("items", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break

    updated = skipped = 0
    failed = []
    for post in posts:
        title = post.get("title", "")
        content = post.get("content", "")
        matched = []
        for person in people.values():
            marker = f"blogger-auto-person-id:{person.get('id', '')}".casefold()
            aliases = person_name_aliases(person)
            if marker in content.casefold() or any(alias.casefold() in title.casefold() for alias in aliases):
                if person.get("chart") and all(person["chart"].get(k) for k in ("year", "month", "day")):
                    matched.append(person)
        if len(matched) != 1:
            skipped += 1
            continue
        table = build_colored_pillar_table(matched[0]["chart"])
        section = re.compile(
            r"<h[23][^>]*>\\s*출생정보와\\s*만세력\\s*</h[23]>.*?(?=<h[23][^>]*>|$)",
            flags=re.I | re.S,
        )
        if section.search(content):
            new_content = section.sub(table, content, count=1)
        else:
            first_heading = re.search(r"<h[23][^>]*>", content, flags=re.I)
            pos = first_heading.start() if first_heading else 0
            new_content = content[:pos] + table + content[pos:]
        if new_content == content:
            skipped += 1
            continue
        try:
            patch = requests.patch(
                f"{base_url}/{post['id']}",
                params={"access_token": access_token},
                json={"content": new_content},
                timeout=45,
            )
            patch.raise_for_status()
            updated += 1
            print(f"만세력 표 수정 완료: {title} / {matched[0]['name']} / {post.get('status')}")
            time.sleep(1)
        except requests.RequestException as exc:
            failed.append(f"{title}: {exc}")
            print(f"만세력 표 수정 실패: {title} / {exc}", file=sys.stderr)
    print(f"기존 만세력 표 수정 결과: 조회 {len(posts)}편 / 수정 {updated}편 / 건너뜀 {skipped}편 / 실패 {len(failed)}편")
    if failed:
        raise RuntimeError("기존 글 만세력 표 수정 실패: " + " | ".join(failed))

\n
def choose_trending_person(access_token: str) -> dict | None:
    """Google Trends 한국 실시간 급상승 RSS에서 검색량이 확인된 기존 인물만 고른다."""
    feed_url = "https://trends.google.com/trending/rss?geo=KR"
    response = requests.get(feed_url, headers={"User-Agent": "Mozilla/5.0 BloggerTrendPublisher/1.0"}, timeout=30)
    response.raise_for_status()
    root = ET.fromstring(response.content)
    ns = {"ht": "https://trends.google.com/trending/rss"}
    people = load_all_people()
    used_ids = find_already_used_person_ids(access_token, people)
    candidates = []
    for item in root.findall(".//item"):
        trend_title = (item.findtext("title") or "").strip()
        traffic_text = item.findtext("ht:approx_traffic", default="", namespaces=ns)
        match = re.search(r"([0-9]+(?:\\.[0-9]+)?)\\s*([KkMm]?)", traffic_text.replace(",", ""))
        if not match:
            continue
        traffic = float(match.group(1)) * (1000 if match.group(2).lower() == "k" else 1000000 if match.group(2).lower() == "m" else 1)
        if traffic < 10000:
            continue
        normalized_title = trend_title.casefold()
        for person in people.values():
            if person.get("id") in used_ids or person.get("category") not in ("politician", "athlete", "entertainer", "businessperson", "professional"):
                continue
            if not (person.get("chart") and all(person["chart"].get(k) for k in ("year", "month", "day"))):
                continue
            aliases = person_name_aliases(person)
            if any(alias.casefold() in normalized_title for alias in aliases):
                candidates.append((traffic, person, trend_title, traffic_text))
    if not candidates:
        print("오늘 Google Trends 급상승 인물 중 명식 자료와 중복 검증이 완료된 신규 인물을 찾지 못했습니다. 저관심 인물을 임의 발행하지 않고 오늘 발행을 보류합니다.")
        return None
    candidates.sort(key=lambda row: row[0], reverse=True)
    traffic, person, trend_title, traffic_text = candidates[0]
    print(f"Google Trends 급상승 인물 선정: {person['name']} / 검색량 지표 {traffic_text} / 검색어 {trend_title}")
    return person


def main():
    mode = os.environ.get("POST_MODE", "celebrity").strip().lower()
    access_token = get_access_token()
    if os.environ.get("POST_BATCH_MODE", "").lower() == "repair_labels":
        repair_existing_post_labels(access_token)
        return
    if os.environ.get("POST_BATCH_MODE", "").lower() == "repair_photos":
        repair_scheduled_post_photos(access_token)
        return
    if os.environ.get("POST_BATCH_MODE", "").lower() == "repair_manse_tables":
        repair_existing_manse_tables(access_token)
        return
    batch_mode = os.environ.get("POST_BATCH_MODE", "").lower()
    if batch_mode == "daily_trending_immediate":
        person = choose_trending_person(access_token)
        if not person:
            return
        print(f"오늘의 이슈 인물 즉시 발행: {person['name']}")
        post = generate_celebrity_post(person)
        labels = build_astrology_labels(person)
        photo = resolve_person_photo(person)
        person_for_html = dict(person)
        if photo:
            person_for_html.update({
                "photo_url": photo["url"], "photo_source": photo["source"],
                "photo_credit": photo.get("credit", ""), "photo_license": photo.get("license", ""),
            })
        else:
            person_for_html.pop("photo_url", None)
            person_for_html.pop("photo_license", None)
        html = "<!-- blogger-auto-person-id:" + person["id"] + " -->" + build_html(post["html_body"], None, person_for_html)
        result = create_blogger_post(access_token, post["title"], html, labels)
        if result.get("status") != "LIVE" and not result.get("published"):
            raise RuntimeError(f"즉시 발행 후 LIVE 확인 필드가 없습니다: {result}")
        print(f"오늘의 이슈 인물 발행 검증: {person['name']} / {result.get('url', result.get('id'))}")
        return
    if batch_mode in ("six", "until_next_sunday", "weekly", "next_two_after_last", "priority_three"):
        if batch_mode == "priority_three":
            slots = next_three_publish_times_after_last_reserved(access_token)
        elif batch_mode == "six":
            slots = next_six_publish_times()
        elif batch_mode == "until_next_sunday":
            slots = publish_times_until_next_sunday()
        elif batch_mode == "next_two_after_last":
            slots = next_two_publish_times_after_last_reserved(access_token)
        else:
            slots = next_week_publish_times()
        all_people = load_all_people()
        remove_duplicate_scheduled_people(access_token, all_people)
        used_ids = find_already_used_person_ids(access_token, all_people)
        reserved_slots = find_reserved_publish_times(access_token)
        slots = [
            slot for slot in slots
            if slot.strftime("%Y-%m-%d %H:%M") not in reserved_slots
        ]
        print(f"기존 예약 시각을 제외한 신규 예약 대상: {len(slots)}개")
        if not slots:
            print("새로 예약할 발행 시각이 없습니다. 기존 예약을 유지합니다.")
            return
        # 이번 예약 실행에서 이미 선택한 인물도 즉시 제외한다.
        eligible_count = sum(
            1 for p in all_people.values()
            if p.get("category") in ("politician", "athlete", "entertainer", "businessperson", "professional")
            and p.get("chart") and all(p["chart"].get(k) for k in ("year", "month", "day"))
            and p.get("id") not in used_ids
        )
        if eligible_count < len(slots):
            raise ValueError(
                f"중복 없이 예약할 수 있는 인물이 {eligible_count}명뿐입니다. "
                f"필요 인원 {len(slots)}명. 기존 글은 건드리지 않고 예약을 시작하지 않습니다."
            )
        if batch_mode == "priority_three":
            priority_ids = ["kang_hyung_wook", "oh_eun_young", "seol_min_seok"]
            priority_people = [all_people[person_id] for person_id in priority_ids]
            already_used = [p["name"] for p in priority_people if p.get("id") in used_ids]
            if already_used:
                raise ValueError("우선 인물이 이미 사용되어 중복 예약을 막았습니다: " + ", ".join(already_used))
            selected_people = priority_people
        else:
            selected_people = [choose_random_person(used_ids) for _ in slots]
        for index, (person, publish_at) in enumerate(zip(selected_people, slots)):
            create_celebrity_post_for_schedule(access_token, person, publish_at)
            used_ids.add(person.get("id"))
            if index < len(slots) - 1:
                time.sleep(20)
        print(f"예약 준비 완료: {len(slots)}편 / 모드={batch_mode}")
        return

    person = None
    if mode == "celebrity":
        person_id = os.environ.get("PERSON_ID", "").strip()
        person = load_person(person_id) if person_id else choose_random_person()
        print(f"유명인 사주 콘텐츠 생성: {person['name']}")
        post = generate_celebrity_post(person)
        labels = build_astrology_labels(person)
    elif mode == "general":
        topic = pick_todays_topic()
        print(f"오늘의 일반 주제: {topic}")
        post = generate_post(topic)
        labels = []
    else:
        raise ValueError("POST_MODE는 general 또는 celebrity여야 합니다.")

    if person:
        photo = resolve_person_photo(person)
        person_for_html = dict(person)
        if photo:
            person_for_html.update({
                "photo_url": photo["url"], "photo_source": photo["source"],
                "photo_credit": photo.get("credit", ""), "photo_license": photo.get("license", ""),
            })
        else:
            person_for_html.pop("photo_url", None)
            person_for_html.pop("photo_license", None)
        html = build_html(post["html_body"], None, person_for_html)
    else:
        html = build_html(post["html_body"], fetch_image(post.get("image_query", post["title"])), None)
    result = create_blogger_post(access_token, post["title"], html, labels)
    print("발행 완료:", result.get("url", result))
    print("적용 라벨:", labels)

if __name__ == "__main__":
    main()
