"""
Claude API로 블로그 글 본문(HTML)과 제목을 생성한다.
"""
import os
import json
import re
import anthropic


def generate_post(topic: str) -> dict:
    """
    topic: 키워드/소재 한 줄
    반환: {"title": str, "html_body": str, "image_query": str}
    """
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    prompt = f"""당신은 한국어 생활정보 블로그 작가입니다. 아래 주제로 블로그 글을 작성하세요.

주제: {topic}

요구사항:
- 제목은 검색 의도에 맞게 구체적으로 (예: "~하는 법", "~비교", "~총정리")
- 본문은 HTML 형식으로 작성 (h2, h3, p, ul/li, strong 태그 사용)
- 분량은 1200~1800자 내외
- 서두에 결론 요약을 먼저 제시 (AI 검색 시대 SEO 권장사항)
- 표절 없이 직접 서술하고, 확인되지 않은 통계·수치는 "일반적으로", "경우에 따라" 등으로 완화해서 표현
- 글 끝에 "※ 본 글은 일반적인 정보 제공 목적이며, 구체적인 사안은 관련 기관·전문가에 확인하시기 바랍니다." 문구 추가
- 영어 광고 키워드를 억지로 넣지 말 것

다음 JSON 형식으로만 응답하세요 (다른 텍스트 없이):
{{"title": "제목", "html_body": "<h2>...</h2><p>...</p>...", "image_query": "이 글에 어울리는 이미지를 검색할 영어 키워드 2-3단어"}}"""

    message = client.messages.create(
        model="claude-sonnet-5",
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = message.content[0].text.strip()
    # 코드블록으로 감싸져 오는 경우 제거
    raw = re.sub(r"^```(json)?", "", raw.strip())
    raw = re.sub(r"```$", "", raw.strip())
    data = json.loads(raw)
    return data


if __name__ == "__main__":
    import sys
    result = generate_post(sys.argv[1] if len(sys.argv) > 1 else "테스트 주제")
    print(json.dumps(result, ensure_ascii=False, indent=2))
