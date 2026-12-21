# AI 기반 Git 커밋 / PR 자동 생성기

Git 작업 디렉토리의 변경 사항(`git status`, `git diff`)을 수집해 LLM API에 전달하고, 실무 규칙에 맞는 **커밋 메시지**와 **Pull Request(PR) 초안**을 터미널에 자동 생성해 주는 Python CLI 도구입니다.

외부 패키지(`requests` 등) 없이 **Python 표준 라이브러리만** 사용하여 가볍게 실행할 수 있습니다.

---

## 1. 프로젝트 구조

```text
.
├── README.md
├── config/
│   └── config.json            # API URL, 버전, 환경변수 이름, 기본 모델/파라미터 설정
├── docs/
│   ├── instruction.md         # 미션 요구사항 문서
│   ├── max_tokens_test.md     # max_tokens 파라미터 테스트 결과
│   └── temperature_test.md    # temperature 파라미터 테스트 결과
├── src/
│   ├── main.py                # CLI 진입점, 인자 파싱, commit/pr 흐름 제어, 실행 로그 로테이션
│   ├── git_utils.py           # Git 명령 실행(status/diff/branch/log) 및 --safe-mode 민감정보 마스킹
│   └── llm_client.py          # Anthropic Messages 호환 REST API 호출, 프롬프트 구성, 출력 후처리
└── log/                       # 실행 이력 자동 저장 (history.log, .gitignore 제외 대상)
```

---

## 2. 실행 환경 및 설치 방법

- **Python**: 3.10 이상 (3.13 기준 검증 완료)
- **Git**: 프로젝트 루트 디렉토리가 Git 저장소로 초기화되어 있고, 최소 1개 이상의 커밋(`HEAD`)이 존재해야 합니다.
- **외부 의존성**: 없음 (표준 라이브러리만 사용하므로 별도 `pip install` 불필요)

```bash
git clone <repository-url>
cd <repository-dir>
```

---

## 3. 환경변수(API Key) 설정

API Key는 코드에 하드코딩하지 않고 환경변수(`PY_GIT_WRAPPER`)로 관리합니다.

```bash
# 현재 쉘 세션에 임시 적용
export PY_GIT_WRAPPER="YOUR_API_KEY"

# zsh 영구 적용 시 (~/.zshrc에 추가 후 반영)
echo 'export PY_GIT_WRAPPER="YOUR_API_KEY"' >> ~/.zshrc
source ~/.zshrc
```

> 기본 설정(`api_url`, `anthropic_version`, `env_api_key_name`, `default_model`, `default_max_tokens`, `default_temperature`)은 `config/config.json`에서 변경할 수 있습니다.

---

## 4. 사용 방법

### 기본 명령어

```bash
# 현재 작업 디렉토리 변경 사항으로 커밋 메시지 생성
python3 src/main.py commit

# 현재 작업 디렉토리 변경 사항으로 PR 제목/본문 초안 생성
python3 src/main.py pr

# 최근 N개 커밋 범위(HEAD~N..HEAD)로 PR 초안 생성
python3 src/main.py pr --commits 3
```

### 주요 옵션 (`commit` / `pr` 공통)

| 옵션 | 설명 | 기본값 (`config/config.json`) |
| --- | --- | --- |
| `--safe-mode` | 전송 전 diff에서 API Key, 시크릿, 이메일을 마스킹 | `False` |
| `--persona` | 커밋/PR 하단에 추가할 페르소나 섹션 (`ronaldo`, `joseon`) | `None` |
| `--model` | 호출할 LLM 모델 ID (`claude-haiku-4`, `claude-sonnet-4`, `claude-opus-4-8`; 페르소나 사용 시 자동 `claude-opus-4-8`) | `claude-haiku-4` |
| `--temperature` | 생성 다양성(온도) 값 (페르소나 사용 시 자동 `1.0`) | `0.1` |
| `--max-tokens` | 최대 출력 토큰 수 (페르소나 사용 시 자동 `2048`) | `1024` |
| `-h`, `--help` | 명령어 및 옵션 도움말 출력 | - |

### 옵션 조합 예시

```bash
python3 src/main.py commit --safe-mode --temperature 0.1
python3 src/main.py pr --commits 2 --safe-mode --max-tokens 1024
```

### 페르소나 / 시연용 명령어

```bash
git reset --soft HEAD~1
python3 src/main.py commit --persona ronaldo
python3 src/main.py commit --persona joseon
```

---

## 5. 출력 예시

### 커밋 메시지 생성 (`python3 src/main.py commit --safe-mode`)

