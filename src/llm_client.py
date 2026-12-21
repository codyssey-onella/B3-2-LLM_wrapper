from dataclasses import dataclass
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

COMMIT_SUBJECT_RECOMMENDED_LEN: int = 50
COMMIT_SUBJECT_MAX_LEN: int = 72
PR_TITLE_MAX_LEN: int = 80
PR_REQUIRED_SECTIONS: list[str] = ["Why", "What", "How to Test"]


@dataclass(frozen=True)
class PersonaSpec:
    """커밋/PR 하단에 추가할 페르소나 섹션의 제목과 프롬프트 지침."""

    section_title: str
    instruction: str
    user_suffix: str


PERSONA_SPECS: dict[str, PersonaSpec] = {
    "ronaldo": PersonaSpec(
        section_title="날두의 한마디",
        instruction=(
            "[추가 섹션 규칙: ## 날두의 한마디]\n"
            "기존 출력의 맨 마지막에 빈 줄을 1줄 넣고, 반드시 '## 날두의 한마디' 섹션을 추가하세요.\n"
            "이 섹션은 이번 코드 변경 사항을 크리스티아누 호날두의 '[Web발신] 너는 나를 존중해야 한다' 밈 말투로 자화자찬하며 설명합니다.\n"
            "반드시 아래 규칙을 지키세요:\n"
            "1. 첫 줄은 '[Web발신]'으로 시작하고, 그 다음 줄에 본문을 작성하세요.\n"
            "2. 본문은 반드시 모든 띄어쓰기(공백)와 줄바꿈을 제거한 단일 문단(노스페이스)으로 빽빽하게 작성하세요.\n"
            "3. 4단계 구조를 따르세요:\n"
            "   - 도입: '너는[이번변경/기능]을존중해야한다'로 시작\n"
            "   - 전개: 이번 변경의 압도적 스펙/기여를 '또한', '동시에'로 이어가며 자아도취\n"
            "   - 위기: '은혜를모르는[리뷰어/비판자/레거시]은내가[단점]이라며깎아내리지만내가최고이고내가본질이라는사실은바뀌지않는다'\n"
            "   - 결말: '내가[이번변경/선택]을한이유는[자격지심]이아니라[더원대한명분]을위한것이지단지[세속적이유]때문이아니다'\n"
            "4. 레퍼런스 톤앤매너:\n"
            "[Web발신]\n"
            "너는나를존중해야한다나는발롱도르5개와수많은개인트로피를들어올렸으며2016유로에서포르투갈을이끌고우승을차지했고동시에A매치역대최다득점자이다"
            "또한챔스역대최다득점자이자5번이나우승을차지한레알마드리드의상징이다은혜를모르는맨유보드진과팬들은내가맨유의골칫덩이라며쫓아냈지만"
            "내가세계최고이고내가팀보다위대하다는사실은바뀌지않는다내가사우디에간이유는메시에대한자격지심이아니라유럽에서이룰수있는모든것을이루었기에"
            "아시아를정복하기위해간것이지단지돈을위해서간것이아니다"
        ),
        user_suffix=" 그리고 맨 마지막에 '## 날두의 한마디' 섹션을 호날두 밈 말투(공백 제거)로 추가해줘.",
    ),
    "joseon": PersonaSpec(
        section_title="상소문",
        instruction=(
            "[추가 섹션 규칙: ## 상소문]\n"
            "기존 출력의 맨 마지막에 빈 줄을 1줄 넣고, 반드시 '## 상소문' 섹션을 추가하세요.\n"
            "이 섹션은 조선시대 충신이 임금(전하/코드 리뷰어)에게 올리는 비장한 상소문 말투로 이번 코드 변경 사항을 아뢰며 머지(윤허)를 청합니다.\n"
            "반드시 아래 규칙을 지키세요:\n"
            "1. 첫 문장은 반드시 '전하, 통촉하여 주시옵소서.'로 시작하세요.\n"
            "2. '소신', '~하옵나이다', '~사오니', '~하소서', '성은이 망극하옵나이다' 등 조선시대 상소문 고어체를 일관되게 사용하세요.\n"
            "3. 이번 코드 변경의 핵심 내용과 당위성을 비장하고 격식 있게 아뢰고, 기존 코드의 폐단(레거시/불편함)을 바로잡기 위함임을 강조하세요.\n"
            "4. 마지막 문장은 반드시 '부디 이 변경을 윤허하여 주시옵소서.'로 마무리하세요."
        ),
        user_suffix=" 그리고 맨 마지막에 '## 상소문' 섹션을 조선시대 상소문 말투로 추가해줘.",
    ),
}
PERSONA_NAMES: list[str] = list(PERSONA_SPECS.keys())


