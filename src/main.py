import argparse
from datetime import datetime
import json
import sys
from pathlib import Path
from typing import Any

from git_utils import (
    MaskResult,
    get_commit_range_diff,
    get_commit_range_summary,
    get_current_branch,
    get_git_diff,
    get_git_status,
    mask_sensitive_info,
)

from llm_client import (
    PERSONA_NAMES,
    AppConfig,
    PrDraft,
    generate_commit_message,
    generate_pr_draft,
    get_api_key,
)

# 경로 연산자 "/"" Path 객체에 사용
BASE_DIR: Path = Path(__file__).resolve().parent.parent
CONFIG_PATH: Path = BASE_DIR / "config" / "config.json"
LOG_DIR: Path = BASE_DIR / "log"
LOG_PATH: Path = LOG_DIR / "history.log"

LOG_MAX_BYTES: int = 100 * 1024  # 100KB 초과 시 타임스탬프 파일명으로 로테이션


def main() -> None:
    """CLI 진입점: 최상위 예외 처리 및 설정·인자·API Key 준비"""
    try:
        config: AppConfig = load_config(CONFIG_PATH)
        args: argparse.Namespace = parse_args(config)
        api_key: str = get_api_key(config.env_api_key_name)

        if args.command == "commit":
            handle_commit(args=args, config=config, api_key=api_key)
            return

        if args.command == "pr":
            handle_pr(args=args, config=config, api_key=api_key)
            return

        print(f"[ERROR] 지원하지 않는 명령어입니다: {args.command}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n[INFO] 사용자에 의해 작업이 중단되었습니다.", file=sys.stderr)
        sys.exit(130)
    except Exception as e:
        print(f"[ERROR] 예상치 못한 오류가 발생했습니다: {e}", file=sys.stderr)
        sys.exit(1)


def load_config(path: Path) -> AppConfig:
    """config.json에서 API URL·버전·기본 모델 파라미터를 로드한다."""
    if not path.exists():
        print(f"[ERROR] 설정 파일을 찾을 수 없습니다: {path}", file=sys.stderr)
        sys.exit(1)

    try:
        with path.open("r", encoding="utf-8") as f:
            raw_config: dict[str, Any] = dict(json.load(f))
        return AppConfig(
            api_url=str(raw_config["api_url"]),
            anthropic_version=str(raw_config["anthropic_version"]),
            env_api_key_name=str(raw_config["env_api_key_name"]),
            default_model=str(raw_config["default_model"]),
            persona_model=str(raw_config.get("persona_model", raw_config["default_model"])),
            default_max_tokens=int(raw_config["default_max_tokens"]),
            persona_max_tokens=int(raw_config.get("persona_max_tokens", 2048)),
            default_temperature=float(raw_config["default_temperature"]),
            persona_temperature=float(raw_config.get("persona_temperature", 1.0)),
        )
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
        print(f"[ERROR] 설정 파일 읽기 실패 ({path}): {e}", file=sys.stderr)
        sys.exit(1)


