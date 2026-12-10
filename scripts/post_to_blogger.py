"""
1) keywords.json에서 오늘의 주제를 고르고
2) Claude API로 글을 생성하고
3) Unsplash에서 이미지를 가져오고
4) Blogger API로 글을 등록한다 (즉시발행 또는 예약발행)

필요한 환경변수 (GitHub Secrets로 주입):
  ANTHROPIC_API_KEY      - Claude API 키
  UNSPLASH_ACCESS_KEY    - Unsplash API 키 (이미지 없이 글만 올리려면 비워도 됨)
  BLOGGER_BLOG_ID        - Blogger 블로그 ID
  GOOGLE_CLIENT_ID       - OAuth 클라이언트 ID
  GOOGLE_CLIENT_SECRET   - OAuth 클라이언트 시크릿
  GOOGLE_REFRESH_TOKEN   - OAuth 리프레시 토큰

선택 환경변수:
  SCHEDULE_HOURS_FROM_NOW - 지정 시 그 시간만큼 뒤로 예약발행 (기본: 즉시발행)
"""
import os
import sys
import json
import datetime
import requests

sys.path.insert(0, os.path.dirname(__file__))
from generate_post import generate_post  # noqa: E402

KEYWORDS_PATH = os.path.join(os.path.dirname(__file__), "keywords.json")
BLOGGER_POST_URL = "https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts/"
TOKEN_URL = "https://oauth2.googleapis.com/token"
UNSPLASH_URL = "https://api.unsplash.com/photos/random"


def pick_todays_topic() -> str:
    with open(KEYWORDS_PATH, "r", encoding="utf-8") as f:
        topics = json.load(f)["topics"]

    now = datetime.datetime.utcnow() + datetime.timedelta(hours=9)  # KST
    day_index = now.timetuple().tm_yday
    # 하루 2회 실행(오전/오후) 중 어느 쪽인지로 같은 날 다른 주제를 고른다
    slot = 0 if now.hour < 12 else 1
    idx = (day_index * 2 + slot) % len(topics)
    return topics[idx]


def get_access_token() -> str:
    resp = requests.post(
        TOKEN_URL,
        data={
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "refresh_token": os.environ["GOOGLE_REFRESH_TOKEN"],
            "grant_type": "refresh_token",
        },
        timeout=30,
    )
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
        f'<p><img src="{image["url"]}" alt="본문 이미지" '
        f'style="max-width:100%;height:auto;" /></p>'
        f'<p style="font-size:12px;color:#888;">Photo by '
        f'<a href="{image["photographer_url"]}?utm_source=blogger&utm_medium=referral" '
        f'target="_blank" rel="noopener">{image["photographer"]}</a> on '
        f'<a href="https://unsplash.com/?utm_source=blogger&utm_medium=referral" '
        f'target="_blank" rel="noopener">Unsplash</a></p>'
    )
    return img_html + body


def create_blogger_post(access_token: str, title: str, content: str) -> dict:
    blog_id = os.environ["BLOGGER_BLOG_ID"]
    payload = {"kind": "blogger#post", "title": title, "content": content}

    schedule_hours = os.environ.get("SCHEDULE_HOURS_FROM_NOW")
    if schedule_hours:
        publish_at = datetime.datetime.utcnow() + datetime.timedelta(
            hours=float(schedule_hours)
        )
        payload["published"] = publish_at.isoformat("T") + "Z"

    resp = requests.post(
        BLOGGER_POST_URL.format(blog_id=blog_id),
        params={"access_token": access_token, "isDraft": "false"},
        json=payload,
        timeout=30,
    )
    if resp.status_code >= 300:
        print("Blogger API 오류:", resp.status_code, resp.text, file=sys.stderr)
        resp.raise_for_status()
    return resp.json()


def main():
    topic = pick_todays_topic()
    print(f"오늘의 주제: {topic}")

    post = generate_post(topic)
    image = fetch_image(post.get("image_query", topic))
    html = build_html(post["html_body"], image)

    access_token = get_access_token()
    result = create_blogger_post(access_token, post["title"], html)

    print("발행 완료:", result.get("url", result))


if __name__ == "__main__":
    main()
