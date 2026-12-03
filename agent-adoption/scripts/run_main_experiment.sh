#!/usr/bin/env bash
# 6주차 본실험: 평가셋 19개 × 수정 전후 × 30회 (저가 모델 claude-haiku-5-5).
#
#   1. 검색 결과 고정 (arena, SerpApi + 경쟁 페이지 수집) — 이미 고정한 질의는 다시 검색하지 않음
#   2. 개선 사본 (improve) — 사본이 이미 있으면 건너뜀 (동결한 사본을 지키기 위해)
#   3. 전후 측정 (compare: 인지 정확도 + 채택률, McNemar) — comparison.json이 있으면 건너뜀
#
# 사용법 (어디서 실행해도 됨, Claude Code 샌드박스 밖 본인 터미널에서):
#   scripts/run_main_experiment.sh            # 처음부터, 끊겼으면 남은 페이지만 이어서
#   TRIALS=3 scripts/run_main_experiment.sh   # 시험 삼아 적은 횟수로 (결과 파일이 생기니 본실험 전 지울 것)
#   BACKEND=api scripts/run_main_experiment.sh   # API 키로 실행 (기본: max = Claude Code 로그인)
#
# 다른 목록(평가셋 확장 등)은 환경변수로 경로를 바꿔 같은 절차로 돌린다 (상대 경로는 agent-adoption/ 기준):
#   EVAL_SET=eval/eval_set_ext.csv SNAPSHOTS=data/eval_ext TRUTH=eval/truth_ext \
#     QUERIES=eval/queries_ext ARENAS=data/arenas_ext RUNS=data/runs_ext scripts/run_main_experiment.sh
#
# 필요: agent-adoption/.env의 SERPAPI_API_KEY, Claude Code 로그인(max), 렌더링용 브라우저.
# 구독 사용 한도에 걸리면 그 페이지는 실패로 남는다: 한도가 풀린 뒤 다시 실행하면 이어서 한다.
# 로그: data/runs/main_<시각>.log

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
abs() { case "$1" in /*) printf '%s' "$1" ;; *) printf '%s' "$ROOT/$1" ;; esac; }
EVAL_SET="$(abs "${EVAL_SET:-eval/eval_set.csv}")"
SNAPSHOTS="$(abs "${SNAPSHOTS:-data/eval}")"
TRUTH="$(abs "${TRUTH:-eval/truth}")"
QUERIES="$(abs "${QUERIES:-eval/queries}")"
ARENAS="$(abs "${ARENAS:-data/arenas}")"
RUNS="$(abs "${RUNS:-data/runs}")"
BACKEND="${BACKEND:-max}"
TRIALS="${TRIALS:-30}"
export AGENT_ADOPTION_BROWSER="${AGENT_ADOPTION_BROWSER:-chromium}"  # 리드 Mac: 관리형 Chrome 대신

mkdir -p "$RUNS"
LOG="$RUNS/main_$(date +%Y%m%dT%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1

cli() { uv run --directory "$ROOT" agent-adoption "$@"; }

# comparison.json의 전후 측정에 실패한 시행(errors)이 하나도 없으면 참
complete() {
  uv run --directory "$ROOT" python - "$1" <<'EOF'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
sets = [data["before"], data["after"]]
measured = [m for s in sets for m in [s.get("accuracy"), *(s.get("adoption") or [])] if m]
sys.exit(1 if any(m.get("errors") for m in measured) else 0)
EOF
}

# 평가셋 URL마다 최신 스냅샷 폴더 (코스알엑스처럼 평가셋에서 뺀 페이지는 제외)
PAGES=()
while IFS= read -r line; do PAGES+=("$line"); done < <(uv run --directory "$ROOT" python - "$EVAL_SET" "$SNAPSHOTS" <<'EOF'
import csv, sys
from pathlib import Path
from agent_adoption.store import find_snapshot_dirs
from agent_adoption.urls import snapshot_key
eval_set, root = sys.argv[1], Path(sys.argv[2])
with open(eval_set, encoding="utf-8-sig") as file:
    for row in csv.DictReader(file):
        found = find_snapshot_dirs(root / snapshot_key(row["URL"]))
        print(found[0] if found else f"MISSING {row['URL']}")
EOF
)

if grep -q "^MISSING" <(printf '%s\n' "${PAGES[@]}"); then
  printf '%s\n' "${PAGES[@]}" | grep "^MISSING" >&2
  echo "수집본이 없는 페이지가 있습니다. 먼저 collect로 수집하세요." >&2
  exit 2
fi
echo "본실험 시작 $(date '+%F %T') · 페이지 ${#PAGES[@]}개 · 반복 ${TRIALS}회 · backend=$BACKEND"
printf '  %s\n' "${PAGES[@]}"

failed=()

echo; echo "=== 1. 검색 결과 고정 ==="
cli arena "${PAGES[@]}" --queries "$QUERIES" --arenas "$ARENAS" || failed+=("검색 결과 고정")

echo; echo "=== 2. 개선 사본 ==="
todo=()
for page in "${PAGES[@]}"; do
  [[ -f "$page/improved/all/improvement.json" ]] || todo+=("$page")
done
if (( ${#todo[@]} )); then
  cli improve "${todo[@]}" --truth "$TRUTH" --backend "$BACKEND" || failed+=("개선 사본")
else
  echo "모든 페이지에 사본이 있습니다."
fi

echo; echo "=== 3. 전후 측정 (페이지별, ${TRIALS}회) ==="
for page in "${PAGES[@]}"; do
  if [[ -f "$page/comparison.json" ]]; then
    echo "건너뜀 (측정 완료): $page"
    continue
  fi
  echo "--- $(date '+%T') $page"
  cli compare "$page" --truth "$TRUTH" --arenas "$ARENAS" --queries "$QUERIES" \
    --backend "$BACKEND" --trials "$TRIALS" --adoption-trials "$TRIALS" || failed+=("측정 $page")
  # 시행 중 하나라도 실패(한도·네트워크)했으면 결과를 옆으로 치워, 다음 실행에서 이 페이지를 다시 잰다
  if [[ -f "$page/comparison.json" ]] && ! complete "$page/comparison.json"; then
    mv "$page/comparison.json" "$page/comparison.incomplete-$(date +%Y%m%dT%H%M%S).json"
    echo "  시행 일부 실패: 결과를 치우고 다음 실행에서 다시 잼"
    failed+=("측정 일부 실패 $page")
  fi
done

echo
echo "끝 $(date '+%F %T') · 로그 $LOG"
if (( ${#failed[@]} )); then
  printf '실패: %s\n' "${failed[@]}"
  echo "(한도·네트워크 문제면 잠시 뒤 다시 실행: 끝난 페이지는 건너뜀)"
  exit 1
fi
echo "완료: ${#PAGES[@]}개 페이지 전후 측정"