@dataclass(frozen=True)
class AppConfig:
    """config.json에서 로드한 애플리케이션 기본 설정."""

    api_url: str
    anthropic_version: str
    env_api_key_name: str
    default_model: str
    persona_model: str
    default_max_tokens: int
    persona_max_tokens: int
    default_temperature: float
    persona_temperature: float


@dataclass(frozen=True)
class PromptPair:
    """LLM 호출에 사용할 system 프롬프트와 user 프롬프트 쌍."""

    system: str
    user: str


@dataclass(frozen=True)
class PrDraft:
    """생성된 Pull Request 제목과 본문."""

    title: str
    body: str


def get_api_key(env_name: str) -> str:
    """지정한 환경변수에서 API Key를 조회하며, 미설정 시 안내 후 종료한다."""
    api_key: str | None = os.environ.get(env_name)
    if not api_key:
        print(f"[ERROR] {env_name} 환경변수가 설정되지 않았습니다.", file=sys.stderr)
        print(f'예) export {env_name}="YOUR_KEY"', file=sys.stderr)
        sys.exit(1)
    return api_key


def generate_commit_message(
    config: AppConfig,
    api_key: str,
    model: str,
    max_tokens: int,
    temperature: float,
    git_status: str,
    git_diff: str,
    persona: str | None = None,
) -> str:
    """Git 변경 사항으로 프롬프트를 구성해 LLM을 호출하고, 후처리된 커밋 메시지를 반환한다."""
    prompts: PromptPair = build_commit_prompts(
        git_status=git_status,
        git_diff=git_diff,
        persona=persona,
    )

    print(
        f"[INFO] AI API 요청 중... "
        f"(model={model}, temperature={temperature}, max_tokens={max_tokens})"
    )
    raw_response: str = call_llm(
        api_url=config.api_url,
        anthropic_version=config.anthropic_version,
        api_key=api_key,
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        user_prompt=prompts.user,
        system_prompt=prompts.system,
    )
    cleaned: str = clean_llm_output(raw_response)
    return postprocess_commit_message(cleaned)


def generate_pr_draft(
    config: AppConfig,
    api_key: str,
    model: str,
    max_tokens: int,
    temperature: float,
    branch_name: str,
    change_summary: str,
    git_diff: str,
    persona: str | None = None,
) -> PrDraft:
    """Git 변경 사항으로 프롬프트를 구성해 LLM을 호출하고, 후처리된 PR 초안을 반환한다."""
    prompts: PromptPair = build_pr_prompts(
        branch_name=branch_name,
        change_summary=change_summary,
        git_diff=git_diff,
        persona=persona,
    )

    print(
        f"[INFO] AI API 요청 중... "
        f"(model={model}, temperature={temperature}, max_tokens={max_tokens})"
    )
    raw_response: str = call_llm(
        api_url=config.api_url,
        anthropic_version=config.anthropic_version,
        api_key=api_key,
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        user_prompt=prompts.user,
        system_prompt=prompts.system,
    )
    cleaned: str = clean_llm_output(raw_response)
    return postprocess_pr_draft(cleaned)


def build_commit_prompts(
    git_status: str,
    git_diff: str,
    persona: str | None = None,
) -> PromptPair:
    """커밋 메시지 생성 규칙(system)과 Git 변경 컨텍스트(user) 프롬프트를 생성한다."""
    system_prompt: str = (
        "당신은 실무 경험이 풍부한 소프트웨어 엔지니어입니다. "
        "주어진 git status와 git diff를 분석해 명확하고 간결한 한국어 Git 커밋 메시지를 작성하세요.\n"
        "반드시 아래 규칙을 지키세요:\n"
        f"1. 첫 줄은 커밋 제목 1줄로 작성 (Conventional Commits 형식 예: feat:, fix:, refactor:, docs:, chore:). "
        f"{COMMIT_SUBJECT_RECOMMENDED_LEN}자 이내 권장, 최대 {COMMIT_SUBJECT_MAX_LEN}자 엄수.\n"
        "2. 제목 다음에는 빈 줄을 1줄 넣고, 본문에 변경된 파일/모듈과 핵심 변경 사항을 '- ' 불릿 2~4개로 요약하세요.\n"
        "3. 마크다운 코드 블록(```)이나 불필요한 부연 설명 없이 커밋 메시지 본문만 출력하세요."
    )
    persona_spec: PersonaSpec | None = None
    if persona:
        persona_spec = PERSONA_SPECS.get(persona)
    if persona_spec is not None:
        system_prompt += f"\n\n{persona_spec.instruction}"

    diff_section: str = git_diff
    if not diff_section:
        diff_section = "(추적 중인 파일의 diff 없음 - 신규 untracked 파일만 존재)"

    persona_suffix: str = ""
    if persona_spec is not None:
        persona_suffix = persona_spec.user_suffix

    user_prompt: str = (
        f"[git status --short]\n{git_status}\n\n"
        f"[git diff HEAD]\n{diff_section}\n\n"
        f"위 변경 사항에 맞는 커밋 메시지를 작성해줘.{persona_suffix}"
    )
    return PromptPair(system=system_prompt, user=user_prompt)


