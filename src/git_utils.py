from dataclasses import dataclass
import re
import subprocess
import sys


@dataclass(frozen=True)
class MaskRule:
    """민감정보 마스킹에 사용할 정규식 패턴과 치환 문자열."""

    pattern: re.Pattern[str]
    replacement: str


@dataclass(frozen=True)
class MaskResult:
    """민감정보 마스킹 결과 텍스트와 치환 건수."""

    text: str
    masked_count: int


SENSITIVE_RULES: list[MaskRule] = [
    # API Key 형태 (예: sk-..., sk-ant-...)
    MaskRule(
        pattern=re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
        replacement="[REDACTED_KEY]",
    ),
    # 환경변수/설정 파일의 민감값 할당 (API_KEY=..., SECRET=..., TOKEN=..., PASSWORD=...)
    MaskRule(
        pattern=re.compile(
            r"(?i)(\b[A-Z0-9_]*(?:API_KEY|SECRET|TOKEN|PASSWORD)[A-Z0-9_]*\s*[:=]\s*['\"]?)([^\s'\",;]+)(['\"]?)"
        ),
        replacement=r"\1[REDACTED_SECRET]\3",
    ),
    # 이메일 주소
    MaskRule(
        pattern=re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"),
        replacement="[REDACTED_EMAIL]",
    ),
]


def get_current_branch() -> str:
    """현재 체크아웃된 Git 브랜치 이름을 반환한다."""
    return run_git_command(["branch", "--show-current"]).strip()


def get_git_status() -> str:
    """현재 작업 디렉토리의 git status(--short) 결과를 반환한다."""
    return run_git_command(["status", "--short"]).strip()


def get_git_diff() -> str:
    """현재 작업 디렉토리의 git diff(HEAD) 결과를 반환한다."""
    return run_git_command(["diff", "HEAD"]).strip()


def get_commit_range_summary(commits: int) -> str:
    """최근 N개 커밋의 요약 목록(git log --oneline)을 반환한다."""
    return run_git_command(["log", "-n", str(commits), "--oneline"]).strip()


def get_commit_range_diff(commits: int) -> str:
    """최근 N개 커밋 범위(HEAD~N..HEAD)의 git diff 결과를 반환한다."""
    return run_git_command(["diff", f"HEAD~{commits}..HEAD"]).strip()


def mask_sensitive_info(text: str) -> MaskResult:
    """외부 API 전송 전 텍스트에서 API Key·시크릿·이메일을 마스킹하고 결과를 반환한다."""
    masked_text: str = text
    total_masked: int = 0
    for rule in SENSITIVE_RULES:
        new_text: str
        count: int
        new_text, count = rule.pattern.subn(rule.replacement, masked_text)
        masked_text = new_text
        total_masked += count
    return MaskResult(text=masked_text, masked_count=total_masked)


def run_git_command(git_args: list[str]) -> str:
    """git 서브프로세스를 실행해 표준 출력을 반환하며, 실패 시 에러 출력 후 종료한다."""
    try:
        result: subprocess.CompletedProcess[str] = subprocess.run(
            ["git"] + git_args,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        print(
            "[ERROR] git 명령어를 찾을 수 없습니다. Git이 설치되어 있는지 확인하세요.",
            file=sys.stderr,
        )
        sys.exit(1)

    if result.returncode != 0:
        err_msg: str = result.stderr.strip()
        if not err_msg:
            err_msg = result.stdout.strip()
        print(
            f"[ERROR] git {' '.join(git_args)} 실행 실패: {err_msg}",
            file=sys.stderr,
        )
        sys.exit(1)

    return result.stdout
