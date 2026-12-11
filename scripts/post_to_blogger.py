"""
환경변수 POST_MODE=general|celebrity 에 따라 Blogger 글을 생성·발행한다.
유명인 모드에서는 scripts/people.json의 인물 데이터를 사용한다.
"""
import os
import sys
import json
import datetime
import random
import requests

sys.path.insert(0, os.path.dirname(__file__))
from generate_post import generate_post, generate_celebrity_post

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


def choose_random_person() -> dict:
    with open(PEOPLE_PATH, "r", encoding="utf-8") as f:
        people = json.load(f)
    categories = {
        category: [p for p in people.values() if p.get("category") == category and p.get("chart")]
        for category in ("politician", "athlete", "entertainer")
    }
    categories = {key: values for key, values in categories.items() if values}
    if not categories:
        raise ValueError("정치인·운동선수·연예인 분야에 발행 가능한 인물이 없습니다.")
    category = random.SystemRandom().choice(sorted(categories))
    person = random.SystemRandom().choice(categories[category])
    print(f"무작위 분야 선택: {category} / 인물: {person['name']}")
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


def build_astrology_labels(person: dict) -> list[str]:
    chart = person.get("chart") or {}
    pillars = [chart.get(k) for k in ("year", "month", "day")]
    if not all(pillars):
        return ["유명인사주", "명리학", person.get("name", "")]
    parsed = [pillar_chars(value) for value in pillars]
    day_stem, day_branch = parsed[2]
    labels = ["유명인사주", "명리학", "오행", "십성", "12운성"]
    category_label = {
        "politician": "정치인", "athlete": "운동선수", "entertainer": "연예인"
    }.get(person.get("category"))
    if category_label:
        labels.append(category_label)
    if person.get("name"):
        labels.append(person["name"])

    # 일주·일간 식별 태그와 별개로, 오행·십성 분포는 년주·월주·일주 전체에서 집계.
    labels.extend([day_stem + day_branch + "일주", STEM_KOREAN[day_stem] + "일간"])
    element_counts = {element: 0 for element in ("목", "화", "토", "금", "수")}
    ten_god_counts = {name: 0 for name in (
        "비견", "겁재", "식신", "상관", "편재", "정재", "편관", "정관", "편인", "정인"
    )}

    for pillar_index, (stem, branch) in enumerate(parsed):
        element_counts[STEM_ELEMENT[stem]] += 1
        # 일간은 자기 자신이므로 십성 빈도에서 제외하고 년간·월간은 모두 포함.
        if pillar_index != 2:
            ten_god_counts[ten_god(day_stem, stem)] += 1

        # 지지 자체의 오행과 지장간을 모두 반영해 전체 원국의 오행 분포 계산.
        element_counts[BRANCH_ELEMENT[branch]] += 1
        for hidden in BRANCH_HIDDEN_STEMS[branch]:
            element_counts[STEM_ELEMENT[hidden]] += 1
            ten_god_counts[ten_god(day_stem, hidden)] += 1

    present_elements = [element for element, count in element_counts.items() if count > 0]
    labels.extend(present_elements)
    if len(present_elements) == 5:
        labels.append("오행구족")

    # 전체 천간(일간 제외)과 지장간에서 확인되는 십성을 모두 태그로 부여.
    present_ten_gods = [name for name, count in ten_god_counts.items() if count > 0]
    labels.extend(present_ten_gods)

    # 가장 빈도가 높은 오행과 십성은 강세 태그로 추가. 동률이면 모두 부여.
    max_element_count = max(element_counts.values())
    labels.extend(
        element + "강세" for element, count in element_counts.items()
        if count == max_element_count and count > 0
    )
    max_ten_god_count = max(ten_god_counts.values())
    labels.extend(
        name + "강세" for name, count in ten_god_counts.items()
        if count == max_ten_god_count and count > 0
    )

    for position, (stem, branch) in zip(("년지", "월지", "일지"), parsed):
        stage = TWELVE_STAGE[day_stem][BRANCH_ORDER.index(branch)]
        labels.extend([stage, position + stage])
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
def build_html(body: str, image: dict | None, person: dict | None = None) -> str:
    # 유명인 글은 people.json에 지정된 이미지 URL을 그대로 사용한다.
    if person and person.get("photo_url"):
        return (
            f'<figure><img src="{person["photo_url"]}" alt="{person["name"]} 프로필 사진" '
            f'style="max-width:100%;height:auto;" />'
            f'<figcaption style="font-size:12px;color:#777;">사진 출처: '
            f'<a href="{person.get("photo_source", "")}" target="_blank" rel="noopener">공식 홈페이지</a>'
            f'</figcaption></figure>' + body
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

    resp = requests.post(
        BLOGGER_POST_URL.format(blog_id=blog_id),
        params=params,
        json=payload,
        timeout=30,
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
        resp = requests.post(
            BLOGGER_POST_URL.format(blog_id=blog_id),
            params=params,
            json=payload,
            timeout=30,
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

def next_six_publish_times() -> list[datetime.datetime]:
    from zoneinfo import ZoneInfo
    kst = ZoneInfo("Asia/Seoul")
    now = datetime.datetime.now(kst)
    slots = []
    day = now.date()
    while len(slots) < 6:
        for hour in (9, 19):
            candidate = datetime.datetime.combine(day, datetime.time(hour, 0), tzinfo=kst)
            if candidate > now:
                slots.append(candidate)
                if len(slots) == 6:
                    break
        day += datetime.timedelta(days=1)
    return slots


def create_celebrity_post_for_schedule(access_token: str, person: dict, publish_at: datetime.datetime) -> None:
    print(f"예약 글 생성: {person['name']} / {publish_at.isoformat()}")
    post = generate_celebrity_post(person)
    html = build_html(post["html_body"], None, person)
    labels = build_astrology_labels(person)
    result = create_blogger_post(access_token, post["title"], html, labels, publish_at=publish_at)
    print("예약 등록 완료:", result.get("url", result))
    print("적용 라벨:", labels)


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
                labels = ["유명인사주", "명리학", matched.get("name", "")]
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


def main():
    mode = os.environ.get("POST_MODE", "celebrity").strip().lower()
    access_token = get_access_token()
    if os.environ.get("POST_BATCH_MODE", "").lower() == "repair_labels":
        repair_existing_post_labels(access_token)
        return
    if os.environ.get("POST_BATCH_MODE", "").lower() == "six":
        slots = next_six_publish_times()
        previous_id = None
        for publish_at in slots:
            person = choose_random_person()
            if person.get("id") == previous_id:
                with open(PEOPLE_PATH, "r", encoding="utf-8") as f:
                    all_people = json.load(f)
                alternatives = [
                    p for p in all_people.values()
                    if p.get("chart") and p.get("category") in ("politician", "athlete", "entertainer")
                    and p.get("id") != previous_id
                ]
                if alternatives:
                    person = random.SystemRandom().choice(alternatives)
            previous_id = person.get("id")
            create_celebrity_post_for_schedule(access_token, person, publish_at)
        print("3일치 예약 준비 완료: 6편")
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

    html = build_html(post["html_body"], None if person else fetch_image(post.get("image_query", post["title"])), person)
    result = create_blogger_post(access_token, post["title"], html, labels)
    print("발행 완료:", result.get("url", result))
    print("적용 라벨:", labels)

if __name__ == "__main__":
    main()
