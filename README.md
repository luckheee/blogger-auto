# Blogger 자동 포스팅 (GitHub Actions)

매일 2회(KST 09:00 / 15:00) Claude API로 글을 생성하고, Unsplash에서 이미지를 가져와
Blogger 공식 API로 자동 발행합니다.

## 동작 방식
1. `scripts/keywords.json`의 주제 목록에서 날짜 기준으로 오늘의 주제 1개를 고릅니다.
2. Claude API(`claude-sonnet-5`)로 제목+본문(HTML)을 생성합니다.
3. Unsplash API로 주제에 맞는 이미지 1장을 가져와 본문에 삽입합니다 (저작자 표시 포함, Unsplash 라이선스 요구사항).
4. Blogger API(`posts.insert`)로 글을 등록합니다. 즉시 발행이 기본이며,
   `SCHEDULE_HOURS_FROM_NOW` 환경변수를 주면 그만큼 뒤로 예약 발행됩니다.

## 사전 준비 (최초 1회만)

### 1. Blogger 블로그 만들기
이미 블로그가 있으면 건너뛰세요. 없다면 https://www.blogger.com 에서 새 블로그를 만들고,
블로그 설정 → 기본 탭에서 **블로그 ID**를 확인합니다 (URL 중간의 숫자 문자열).

### 2. Google Cloud에서 OAuth 앱 등록
1. https://console.cloud.google.com 접속 → 새 프로젝트 생성
2. "API 및 서비스 → 라이브러리"에서 **Blogger API v3** 검색 후 "사용 설정"
3. "API 및 서비스 → OAuth 동의 화면" → User Type: 외부(External) 선택 →
   앱 이름/이메일 등 입력 후 저장 (테스트 사용자에 본인 구글 계정 추가)
4. "API 및 서비스 → 사용자 인증 정보 → 사용자 인증 정보 만들기 → OAuth 클라이언트 ID"
   → 애플리케이션 유형: **데스크톱 앱** 선택 → 생성
   → **클라이언트 ID / 클라이언트 보안비밀(secret)**이 발급됩니다. 이 값을 저장해두세요.

### 3. Refresh Token 발급 (본인 컴퓨터에서 1회 실행)
이 단계는 브라우저 로그인이 필요해서 **Helen님의 컴퓨터**에서 직접 실행해야 합니다.

```bash
pip install google-auth-oauthlib
export GOOGLE_CLIENT_ID="위에서 받은 클라이언트 ID"
export GOOGLE_CLIENT_SECRET="위에서 받은 클라이언트 시크릿"
python scripts/get_refresh_token.py
```

브라우저가 열리면 구글 계정으로 로그인 → 권한 허용 → 터미널에 출력되는
`GOOGLE_REFRESH_TOKEN` 값을 복사해둡니다.

### 4. (선택) Unsplash API 키 발급
https://unsplash.com/developers → "New Application" → Access Key 발급.
설정하지 않으면 이미지 없이 텍스트만 발행됩니다.

### 5. Claude API 키 발급
https://console.anthropic.com → API Keys 메뉴에서 발급.

### 6. GitHub 저장소에 Secrets 등록
저장소 → Settings → Secrets and variables → Actions → New repository secret 에서
아래 6개를 등록합니다.

| Secret 이름 | 값 |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API 키 |
| `UNSPLASH_ACCESS_KEY` | Unsplash Access Key (선택) |
| `BLOGGER_BLOG_ID` | 1단계에서 확인한 블로그 ID |
| `GOOGLE_CLIENT_ID` | 2단계에서 발급받은 클라이언트 ID |
| `GOOGLE_CLIENT_SECRET` | 2단계에서 발급받은 클라이언트 시크릿 |
| `GOOGLE_REFRESH_TOKEN` | 3단계에서 발급받은 refresh token |

### 7. 워크플로 활성화 확인
저장소의 "Actions" 탭에서 "Blogger 자동 포스팅" 워크플로가 보이면,
"Run workflow" 버튼으로 수동 테스트 실행을 먼저 해보는 것을 권장합니다.
이후로는 매일 자동으로 2회 실행됩니다.

## 주제 수정하기
`scripts/keywords.json`의 `topics` 배열을 자유롭게 수정·추가·삭제하면 됩니다.
목록을 순서대로 소진하며, 끝까지 가면 처음부터 다시 순환합니다.

## 알려진 한계 (사실 기준)
- refresh token은 구글 OAuth 앱이 "테스트" 상태면 6개월 후 만료될 수 있습니다.
  장기 운영 시 OAuth 동의 화면을 "게시(Production)" 상태로 전환하는 것이 안전합니다.
- Claude가 생성하는 글은 검수 없이 자동 발행되므로, 사실관계 오류나 품질 편차가
  발생할 수 있습니다. 민감한 법률/의료/금융 조언으로 오인될 수 있는 내용은
  `keywords.json`에서 제외하는 것을 권장합니다.
- 애드센스 수익은 트래픽·CPC·승인 여부에 따라 달라지며, 이 자동화 자체가
  수익을 보장하지 않습니다.