def build_pr_prompts(
    branch_name: str,
    change_summary: str,
    git_diff: str,
    persona: str | None = None,
) -> PromptPair:
    """PR 제목/본문 생성 규칙(system)과 Git 변경 컨텍스트(user) 프롬프트를 생성한다."""
    system_prompt: str = (
        "당신은 실무 경험이 풍부한 소프트웨어 엔지니어입니다. "
        "주어진 Git 변경 사항을 분석해 명확한 한국어 Pull Request 제목과 본문을 작성하세요.\n"
        "반드시 아래 형식을 정확히 지키세요:\n"
        f"1. 첫 줄은 PR 제목 1줄만 작성 (최대 {PR_TITLE_MAX_LEN}자 엄수, Conventional Commits 스타일 권장).\n"
        "2. 제목 다음에는 빈 줄을 1줄 넣고, 본문에 반드시 아래 3개 마크다운 섹션을 순서대로 포함하세요:\n"
        "   ## Why\n"
        "   ## What\n"
        "   ## How to Test\n"
        "3. 각 섹션 아래에는 최소 1개 이상의 '- ' 불릿 항목을 작성하세요.\n"
        "4. 전체를 마크다운 코드 블록(```)으로 감싸지 말고 바로 PR 제목부터 출력하세요."
    )
    persona_spec: PersonaSpec | None = None
    if persona:
        persona_spec = PERSONA_SPECS.get(persona)
    if persona_spec is not None:
        system_prompt += f"\n\n{persona_spec.instruction}"

    diff_section: str = git_diff
    if not diff_section:
        diff_section = "(추적 중인 파일의 diff 없음 - 신규 untracked 파일만 존재)"

    persona_suffix: str = ""
    if persona_spec is not None:
        persona_suffix = persona_spec.user_suffix

    branch_label: str = branch_name
    if not branch_label:
        branch_label = "(detached HEAD)"

    user_prompt: str = (
        f"[현재 브랜치]\n{branch_label}\n\n"
        f"[변경 요약]\n{change_summary}\n\n"
        f"[git diff]\n{diff_section}\n\n"
        f"위 변경 사항에 맞는 PR 제목과 본문(Why / What / How to Test)을 작성해줘.{persona_suffix}"
    )
    return PromptPair(system=system_prompt, user=user_prompt)


def clean_llm_output(text: str) -> str:
    """LLM 응답 앞뒤의 공백 및 불필요한 마크다운 코드 블록 펜스(```)를 제거한다."""
    cleaned: str = text.strip()
    if not cleaned.startswith("```"):
        return cleaned

    lines: list[str] = cleaned.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def postprocess_commit_message(message: str) -> str:
    """커밋 제목이 최대 길이(72자)를 초과하면 절단하고 경고 로그를 출력한다."""
    lines: list[str] = message.splitlines()
    if not lines:
        return message

    subject: str = lines[0].strip()
    if len(subject) <= COMMIT_SUBJECT_MAX_LEN:
        return message

    original_len: int = len(subject)
    lines[0] = subject[: COMMIT_SUBJECT_MAX_LEN - 3].rstrip() + "..."
    print(
        f"[WARN] 커밋 제목이 최대 길이({COMMIT_SUBJECT_MAX_LEN}자)를 초과하여 초과분을 임의 제거했습니다."
        f"({original_len}자 -> {len(lines[0])}자)."
    )
    return "\n".join(lines)


