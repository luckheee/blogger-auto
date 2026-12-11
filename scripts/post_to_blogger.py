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

def create_blogger_post(access_token: str, title: str, content: str, labels: list[str] | None = None) -> dict:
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
    if not schedule_hours:
        print(f"초안 저장 완료 (post_id={post_id}). 발행 설정이 없어 초안 상태 유지.")
        return draft

    publish_at = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=float(schedule_hours))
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

def main():
    mode = os.environ.get("POST_MODE", "celebrity").strip().lower()
    person = None
    if mode == "celebrity":
        person_id = os.environ.get("PERSON_ID", "").strip()
        person = load_person(person_id) if person_id else choose_random_person()
        print(f"유명인 사주 콘텐츠 생성: {person['name']}")
        post = generate_celebrity_post(person)
        labels = post.get("labels", [])
    elif mode == "general":
        topic = pick_todays_topic()
        print(f"오늘의 일반 주제: {topic}")
        post = generate_post(topic)
        labels = []
    else:
        raise ValueError("POST_MODE는 general 또는 celebrity여야 합니다.")

    image = fetch_image(post.get("image_query", post["title"])) if not person else None
    html = build_html(post["html_body"], image, person)
    access_token = get_access_token()
    result = create_blogger_post(access_token, post["title"], html, labels)
    print("발행 완료:", result.get("url", result))
    print("적용 라벨:", labels)


if __name__ == "__main__":
    main()
