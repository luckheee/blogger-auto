"""Verify that Blogger scheduled posts actually transition to LIVE after their scheduled time."""
import os
import datetime as dt
import requests
from zoneinfo import ZoneInfo

TOKEN_URL = "https://oauth2.googleapis.com/token"
SEOUL = ZoneInfo("Asia/Seoul")
GRACE_MINUTES = int(os.environ.get("PUBLISH_GRACE_MINUTES", "30"))

def get_access_token():
    r = requests.post(TOKEN_URL, data={
        "client_id": os.environ["GOOGLE_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }, timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]

def list_posts(blog_id, token, status):
    url = f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}/posts"
    posts, page = [], None
    while True:
        params = {"access_token": token, "maxResults": 500, "status": status}
        if page:
            params["pageToken"] = page
        r = requests.get(url, params=params, timeout=30)
        r.raise_for_status()
        data = r.json()
        posts.extend(data.get("items", []))
        page = data.get("nextPageToken")
        if not page:
            return posts

def parse_time(value):
    if not value:
        return None
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(SEOUL)

def main():
    blog_id = os.environ["BLOGGER_BLOG_ID"]
    token = get_access_token()
    now = dt.datetime.now(SEOUL)
    live = list_posts(blog_id, token, "LIVE")
    scheduled = list_posts(blog_id, token, "SCHEDULED")
    cutoff = now - dt.timedelta(minutes=GRACE_MINUTES)
    overdue = []
    recent_live = []
    for post in scheduled:
        when = parse_time(post.get("published"))
        if when and when <= cutoff:
            overdue.append((when, post))
    for post in live:
        when = parse_time(post.get("published"))
        if when and now - dt.timedelta(hours=26) <= when <= now + dt.timedelta(minutes=5):
            recent_live.append((when, post))
    print(f"검증 시각(KST): {now:%Y-%m-%d %H:%M:%S}")
    print(f"전체 공개 글 {len(live)}편 / 예약 글 {len(scheduled)}편")
    print(f"최근 26시간 실제 공개 확인 {len(recent_live)}편")
    for when, post in sorted(recent_live):
        print(f"실제 공개 확인: {when:%Y-%m-%d %H:%M} / {post.get('title')} / {post.get('url')}")
    if overdue:
        print(f"발행 지연: 예정 시각에서 {GRACE_MINUTES}분 초과한 미공개 예약 {len(overdue)}편")
        for when, post in sorted(overdue):
            print(f"미공개: {when:%Y-%m-%d %H:%M} / {post.get('title')} / ID={post.get('id')}")
        raise SystemExit(1)
    print("검증 결과: 발행 지연 예약글 없음")

if __name__ == "__main__":
    main()
