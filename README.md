# Blogger 자동 포스팅 (GitHub Actions)

매일 2회(KST 09:00 / 15:00) Gemini API(무료)로 유명인/역사적 인물의 사주(명리학) 분석
글을 생성하고, Blogger 공식 API로 자동 발행합니다.

## 주제 영역 / 이미지 (중요)
`scripts/people.json`에 등록된 인물 데이터(생년월일 등 공개된 사실 정보)만 사용합니다.
출생 양력/음력 구분이나 출생 시각이 확인되지 않은 인물은 사주 원국·십성·오행 등을
추정하지 않도록 `generate_celebrity_post()`에서 강제합니다.

**인물 본인의 실제 사진은 이 파이프라인에서 다루지 않습니다.** 초상권·저작권 리스크
때문입니다. 이유와 (리스크를 감수하고) 직접 구현하고 싶을 경우의 설계는
`scripts/post_to_blogger.py` 안의 "[다른 AI/개발자에게]" 주석 블록에 설명되어 있습니다.

## 동작 방식
1. `POST_MODE` 환경변수로 `general`(생활정보, `keywords.json` 사용) 또는
   `celebrity`(사주 분석, `people.json` 사용) 모드를 선택합니다. 기본은 `celebrity`.
2. Gemini API(`gemini-2.5-flash`, 무료 등급)로 제목+본문(HTML)을 생성합니다.
3. (선택) Unsplash API로 '범용 상징 이미지'(인물 사진 아님) 1장을 본문에 삽입합니다.
   `UNSPLASH_ACCESS_KEY`가 없으면 이미지 없이 발행됩니다.
4. Blogger API로 먼저 **초안(draft)** 으로 저장합니다.
5. `SCHEDULE_HOURS_FROM_NOW`가 설정되어 있으면 그 시간 뒤로 **예약 발행**합니다.
   없으면 초안 상태로 남습니다 (사람이 검수 후 수동 발행 가능).

## 사전 준비 (최초 1회만)

### 1. Blogger 블로그 만들기
이미 블로그가 있으면 건너뛰세요. 블로그 설정 → 기본 탭 또는 대시보드 URL에서
**블로그 ID**를 확인합니다 (예: `blogger.com/blog/posts/<숫자>`의 그 숫자).

### 2. Google Cloud에서 OAuth 앱 등록 (Blogger API용)
1. https://console.cloud.google.com 접속 → 프로젝트 생성
2. "API 및 서비스 → 라이브러리"에서 **Blogger API v3** 검색 후 "사용 설정"
3. "OAuth 동의 화면"(또는 "Google 인증 플랫폼") → User Type: 외부(External) →
   앱 정보 입력 → 테스트 사용자에 본인 구글 계정 추가
4. "클라이언트" → "+ 클라이언트 만들기" → 애플리케이션 유형: **웹 애플리케이션** →
   승인된 리디렉션 URI에 `https://developers.google.com/oauthplayground` 추가 → 생성
   → **클라이언트 ID / 클라이언트 보안비밀**을 저장

### 3. Refresh Token 발급 (OAuth Playground, 터미널 불필요)
1. https://developers.google.com/oauthplayground 접속
2. 오른쪽 상단 톱니바퀴(⚙️) → "Use your own OAuth credentials" 체크 →
   2단계에서 받은 Client ID/Secret 입력
3. 왼쪽 "Input your own scopes"에 `https://www.googleapis.com/auth/blogger` 입력 →
   "Authorize APIs" → 본인 구글 계정으로 로그인/승인
4. "Exchange authorization code for tokens" 클릭 → **Refresh token** 값 확인

### 4. Gemini API 키 발급 (무료)
https://aistudio.google.com/apikey → 로그인 → "Create API key"

### 5. (선택) Unsplash API 키 발급
https://unsplash.com/developers → "New Application" → Access Key 발급.
설정하지 않으면 이미지 없이 텍스트만 발행됩니다.

### 6. GitHub 저장소에 Secrets 등록
저장소 → Settings → Secrets and variables → Actions → New repository secret 에서
아래 값들을 등록합니다.

| Secret 이름 | 값 |
|---|---|
| `GEMINI_API_KEY` | 4단계에서 발급받은 Gemini API 키 |
| `UNSPLASH_ACCESS_KEY` | Unsplash Access Key (선택) |
| `BLOGGER_BLOG_ID` | 1단계에서 확인한 블로그 ID |
| `GOOGLE_CLIENT_ID` | 2단계에서 발급받은 클라이언트 ID |
| `GOOGLE_CLIENT_SECRET` | 2단계에서 발급받은 클라이언트 시크릿 |
| `GOOGLE_REFRESH_TOKEN` | 3단계에서 발급받은 refresh token |

### 7. 워크플로 테스트
저장소의 "Actions" 탭 → "Blogger 자동 포스팅 (하루 2회)" → "Run workflow" 버튼으로
`post_mode`(celebrity/general)와 `person_id`를 선택해 수동 테스트할 수 있습니다.
이후로는 매일 자동으로 2회 실행됩니다.

## 인물 추가하기
`scripts/people.json`에 아래 형식으로 추가합니다. 출생 시각·양력/음력이 불확실하면
`"unknown"`/`null`로 두면 됩니다 (스크립트가 자동으로 추정 해석을 금지시킵니다).

```json
"인물ID": {
  "id": "인물ID",
  "name": "이름",
  "birth_date": "YYYY-MM-DD",
  "birth_date_calendar": "solar | lunar | unknown",
  "birth_time": null,
  "birth_place": "출생지",
  "birth_information_note": "출처와 불확실한 부분 설명",
  "sources": ["출처 URL"]
}
```

## 일반 주제(생활정보) 수정하기
`POST_MODE=general`일 때 사용되는 `scripts/keywords.json`의 `topics` 배열을
자유롭게 수정·추가·삭제하면 됩니다.

## 알려진 한계 (사실 기준)
- refresh token은 구글 OAuth 앱이 "테스트" 상태면 6개월 후 만료될 수 있습니다.
  장기 운영 시 OAuth 동의 화면을 "게시(Production)" 상태로 전환하는 것이 안전합니다.
- Gemini 무료 등급은 분당/일일 요청 수에 제한이 있습니다. 하루 2개 글 생성은
  충분히 한도 내이지만, 한도를 초과하면 해당 실행이 실패할 수 있습니다.
- 생성된 글은 초안으로 저장되므로 자동 공개 전에 검수가 가능합니다. 다만
  `SCHEDULE_HOURS_FROM_NOW`가 설정되면 검수 없이 예약 시간에 자동 공개됩니다.
- 애드센스 수익은 트래픽·CPC·승인 여부에 따라 달라지며, 이 자동화 자체가
  수익을 보장하지 않습니다.
