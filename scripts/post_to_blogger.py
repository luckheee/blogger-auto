"""
환경변수 POST_MODE=general|celebrity 에 따라 Blogger 글을 생성·발행한다.
유명인 모드에서는 scripts/people.json의 인물 데이터를 사용한다.
"""
import os
import sys
import json
import datetime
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


def build_html(body: str, image: dict | None) -> str:
    if not image:
        return body
    img_html = (
        f'<p><img src="{image["url"]}" alt="본문 이미지" style="max-width:100%;height:auto;" /></p>'
        f'<p style="font-size:12px;color:#888;">Photo by '
        f'<a href="{image["photographer_url"]}?utm_source=blogger&utm_medium=referral" target="_blank" rel="noopener">{image["photographer"]}</a> on '
        f'<a href="https://unsplash.com/?utm_source=blogger&utm_medium=referral" target="_blank" rel="noopener">Unsplash</a></p>'
    )
    return img_html + body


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

    schedule_hours = os.environ.get("SCHEDULE_HOURS_FROM_NOW")
    if not schedule_hours:
        print(f"초안 저장 완료 (post_id={post_id}). 예약 시간 미설정으로 초안 상태 유지.")
        return draft

    publish_at = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=float(schedule_hours))
    publish_url = f"{BLOGGER_POST_URL.format(blog_id=blog_id)}{post_id}/publish"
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
    mode = os.environ.get("POST_MODE", "general").strip().lower()
    if mode == "celebrity":
        person_id = os.environ.get("PERSON_ID", "pomnyun").strip()
        person = load_person(person_id)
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

    image = fetch_image(post.get("image_query", post["title"]))
    html = build_html(post["html_body"], image)
    access_token = get_access_token()
    result = create_blogger_post(access_token, post["title"], html, labels)
    print("발행 완료:", result.get("url", result))
    print("적용 라벨:", labels)


if __name__ == "__main__":
    main()
