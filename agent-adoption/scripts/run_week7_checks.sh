#!/usr/bin/env bash
# 7주차 확인 실험. 본실험(run_main_experiment.sh)을 돌린 PC에서 실행한다:
# 같은 수집본·고정한 검색 결과·개선 사본(data/eval, data/arenas)이 있어야 같은 조건이 된다.
#
#   1. 중급 모델 확인: 5개 페이지 × 수정 전후 × 30회 (claude-sonnet-5-5)
#      → <스냅샷>/comparison.mid.json (본실험의 comparison.json은 그대로 둔다)
#   2. 수정 유형별 효과: 평가셋 전체, 수정을 하나씩만 적용해 인지 정확도로 (저가 모델)
#      → <스냅샷>/effects.json
#   3. 표 정리: scripts/export_main_results.py → eval/main_results.csv (본실험 수치),
#      scripts/summarize_experiment.py → 표 출력 + eval/model_check.csv (모델 비교)
#
# 사용법 (어디서 실행해도 됨, Claude Code 샌드박스 밖 본인 터미널에서):
#   scripts/run_week7_checks.sh                    # 끊겼으면 남은 것만 이어서 (실패한 시행이
#                                                  # 섞인 결과는 치우고 다시 잼)
#   MID_PAGES="4 21" scripts/run_week7_checks.sh   # 중급 모델로 잴 페이지(평가셋 번호)
#   MID_TRIALS=10 scripts/run_week7_checks.sh      # 중급 모델 반복 횟수 (기본 30)
#   SKIP_EFFECTS=1 scripts/run_week7_checks.sh     # 중급 모델만
#   BACKEND=api scripts/run_week7_checks.sh        # API 키로 실행 (기본: max = Claude Code 로그인)
#
# 중급 모델 5개는 본실험 결과에서 서로 다른 경우를 고른 것이다(측정 규칙을 고치는 데 쓰지 않는다):
#   19 라운드랩 · 21 이랜드몰 · 29 알라딘: 채택률에 천장이 없어 수정 효과가 채택률에서도 보인 페이지
#   4 무신사: 인지 정확도는 올랐는데 채택률이 내려간 페이지 (80% → 73%)
#   25 LG전자: 페이지를 못 읽는데도(인지 정확도 0%) 검색 제목만으로 100% 추천된 페이지
# 비용: 중급 모델은 저가 모델의 20배 단가($2/$10 대 $0.10/$0.50, 100만 토큰당)라 5개 × 30회가
# API 환산 약 $27이다(본실험 19개 $5.18 기준). Max 구독이면 청구는 없지만 사용 한도에 걸릴 수 있다:
# 걸리면 그 페이지는 실패로 남고, 한도가 풀린 뒤 다시 실행하면 이어서 한다.
# 로그: data/runs/week7_<시각>.log

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EVAL_SET="$ROOT/eval/eval_set.csv"
SNAPSHOTS="$ROOT/data/eval"
TRUTH="$ROOT/eval/truth"
QUERIES="$ROOT/eval/queries"
ARENAS="$ROOT/data/arenas"
BACKEND="${BACKEND:-max}"
MID_MODEL="${MID_MODEL:-claude-sonnet-5-5}"
MID_PAGES="${MID_PAGES:-4 19 21 25 29}"
MID_TRIALS="${MID_TRIALS:-30}"
EFFECT_TRIALS="${EFFECT_TRIALS:-10}"
MID_FILE="comparison.mid.json"

cli() { uv run --directory "$ROOT" agent-adoption "$@"; }

# 결과 파일에 실패하거나 빠진 시행이 없으면 참. 파일이 있다는 것만으로는 측정 완료가 아니다:
# compare와 effects는 모델 호출이 실패해도(한도, 네트워크) 남은 것으로 결과 파일을 쓴다.
complete() {
  uv run --directory "$ROOT" python - "$1" "$TRUTH" <<'EOF'
import json, sys
from pathlib import Path
from agent_adoption.store import truth_path
data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if "effects" in data:  # effects.json: 적용된 수정마다 정답 항목 × 반복 횟수만큼 짝이 있어야 한다
    truth = json.loads(truth_path(Path(sys.argv[2]), data["url"]).read_text(encoding="utf-8"))
    expected = len(truth["facts"]) * data["trials"]
    tests = [effect["accuracy"] for effect in data["effects"] if effect["applied"]]
    ok = all(test and test["pairs"] == expected for test in tests)
else:  # comparison*.json: 전후 측정에 실패한 시행(errors)이 없고 짝이 하나라도 있어야 한다
    sets = [data["before"], data["after"]]
    measured = [m for s in sets for m in [s.get("accuracy"), *(s.get("adoption") or [])] if m]
    ok = not any(m.get("errors") for m in measured) and any(t["pairs"] for t in data["tests"])
sys.exit(0 if ok else 1)
EOF
}

