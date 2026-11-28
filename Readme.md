일단 Read

# cURL 호출예시 (anthrophic)

Public API Base URL
https://copa.codyssey.kr

## Anthropic 규격은 max_tokens가 필수이고, anthropic-version 헤더를 함께 보낸다.
curl https://copa.codyssey.kr/v1/messages \
  -H "x-api-key: <virtual-key>" \
  -H "anthropic-version: 2023-06-01" \
  -H "content-type: application/json" \
  -d '{"model":"claude-sonnet-4","max_tokens":1024,"messages":[{"role":"user","content":"안녕하세요"}]}'

## 응답은 choices가 아니라 content 블록 배열이다.

{ "content": [ { "type": "text", "text": "..." } ], "usage": { ... } }

# Python 호출예시

import requests

response = requests.post(
    "https://copa.codyssey.kr/v1/messages",
    headers={
        "x-api-key": "<virtual-key>",
        "anthropic-version": "2023-06-01",
    },
    json={
        "model": "claude-sonnet-4",
        "max_tokens": 1024,  # Anthropic 규격에서는 필수
        # 시스템 프롬프트는 messages가 아니라 최상위 system 필드에 넣는다.
        "system": "당신은 친절한 학습 도우미입니다.",
        "messages": [{"role": "user", "content": "안녕하세요"}],
    },
)
# OpenAI 규격의 choices[0].message.content 와 위치가 다르다.
print(response.json()["content"][0]["text"])


---

# 트러블슈팅

## macOS에서 `SSL: CERTIFICATE_VERIFY_FAILED` 오류 발생 시

- **증상**: `python3 main.py` 실행 시 `[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate` 오류 발생
- **원인**: python.org 공식 인스톨러로 macOS에 Python을 설치한 경우, 기본 루트 SSL 인증서(`cert.pem`)가 설치되어 있지 않아 HTTPS 요청 검증에 실패함
- **해결**: 아래 명령어로 Python 루트 인증서를 설치 (설치된 Python 버전에 맞게 경로 조정)

```bash
"/Applications/Python 3.13/Install Certificates.command"
```