def parse_args(config: AppConfig) -> argparse.Namespace:
    """config 기본값을 바탕으로 CLI 서브커맨드와 옵션을 파싱한다."""
    default_model: str = config.default_model
    persona_model: str = config.persona_model
    default_max_tokens: int = config.default_max_tokens
    default_temperature: float = config.default_temperature
    persona_max_tokens: int = config.persona_max_tokens
    persona_temperature: float = config.persona_temperature

    """commit 모드와 pr 모드가 공통으로 사용하는 옵션은 common_parser"""
    common_parser: argparse.ArgumentParser = argparse.ArgumentParser(add_help=False) # 자식 파서가 -h이 있으니 부모는 -h 제거
    common_parser.add_argument(
        "--model",
        type=str,
        default=None,
        help=f"호출할 LLM 모델 ID (기본값: {default_model}, 페르소나 사용 시 {persona_model})",
    )
    common_parser.add_argument(
        "--max-tokens",
        type=int,
        default=None,
        help=f"최대 생성 토큰 수 (기본값: {default_max_tokens}, 페르소나 사용 시 {persona_max_tokens})",
    )
    common_parser.add_argument(
        "--temperature",
        type=float,
        default=None,
        help=f"생성 온도 값 (기본값: {default_temperature}, 페르소나 사용 시 {persona_temperature})",
    )
    common_parser.add_argument(
        "--safe-mode",
        action="store_true",
        help="전송 전 diff에서 API Key, 시크릿, 이메일 등 민감정보를 마스킹",
    )
    common_parser.add_argument(
        "--persona",
        type=str,
        choices=PERSONA_NAMES,
        default=None,
        help=f"커밋/PR 하단에 추가할 페르소나 섹션 ({', '.join(PERSONA_NAMES)})",
    )
    common_parser.add_argument(
        "--ronaldoize",
        action="store_true",
        help="--persona ronaldo의 단축 옵션",
    )

    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description="AI 기반 Git 커밋/PR 자동 생성기"
    )

    subparsers: Any = parser.add_subparsers(dest="command", required=True)
    # commit parser 추가
    subparsers.add_parser(
        "commit",
        parents=[common_parser],
        help="현재 Git 변경 사항을 기반으로 커밋 메시지 생성",
    )

    # pr parser 추가
    pr_parser: argparse.ArgumentParser = subparsers.add_parser(
        "pr",
        parents=[common_parser],
        help="현재 Git 변경 사항 또는 최근 N개 커밋을 기반으로 PR 초안 생성",
    )
    pr_parser.add_argument(
        "--commits",
        type=int,
        default=None,
        help="최근 N개 커밋 범위(HEAD~N..HEAD)로 PR 초안 생성",
    )

    raw_args: list[str] = sys.argv[1:] # "python3 파일명 명령어 옵션..."
    if raw_args and not raw_args[0].startswith("-"):
        raw_args[0] = raw_args[0].lower()

    args: argparse.Namespace = parser.parse_args(raw_args)
    if args.persona is None and args.ronaldoize:
        args.persona = "ronaldo"
    if args.model is None:
        if args.persona:
            args.model = persona_model
        else:
            args.model = default_model
    if args.max_tokens is None:
        if args.persona:
            args.max_tokens = persona_max_tokens
        else:
            args.max_tokens = default_max_tokens
    if args.temperature is None:
        if args.persona:
            args.temperature = persona_temperature
        else:
            args.temperature = default_temperature
    return args


def handle_commit(
    args: argparse.Namespace,
    config: AppConfig,
    api_key: str,
) -> None:
    """Git 변경 사항을 수집하고 AI로 커밋 메시지를 생성해 터미널에 출력한다."""
    git_status: str = get_git_status()
    if not git_status:
        print("[INFO] 변경 사항이 없습니다. 커밋 메시지를 생성하지 않고 종료합니다.")
        return
    git_diff: str = get_git_diff()

    # --short 옵션이므로 변경된 파일 목록만 뜸
    changed_files_count: int = len(git_status.splitlines())
    diff_lines_count: int = len(git_diff.splitlines())
    print(f"[INFO] Git status 수집 완료: {changed_files_count}개 파일 변경 감지")
    print(f"[INFO] Git diff 수집 완료: {diff_lines_count}줄")

    if args.safe_mode:
        mask_result: MaskResult = mask_sensitive_info(git_diff)
        git_diff = mask_result.text
        print(f"[INFO] --safe-mode 적용: 민감정보 {mask_result.masked_count}건 마스킹 완료")

    commit_message: str = generate_commit_message(
        config=config,
        api_key=api_key,
        model=args.model,
        max_tokens=args.max_tokens,
        temperature=args.temperature,
        git_status=git_status,
        git_diff=git_diff,
        persona=args.persona,
    )

    print("[DONE] 커밋 메시지 생성 완료 (총 API 호출: 1회)\n")
    print("--- Commit Message ---")
    print(commit_message)
    print("----------------------")

    append_run_log(
        command="commit",
        summary=git_status,
        git_diff=git_diff,
        result=commit_message,
    )
    print(f"[INFO] 실행 로그 저장 완료: {LOG_DIR.name}/{LOG_PATH.name}")