# 끝난 결과면 참(건너뜀). 실패가 섞인 결과는 *.incomplete-<시각>.json으로 치워 다시 재게 한다.
finished() {
  [[ -f "$1" ]] || return 1
  if complete "$1"; then
    echo "건너뜀 (측정 완료): $(dirname "$1")"
    return 0
  fi
  local aside
  aside="${1%.json}.incomplete-$(date +%Y%m%dT%H%M%S).json"
  mv "$1" "$aside"
  echo "실패한 시행이 섞인 결과를 치우고 다시 잼: $aside"
  return 1
}

# "번호<TAB>스냅샷 폴더" (평가셋 URL마다 최신 스냅샷. 없으면 폴더 자리에 MISSING)
LINES=()
while IFS= read -r line; do LINES+=("$line"); done < <(uv run --directory "$ROOT" python - "$EVAL_SET" "$SNAPSHOTS" <<'EOF'
import csv, sys
from pathlib import Path
from agent_adoption.store import find_snapshot_dirs
from agent_adoption.urls import snapshot_key
eval_set, root = sys.argv[1], Path(sys.argv[2])
with open(eval_set, encoding="utf-8-sig") as file:
    for row in csv.DictReader(file):
        found = find_snapshot_dirs(root / snapshot_key(row["URL"]))
        print(f"{row['번호']}\t{found[0] if found else 'MISSING'}")
EOF
)

# 본실험이 끝난 페이지만 대상이다: 개선 사본과 comparison.json이 있어야 한다
PAGES=() MID=() missing=()
for line in "${LINES[@]}"; do
  number="${line%%$'\t'*}" page="${line#*$'\t'}"
  if [[ ! -f "$page/improved/all/improvement.json" || ! -f "$page/comparison.json" ]]; then
    missing+=("$number ($page)")
    continue
  fi
  PAGES+=("$page")
  [[ " $MID_PAGES " == *" $number "* ]] && MID+=("$page")
done

if (( ${#missing[@]} )); then
  echo "본실험 결과(개선 사본, comparison.json)가 없는 페이지가 있습니다:" >&2
  printf '  %s\n' "${missing[@]}" >&2
  echo "이 스크립트는 본실험을 돌린 PC에서 실행하세요 (data/eval, data/arenas 필요)." >&2
  exit 2
fi

mkdir -p "$ROOT/data/runs"
LOG="$ROOT/data/runs/week7_$(date +%Y%m%dT%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1
echo "7주차 확인 시작 $(date '+%F %T') · backend=$BACKEND"
failed=()

echo; echo "=== 1. 중급 모델 확인 ($MID_MODEL, ${#MID[@]}개 페이지, ${MID_TRIALS}회) ==="
for page in "${MID[@]}"; do
  finished "$page/$MID_FILE" && continue
  echo "--- $(date '+%T') $page"
  if ! { cli compare "$page" --truth "$TRUTH" --arenas "$ARENAS" --queries "$QUERIES" \
    --backend "$BACKEND" --trials "$MID_TRIALS" --adoption-trials "$MID_TRIALS" \
    --model "$MID_MODEL" --save-as "$MID_FILE" && complete "$page/$MID_FILE"; }; then
    failed+=("중급 모델 $page")
  fi
done

if [[ -z "${SKIP_EFFECTS:-}" ]]; then
  echo; echo "=== 2. 수정 유형별 효과 (${#PAGES[@]}개 페이지, ${EFFECT_TRIALS}회) ==="
  for page in "${PAGES[@]}"; do
    finished "$page/effects.json" && continue
    echo "--- $(date '+%T') $page"
    if ! { cli effects "$page" --truth "$TRUTH" --backend "$BACKEND" --trials "$EFFECT_TRIALS" \
      && complete "$page/effects.json"; }; then
      failed+=("수정 유형별 효과 $page")
    fi
  done
fi

echo; echo "=== 3. 표 정리 ==="
uv run --directory "$ROOT" python "$ROOT/scripts/export_main_results.py" || failed+=("본실험 CSV")
uv run --directory "$ROOT" python "$ROOT/scripts/summarize_experiment.py" \
  --csv "$ROOT/eval/model_check.csv" || failed+=("표 정리")

echo
echo "끝 $(date '+%F %T') · 로그 $LOG"
if (( ${#failed[@]} )); then
  printf '실패: %s\n' "${failed[@]}"
  echo "(한도·네트워크 문제면 잠시 뒤 다시 실행: 끝난 것은 건너뛰고 실패가 섞인 결과는 다시 잼)"
  exit 1
fi
echo "완료: 표는 위 출력, 수치는 eval/main_results.csv와 eval/model_check.csv"