```text
[INFO] Git status 수집 완료: 1개 파일 변경 감지
[INFO] Git diff 수집 완료: 369줄
[INFO] --safe-mode 적용: 민감정보 12건 마스킹 완료
[INFO] AI API 요청 중... (model=claude-haiku-4, temperature=0.2, max_tokens=1024)
[DONE] 커밋 메시지 생성 완료 (총 API 호출: 1회)

--- Commit Message ---
feat: AI 기반 Git 커밋 메시지 자동 생성 기능 구현

- 민감정보 마스킹 기능 추가 (API Key, Secret, 이메일 등 정규식 기반 감지)
- 커밋 메시지 생성 및 검증 로직 구현 (제목 길이 제한, 본문 불릿 형식 검증)
- 서브커맨드 기반 CLI 구조로 리팩토링 (commit 커맨드 추가)
- Git 변경사항 수집 및 LLM 호출 로직 통합, 디버그 출력 제거
----------------------
[INFO] 실행 로그 저장 완료: log/history.log
```

### PR 초안 생성 (`python3 src/main.py pr --safe-mode`)

```text
[INFO] 현재 브랜치: main
[INFO] Git status 수집 완료: 4개 파일 변경 감지
[INFO] Git diff 수집 완료: 299줄
[INFO] --safe-mode 적용: 민감정보 16건 마스킹 완료
[INFO] AI API 요청 중... (model=claude-haiku-4, temperature=0.2, max_tokens=1024)
[DONE] PR 초안 생성 완료 (총 API 호출: 1회)

--- PR Title ---
refactor: Git 유틸리티와 LLM 클라이언트 모듈 분리 및 서브커맨드 구조 도입

--- PR Body ---
## Why
- 기존 main.py에 LLM API 호출, Git 명령어 실행, CLI 파싱 로직이 혼재되어 있어 유지보수성이 낮음
- 커밋 메시지 생성과 PR 초안 생성 기능을 명확히 분리해 사용성을 개선하고자 함

## What
- git_utils.py 신규 모듈: Git 상태/diff 수집 및 민감정보 마스킹 로직 분리
- llm_client.py 신규 모듈: API 호출, 프롬프트 생성 및 출력 후처리 분리
- main.py: commit / pr 서브커맨드 구조 및 --safe-mode, --commits 옵션 지원

## How to Test
- python3 src/main.py commit --safe-mode 실행 후 커밋 메시지 형식 확인
- python3 src/main.py pr --safe-mode 실행 후 Why / What / How to Test 섹션 확인
---------------
[INFO] 실행 로그 저장 완료: log/history.log
```

---

## 6. 보안 및 운영 주의사항

### 민감정보 보호 (`--safe-mode`)
- `git diff`에는 API Key, 비밀번호, 개인 이메일 등 민감정보가 포함될 수 있습니다.
- `--safe-mode` 옵션을 사용하면 외부 API 전송 전 아래 패턴을 자동으로 마스킹합니다.
  - `sk-...` 형태 API Key → `[REDACTED_KEY]`
  - `API_KEY`, `SECRET`, `TOKEN`, `PASSWORD` 할당 값 → `[REDACTED_SECRET]`
  - 이메일 주소 → `[REDACTED_EMAIL]`
- 정규식 마스킹이 모든 비밀값을 100% 보장하지는 않으므로, 민감한 설정 파일은 `.gitignore`로 관리하는 것을 권장합니다.

### 비용 및 요청 횟수 관리
- `commit`, `pr` 명령은 불필요한 API 과금을 막기 위해 **실행당 정확히 1회만 호출**합니다.
- 커밋 제목(최대 72자) 및 PR 제목(최대 80자) 초과 시 자동 재시도 대신 후처리 절단과 `[WARN]` 로그를 출력합니다.
- 생성된 문구는 초안이므로 사용자가 검토 후 직접 `git commit` 또는 PR 작성에 적용합니다.

### 실행 로그 (`log/history.log`)
- 매 실행 시 타임스탬프와 함께 `Status / Summary`, `Diff`, `Result`가 `log/history.log`에 누적 저장됩니다.
- `history.log` 크기가 100KB를 넘으면 `history_YYYYMMDD_HHMMSS.log`로 자동 로테이션됩니다. (`log/` 디렉토리는 `.gitignore`에 포함되어 있습니다.)

---

## 7. 트러블슈팅

### macOS에서 `SSL: CERTIFICATE_VERIFY_FAILED` 오류 발생 시

- **증상**: `python3 src/main.py` 실행 시 `[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate` 오류 발생
- **원인**: python.org 공식 인스톨러로 macOS에 Python을 설치한 경우, 기본 루트 SSL 인증서(`cert.pem`)가 설치되어 있지 않아 HTTPS 요청 검증에 실패함
- **해결**: 아래 명령어로 Python 루트 인증서를 설치 (설치된 Python 버전에 맞게 경로 조정)

```bash
"/Applications/Python 3.13/Install Certificates.command"
```
