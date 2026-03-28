#!/bin/bash
set -euo pipefail

export PYTHONDONTWRITEBYTECODE=1

PROJECT_DIR="${1:-$PWD}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
OPTIONS_PROMPT_FILE="$ROOT_DIR/workflows/shared/intent-prompt.txt"
ANALYSIS_PROMPT_FILE="$ROOT_DIR/workflows/shared/intent-analysis-prompt.txt"
ENV_LOADER="$ROOT_DIR/workflows/shared/load-env.sh"
RALPH_DIR="$PROJECT_DIR/.ralph"

# shellcheck disable=SC1090
source "$ENV_LOADER"
load_ralph_project_env "$PROJECT_DIR"

"$ROOT_DIR/ralph-bootstrap.sh" "$PROJECT_DIR"

PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.env_inventory "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.requirements_inventory "$PROJECT_DIR" >/dev/null

echo ""
echo "  Reading your PRD..."
echo ""

OPTIONS_PROMPT="$(cat "$OPTIONS_PROMPT_FILE")"

cd "$PROJECT_DIR"
echo "  Analyzing PRD with ${RALPH_INIT_MODEL} (this may take a few minutes)..."
claude --dangerously-skip-permissions --permission-mode acceptEdits --model "$RALPH_INIT_MODEL" -p "$OPTIONS_PROMPT" > /dev/null 2>&1

# Display options
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  Your spec is the floor. When Ralph finds a way to go"
echo "  further, what should it chase?"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "  From your PRD, it looks like you care most about:"
echo ""
grep "^[0-9]\." "$RALPH_DIR/intent.md" 2>/dev/null | head -4 | sed 's/^/  /'
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""

# User picks a number or types their own statement
read -p "  Pick one, or say it in your own words: " INPUT
INPUT="${INPUT:-1}"

if [[ "$INPUT" =~ ^[1-4]$ ]]; then
  STATEMENT=$(grep "^${INPUT}\." "$RALPH_DIR/intent.md" 2>/dev/null | sed "s/^${INPUT}\. //" | head -1)
  if [[ -z "$STATEMENT" ]]; then
    echo "  Option not found. Using option 1."
    STATEMENT=$(grep "^1\." "$RALPH_DIR/intent.md" 2>/dev/null | sed 's/^1\. //' | head -1)
  fi
else
  STATEMENT="$INPUT"
fi

echo ""
echo "  Building toward: $STATEMENT"
echo ""

# Write confirmed statement
python3 -c "
import re, sys
statement = sys.argv[1]
path = sys.argv[2]
with open(path, 'r') as f:
    text = f.read()
text = re.sub(r'## Building Toward Options.*', '', text, flags=re.DOTALL)
text = text.rstrip() + '\n\n## Building Toward\n\n### Statement\n' + statement + '\n'
with open(path, 'w') as f:
    f.write(text)
" "$STATEMENT" "$RALPH_DIR/intent.md"

# Generate Analysis + Open Questions silently
ANALYSIS_PROMPT="$(cat "$ANALYSIS_PROMPT_FILE")"
echo "  Generating analysis with ${RALPH_INIT_MODEL} (this may take a few minutes)..."
claude --dangerously-skip-permissions --permission-mode acceptEdits --model "$RALPH_INIT_MODEL" -p "$ANALYSIS_PROMPT" > /dev/null 2>&1

# Mark confirmed
sed -i '' 's/Confirmed: false/Confirmed: true/' "$RALPH_DIR/intent.md" 2>/dev/null
if ! grep -q "Confirmed:" "$RALPH_DIR/intent.md" 2>/dev/null; then
  echo "- Confirmed: true" >> "$RALPH_DIR/intent.md"
fi

echo "  Planning from your PRD..."
echo ""
"$SCRIPT_DIR/init-plan.sh" "$PROJECT_DIR"
