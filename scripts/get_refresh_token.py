"""
최초 1회, 본인 컴퓨터(또는 이 대화창의 터미널)에서 직접 실행해서
GOOGLE_REFRESH_TOKEN 값을 발급받는 스크립트입니다.

사용법:
  1. pip install google-auth-oauthlib
  2. 아래 CLIENT_ID / CLIENT_SECRET을 본인 값으로 수정하거나,
     환경변수 GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET로 전달
  3. python get_refresh_token.py 실행
  4. 브라우저가 열리면 본인 구글 계정으로 로그인 + 권한 허용
  5. 터미널에 출력되는 refresh_token 값을 GitHub Secrets의
     GOOGLE_REFRESH_TOKEN에 등록
"""
import os
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/blogger"]


def main():
    client_id = os.environ.get("GOOGLE_CLIENT_ID") or input("Client ID: ").strip()
    client_secret = (
        os.environ.get("GOOGLE_CLIENT_SECRET") or input("Client Secret: ").strip()
    )

    client_config = {
        "installed": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }
    }

    flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
    creds = flow.run_local_server(port=0)

    print("\n=== 아래 값을 GitHub Secrets에 등록하세요 ===")
    print("GOOGLE_REFRESH_TOKEN =", creds.refresh_token)


if __name__ == "__main__":
    main()
