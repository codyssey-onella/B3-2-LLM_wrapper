woo@MacBook-Air-4 result % python3 main.py commit --max-tokens=300 --persona ronaldo 
[INFO] Git status 수집 완료: 6개 파일 변경 감지
[INFO] Git diff 수집 완료: 330줄
[INFO] AI API 요청 중... (model=claude-haiku-4, temperature=0.2, max_tokens=300)
[DONE] 커밋 메시지 생성 완료 (총 API 호출: 1회)

--- Commit Message ---
feat: 페르소나 시스템 도입으로 커밋/PR 생성 확장성 강화

- `ronaldoize` 불린 옵션을 `persona` 문자열 옵션으로 리팩토링하여 다중 페르소나 지원 (ronaldo, joseon)
- `PersonaSpec` 데이터클래스와 `PERSONA_SPECS` 딕셔너리로 페르소나별 섹션 제목/지침/사용자 접미사 중앙화
- 설정 파일의 `ronaldoize_max_tokens`를 `persona_max_tokens`로 명명 변경하고 페르소나 사용 시 자동 적용
- README에 페르소나 옵션 설명 및 시연 명령어 추가, 기존 `--ronaldoize` 옵션은 `--persona ronaldo`의 단축 별칭으로 유지

## 날두의 한마디

[Web발신]
너는이페르소나시스템을존중해야