def postprocess_pr_draft(text: str) -> PrDraft:
    """LLM 응답을 PR 제목과 본문으로 분리하고, 제목 길이 절단 및 필수 섹션을 점검한다."""
    lines: list[str] = text.splitlines()
    if not lines:
        return PrDraft(title="", body="")

    title: str = lines[0].strip().removeprefix("# ").removeprefix("Title:").strip()
    if len(title) > PR_TITLE_MAX_LEN:
        original_len: int = len(title)
        title = title[: PR_TITLE_MAX_LEN - 3].rstrip() + "..."
        print(
            f"[WARN] PR 제목이 최대 길이({PR_TITLE_MAX_LEN}자)를 초과하여 절단했습니다 "
            f"({original_len}자 -> {len(title)}자)."
        )

    body: str = "\n".join(lines[1:]).strip()
    warn_missing_pr_sections(body)
    return PrDraft(title=title, body=body)


def warn_missing_pr_sections(body: str) -> None:
    """PR 본문에 필수 섹션(Why/What/How to Test)과 각 섹션의 불릿이 있는지 점검해 경고한다."""
    sections: dict[str, list[str]] = {}
    current_section: str | None = None

    for raw_line in body.splitlines():
        line: str = raw_line.strip()
        if line.startswith("## "):
            current_section = line[3:].strip()
            sections[current_section] = []
        elif current_section is not None and line:
            sections[current_section].append(line)

    for required in PR_REQUIRED_SECTIONS:
        if required not in sections:
            print(f"[WARN] PR 본문에 필수 섹션 '## {required}'가 누락되었습니다.")
            continue

        has_bullet: bool = False
        for item in sections[required]:
            if item.startswith("- ") or item.startswith("* "):
                has_bullet = True
                break
        if not has_bullet:
            print(f"[WARN] PR 본문 '## {required}' 섹션에 불릿('- ') 항목이 없습니다.")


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
    """Anthropic Messages 호환 REST API를 호출해 생성된 텍스트를 반환한다."""
    # 요청 스펙 (Anthropic Messages API: POST /v1/messages)
    # Headers:
    #   x-api-key: <API_KEY>
    #   anthropic-version: "2023-06-01"
    #   content-type: "application/json"
    # Body:
    # {
    #   "model": "claude-haiku-4",
    #   "max_tokens": 1024,
    #   "temperature": 0.1,
    #   "system": "...",              # 선택
    #   "messages": [{"role": "user", "content": "..."}]
    # }
    payload: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    if system_prompt:
        payload["system"] = system_prompt

    data: bytes = json.dumps(payload).encode("utf-8")
    req: urllib.request.Request = urllib.request.Request(
        api_url,
        data=data,
        headers={
            "x-api-key": api_key,
            "anthropic-version": anthropic_version,
            "content-type": "application/json",
        },
        method="POST",
    )

    """서버에 연결 맺고 데이터를 받아오는 동안 30초 이상 응답이 없으면 Timeout. 데이터를 받으면 30초 타이머 초기화"""
    try:
        with urllib.request.urlopen(req, timeout=30) as resp: 
            raw_body: str = resp.read().decode("utf-8")
            body: dict[str, Any] = json.loads(raw_body)
            # 응답 JSON 스펙 (Anthropic Messages API)
            # {
            #   "id": "msg_...",
            #   "type": "message",
            #   "role": "assistant",
            #   "model": "claude-haiku-4-5-20251001",
            #   "content": [{"type": "text", "text": "..."}],
            #   "stop_reason": "end_turn",
            #   "usage": {"input_tokens": 13, "output_tokens": 5, ...}
            # }
            content_blocks: list[dict[str, Any]] = body.get("content", [])
            if not content_blocks or "text" not in content_blocks[0]:
                raise ValueError(f"예상치 못한 응답 형식: {raw_body}")
            return str(content_blocks[0]["text"])
    except urllib.error.HTTPError as e:
        error_detail: str = e.read().decode("utf-8", errors="replace")
        print(f"[ERROR] API 호출 실패 (HTTP {e.code}): {error_detail}", file=sys.stderr)
        sys.exit(1)
    except TimeoutError:
        print("[ERROR] API 요청 시간이 초과되었습니다.", file=sys.stderr)
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"[ERROR] 네트워크 오류: {e.reason}", file=sys.stderr)
        sys.exit(1)
    except (json.JSONDecodeError, ValueError) as e:
        print(f"[ERROR] 응답 파싱 오류: {e}", file=sys.stderr)
        sys.exit(1)
