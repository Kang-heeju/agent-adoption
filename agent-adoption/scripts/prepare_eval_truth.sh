#!/usr/bin/env bash
# 평가셋 정답 준비: 수집 → 정답 추출 → 정답 검수 시트.
#
# 사용법 (어디서 실행해도 됨):
#   scripts/prepare_eval_truth.sh                  # 수집부터
#   scripts/prepare_eval_truth.sh --skip-collect   # 이미 수집한 스냅샷으로 정답 추출만
#   BACKEND=api scripts/prepare_eval_truth.sh      # API 키로 실행 (기본: max = Claude Code 로그인)
#
# 정답이 이미 있는 페이지는 다시 추출하지 않는다(검수한 정답을 지키기 위해).
# 한 단계에서 일부 페이지가 실패해도 다음 단계는 진행하고, 끝에 실패 단계를 알린다.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EVAL_SET="$ROOT/eval/eval_set.csv"
SNAPSHOTS="$ROOT/data/eval"
TRUTH="$ROOT/eval/truth"
SHEET="$ROOT/eval/review_sheet.csv"
BACKEND="${BACKEND:-max}"

skip_collect=false
for arg in "$@"; do
  case "$arg" in
    --skip-collect) skip_collect=true ;;
    *) echo "알 수 없는 옵션: $arg" >&2; exit 2 ;;
  esac
done

if [[ ! -f "$EVAL_SET" ]]; then
  echo "평가셋 목록이 없습니다: $EVAL_SET" >&2
  exit 2
fi

failed=()
run() {
  local step="$1"
  shift
  echo
  echo "=== $step ==="
  if ! uv run --directory "$ROOT" agent-adoption "$@"; then
    failed+=("$step")
  fi
}

if [[ "$skip_collect" == false ]]; then
  run "수집" collect --urls-file "$EVAL_SET" --out "$SNAPSHOTS"
fi
run "정답 추출" truth "$SNAPSHOTS" --truth "$TRUTH" --backend "$BACKEND"
run "검수 시트" export-review --truth "$TRUTH" --urls-file "$EVAL_SET" --out "$SHEET"

echo
if (( ${#failed[@]} )); then
  echo "일부 실패: ${failed[*]} (위 로그 확인 후 다시 실행하면 남은 페이지만 처리)"
  exit 1
fi
echo "완료: 검수 시트 $SHEET"
