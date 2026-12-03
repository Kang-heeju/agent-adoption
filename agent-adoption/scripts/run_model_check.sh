#!/usr/bin/env bash
# 다른 모델로 본실험을 되풀이한다 (모델 간 일반화 확인).
# 본실험과 같은 수집본·고정한 검색 결과·개선 사본을 쓰고 답변·쇼핑 에이전트 모델만 바꾼다.
# 결과는 <스냅샷>/comparison.<TAG>.json 에 따로 저장해 본실험의 comparison.json을 건드리지 않는다.
#
# 사용법 (어디서 실행해도 됨):
#   MODEL=openai/gpt-6-luna TAG=gpt-luna scripts/run_model_check.sh          # OpenRouter (기본)
#   MODEL=claude-sonnet-5-5 TAG=mid BACKEND=max scripts/run_model_check.sh   # Claude Code 로그인
#   PAGES="4 19" TRIALS=3 MODEL=... TAG=... scripts/run_model_check.sh       # 일부 페이지, 시행 수
#
# 시행은 기본 10회다: 본실험에서 같은 문항의 30회 시행은 94%가 전부 맞거나 전부 틀려서
# (scripts/reanalyze_stats.py), 시행을 늘리는 것보다 모델·페이지를 늘리는 쪽이 정보가 많다.
# 끊겼으면 다시 실행: 끝난 페이지는 건너뛰고, 실패한 시행이 섞인 결과는 치우고 다시 잰다.
# 끝나면: uv run python scripts/reanalyze_stats.py --file comparison.<TAG>.json --out eval/stats_<TAG>.csv
# 로그: data/runs/model_<TAG>_<시각>.log

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EVAL_SET="${EVAL_SET:-$ROOT/eval/eval_set.csv}"
SNAPSHOTS="${SNAPSHOTS:-$ROOT/data/eval}"
TRUTH="${TRUTH:-$ROOT/eval/truth}"
QUERIES="${QUERIES:-$ROOT/eval/queries}"
ARENAS="${ARENAS:-$ROOT/data/arenas}"
BACKEND="${BACKEND:-openrouter}"
TRIALS="${TRIALS:-10}"
PAGES="${PAGES:-}"
: "${MODEL:?MODEL을 정하세요 (예: MODEL=openai/gpt-6-luna)}"
: "${TAG:?TAG를 정하세요: 결과 파일 이름 comparison.<TAG>.json 에 들어갑니다 (예: TAG=gpt-luna)}"
FILE="comparison.$TAG.json"

cli() { uv run --directory "$ROOT" agent-adoption "$@"; }

# 결과 파일에 실패한 시행이 없고 짝이 하나라도 있으면 참
complete() {
  uv run --directory "$ROOT" python - "$1" <<'EOF'
import json, sys
from pathlib import Path
data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
sets = [data["before"], data["after"]]
measured = [m for s in sets for m in [s.get("accuracy"), *(s.get("adoption") or [])] if m]
ok = not any(m.get("errors") for m in measured) and any(t["pairs"] for t in data["tests"])
sys.exit(0 if ok else 1)
EOF
}

# "번호<TAB>스냅샷 폴더": 본실험이 끝난(comparison.json이 있는) 최신 스냅샷
LINES=()
while IFS= read -r line; do LINES+=("$line"); done < <(uv run --directory "$ROOT" python - "$EVAL_SET" "$SNAPSHOTS" <<'EOF'
import csv, sys
from pathlib import Path
from agent_adoption.urls import snapshot_key
eval_set, root = sys.argv[1], Path(sys.argv[2])
with open(eval_set, encoding="utf-8-sig") as file:
    for row in csv.DictReader(file):
        found = sorted((root / snapshot_key(row["URL"])).glob("*/comparison.json"))
        print(f"{row['번호']}\t{found[-1].parent if found else 'MISSING'}")
EOF
)

mkdir -p "$ROOT/data/runs"
LOG="$ROOT/data/runs/model_${TAG}_$(date +%Y%m%dT%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1
echo "모델 확인 시작 $(date '+%F %T') · model=$MODEL · backend=$BACKEND · ${TRIALS}회 · $FILE"
failed=() done_count=0

for line in "${LINES[@]}"; do
  number="${line%%$'\t'*}" page="${line#*$'\t'}"
  [[ -n "$PAGES" && " $PAGES " != *" $number "* ]] && continue
  if [[ "$page" == MISSING ]]; then
    failed+=("$number (본실험 결과 없음)")
    continue
  fi
  if [[ -f "$page/$FILE" ]]; then
    if complete "$page/$FILE"; then
      echo "건너뜀 (측정 완료): $number $page"
      done_count=$((done_count + 1))
      continue
    fi
    aside="$page/${FILE%.json}.incomplete-$(date +%Y%m%dT%H%M%S).json"
    mv "$page/$FILE" "$aside"
    echo "실패한 시행이 섞인 결과를 치우고 다시 잼: $aside"
  fi
  echo "--- $(date '+%T') $number $page"
  if cli compare "$page" --truth "$TRUTH" --arenas "$ARENAS" --queries "$QUERIES" \
    --backend "$BACKEND" --trials "$TRIALS" --adoption-trials "$TRIALS" \
    --model "$MODEL" --save-as "$FILE" && complete "$page/$FILE"; then
    done_count=$((done_count + 1))
  else
    failed+=("$number $page")
  fi
done

echo
echo "끝 $(date '+%F %T') · 완료 ${done_count}개 · 로그 $LOG"
if (( ${#failed[@]} )); then
  printf '실패: %s\n' "${failed[@]}"
  echo "(한도·네트워크 문제면 잠시 뒤 다시 실행: 끝난 것은 건너뛰고 실패가 섞인 결과는 다시 잼)"
  exit 1
fi