def handle_pr(
    args: argparse.Namespace,
    config: AppConfig,
    api_key: str,
) -> None:
    """Git 변경 사항(또는 최근 N개 커밋)을 수집하고 AI로 PR 초안을 생성해 출력한다."""
    if args.commits is not None and args.commits < 1:
        print("[ERROR] --commits 값은 1 이상의 정수여야 합니다.", file=sys.stderr)
        sys.exit(1)

    """포인터인 HEAD가 브랜치를 바라보고 있지 않으면(checkout한 상황) 아무런 출력도 나오지 않음(빈 문자열. None 판정). 따라서 detached HEAD라는 레이블 붙임"""
    branch_name: str = get_current_branch()
    branch_label: str = branch_name
    if not branch_label:
        branch_label = "(detached HEAD)"
    print(f"[INFO] 현재 브랜치: {branch_label}")

    change_summary: str
    git_diff: str

    """커밋 개수 지정한 경우(if) or 현재 변경사항(else) """
    if args.commits is not None:
        change_summary = get_commit_range_summary(args.commits)
        git_diff = get_commit_range_diff(args.commits)
        print(f"[INFO] 최근 {args.commits}개 커밋 범위 수집 완료 (diff {len(git_diff.splitlines())}줄)")
    else:
        change_summary = get_git_status()
        if not change_summary:
            print("[INFO] 변경 사항이 없습니다. PR 초안을 생성하지 않고 종료합니다.")
            return
        git_diff = get_git_diff()
        changed_files_count: int = len(change_summary.splitlines())
        diff_lines_count: int = len(git_diff.splitlines())
        print(f"[INFO] Git status 수집 완료: {changed_files_count}개 파일 변경 감지")
        print(f"[INFO] Git diff 수집 완료: {diff_lines_count}줄")

    if args.safe_mode:
        mask_result: MaskResult = mask_sensitive_info(git_diff)
        git_diff = mask_result.text
        print(f"[INFO] --safe-mode 적용: 민감정보 {mask_result.masked_count}건 마스킹 완료")

    pr_draft: PrDraft = generate_pr_draft(
        config=config,
        api_key=api_key,
        model=args.model,
        max_tokens=args.max_tokens,
        temperature=args.temperature,
        branch_name=branch_name,
        change_summary=change_summary,
        git_diff=git_diff,
        persona=args.persona,
    )

    print("[DONE] PR 초안 생성 완료 (총 API 호출: 1회)\n")
    print("--- PR Title ---")
    print(pr_draft.title)
    print("\n--- PR Body ---")
    print(pr_draft.body)
    print("---------------")

    pr_result_text: str = f"{pr_draft.title}\n\n{pr_draft.body}"
    append_run_log(
        command="pr",
        summary=change_summary,
        git_diff=git_diff,
        result=pr_result_text,
    )
    print(f"[INFO] 실행 로그 저장 완료: {LOG_DIR.name}/{LOG_PATH.name}")


def append_run_log(
    command: str,
    summary: str,
    git_diff: str,
    result: str,
) -> None:
    """실행 타임스탬프와 함께 status/요약, diff, 최종 생성 결과를 log/history.log에 누적 기록한다."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    rotate_log_if_needed(LOG_PATH, LOG_MAX_BYTES)

    timestamp: str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    diff_body: str = git_diff
    if not diff_body:
        diff_body = "(diff 없음)"
    entry: str = (
        f"## [{timestamp}] {command}\n\n"
        f"### Status / Summary\n"
        f"```text\n{summary}\n```\n\n"
        f"### Diff\n"
        f"```diff\n{diff_body}\n```\n\n"
        f"### Result\n"
        f"```text\n{result}\n```\n\n"
        f"---\n\n"
    )
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(entry)


def rotate_log_if_needed(log_path: Path, max_bytes: int) -> None:
    """로그 파일이 max_bytes 이상이면 현재 타임스탬프를 붙인 파일명으로 박제(로테이션)한다."""
    if not log_path.exists() or log_path.stat().st_size < max_bytes:
        return

    archived_name: str = f"history_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    log_path.rename(log_path.parent / archived_name)


if __name__ == "__main__":
    main()
