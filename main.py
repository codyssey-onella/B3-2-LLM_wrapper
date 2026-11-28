import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

CONFIG_PATH: Path = Path(__file__).resolve().parent / "config.json"


def main() -> None:
    config: dict[str, Any] = load_config(CONFIG_PATH)
    args: argparse.Namespace = parse_args(config)
    api_key: str = get_api_key(str(config["env_api_key_name"]))

    test_prompt: str = "테스트 호출임. 대괄호 안에 있는 메시지를 그대로 답변해줘: [뭉탱이]"
    print(f"[INFO] AI API 요청 중... (model={args.model}, temperature={args.temperature}, max_tokens={args.max_tokens})")
    result: str = call_llm(
        api_url=str(config["api_url"]),
        anthropic_version=str(config["anthropic_version"]),
        api_key=api_key,
        model=args.model,
        max_tokens=args.max_tokens,
        temperature=args.temperature,
        user_prompt=test_prompt,
    )
    print("[DONE] 응답 수신 완료")
    print(result)


def load_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        print(f"[ERROR] 설정 파일을 찾을 수 없습니다: {path}", file=sys.stderr)
        sys.exit(1)
    try:
        with path.open("r", encoding="utf-8") as f:
            return dict(json.load(f))
    except (OSError, json.JSONDecodeError) as e:
        print(f"[ERROR] 설정 파일 읽기 실패 ({path}): {e}", file=sys.stderr)
        sys.exit(1)


def parse_args(config: dict[str, Any]) -> argparse.Namespace:
    default_model: str = str(config["default_model"])
    default_max_tokens: int = int(config["default_max_tokens"])
    default_temperature: float = float(config["default_temperature"])

    parser = argparse.ArgumentParser(description="AI 기반 Git 커밋/PR 자동 생성기")
    parser.add_argument(
        "--model",
        type=str,
        default=default_model,
        help=f"호출할 LLM 모델 ID (기본값: {default_model})",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=default_max_tokens,
        help=f"최대 생성 토큰 수 (기본값: {default_max_tokens})",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=default_temperature,
        help=f"생성 온도 값 (기본값: {default_temperature})",
    )
    return parser.parse_args()


def get_api_key(env_name: str) -> str:
    api_key: str | None = os.environ.get(env_name)
    if not api_key:
        print(f"[ERROR] {env_name} 환경변수가 설정되지 않았습니다.", file=sys.stderr)
        print(f'예) export {env_name}="YOUR_KEY"', file=sys.stderr)
        sys.exit(1)
    return api_key


def call_llm(
    api_url: str,
    anthropic_version: str,
    api_key: str,
    model: str,
    max_tokens: int,
    temperature: float,
    user_prompt: str,
    system_prompt: str | None = None,
) -> str:
    payload: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    if system_prompt:
        payload["system"] = system_prompt

    data: bytes = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        api_url,
        data=data,
        headers={
            "x-api-key": api_key,
            "anthropic-version": anthropic_version,
            "content-type": "application/json",
        },
        method="POST",
    )

    # 요청 출력
    print_http_body("HTTP Request Body", payload)

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw_body: str = resp.read().decode("utf-8")
            body: dict[str, Any] = json.loads(raw_body)

            # 응답 출력
            print_http_body("HTTP Response Body", body)

            content_blocks: list[dict[str, Any]] = body.get("content", [])
            if not content_blocks or "text" not in content_blocks[0]:
                raise ValueError(f"예상치 못한 응답 형식: {raw_body}")
            return str(content_blocks[0]["text"])
    except urllib.error.HTTPError as e:
        error_detail: str = e.read().decode("utf-8", errors="replace")
        print(f"[ERROR] API 호출 실패 (HTTP {e.code}): {error_detail}", file=sys.stderr)
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"[ERROR] 네트워크 오류: {e.reason}", file=sys.stderr)
        sys.exit(1)
    except (json.JSONDecodeError, ValueError) as e:
        print(f"[ERROR] 응답 파싱 오류: {e}", file=sys.stderr)
        sys.exit(1)


def print_http_body(label: str, body: dict[str, Any]) -> None:
    formatted: str = json.dumps(body, ensure_ascii=False, indent=2)
    print(f"--- {label} ---")
    print(formatted)
    print("-" * (len(label) + 8))


if __name__ == "__main__":
    main()
