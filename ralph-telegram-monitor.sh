#!/bin/bash
# Ralph Telegram monitor — every 5 min, sends detailed analysis
BOT_TOKEN="8611477198:AAHbi33f0tEfu5AfqEJEbZ0F0zxKnGi2d7Q"
CHAT_ID="-5273263976"
PROJECT_DIR="/Users/shlee/asterisk"
PROGRESS_FILE="$PROJECT_DIR/progress.txt"
RALPH_DIR="$PROJECT_DIR/.ralph"
INIT_START="$(date -Iseconds)"

send_telegram() {
  curl -s "https://api.telegram.org/bot${BOT_TOKEN}/sendMessage" \
    -d chat_id="$CHAT_ID" \
    -d text="$1" \
    -d parse_mode="Markdown" > /dev/null 2>&1
}

LAST_PASS_FILE="/tmp/ralph-telegram-last-pass-asterisk"
LAST_PASS=0
if [ -f "$LAST_PASS_FILE" ]; then
  LAST_PASS=$(cat "$LAST_PASS_FILE" 2>/dev/null || echo 0)
fi

send_telegram "[Opus] asterisk progress monitor started"

while true; do
  sleep 300

  [ ! -f "$PROGRESS_FILE" ] && continue

  REPORT=$(python3 - "$PROGRESS_FILE" "$RALPH_DIR" "$INIT_START" "$LAST_PASS" <<'PYEOF'
import re, sys, os
from datetime import datetime, timezone, timedelta
from pathlib import Path

progress_file = sys.argv[1]
ralph_dir = sys.argv[2]
init_start_str = sys.argv[3]
last_pass = int(sys.argv[4])

lines = Path(progress_file).read_text().splitlines()

# Parse init start
init_start = datetime.fromisoformat(init_start_str)
now = datetime.now().astimezone()
total_elapsed = now - init_start
total_min = total_elapsed.total_seconds() / 60

# Parse loop_end events
iterations = []
for line in lines:
    m = re.search(r"(\S+) loop_end iteration=(\d+) pass=(\d+) total_passes=(\d+) duration_seconds=([\d.]+) result=(\S+) story=(.*)", line)
    if m:
        iterations.append({
            "time": m.group(1),
            "iter": int(m.group(2)),
            "pass": int(m.group(3)),
            "duration": float(m.group(5)),
            "result": m.group(6),
            "story": m.group(7).strip(),
        })

max_pass = max((i["pass"] for i in iterations), default=0)

# No new passes — skip
if max_pass <= last_pass:
    print(f"NO_UPDATE<SEP>{max_pass}")
    sys.exit(0)

# Read current state files
def read_file(name):
    p = Path(ralph_dir) / name
    return p.read_text() if p.exists() else ""

run_state = read_file("run-state.md")
evaluator = read_file("evaluator.md")
plan = read_file("plan.md")
graph = read_file("graph.md")
intent = read_file("intent.md")

# Parse run-state
def rs_val(label, text=run_state):
    m = re.search(rf"- {re.escape(label)}:\s*(.*)", text)
    return m.group(1).strip().strip("`") if m else ""

current_story = rs_val("Selected story")
current_iter = rs_val("Iteration")
current_track = rs_val("Track")
contract = rs_val("Contract utility")
pressure = rs_val("Opportunity pressure")
divergence = rs_val("Divergence threshold")
remaining = rs_val("Remaining graph value")
stable_loops = rs_val("Stable loops")
baseline_satisfied = rs_val("Baseline floor satisfied")
spec_complete = rs_val("Original spec complete")
done_val = rs_val("Done")
top_opp = rs_val("Top opportunity", evaluator)

# Count stories
commitment_done = len(re.findall(r"- \[x\].*story:", plan, re.IGNORECASE))
commitment_total = len(re.findall(r"- \[[ x]\].*story:", plan, re.IGNORECASE))
explore_done = len(re.findall(r"- \[x\].*explore:", plan, re.IGNORECASE))
explore_total = len(re.findall(r"- \[[ x]\].*explore:", plan, re.IGNORECASE))
total_done = commitment_done + explore_done
total_stories = commitment_total + explore_total

# Count tests from verification
build_status = rs_val("Build")
test_status = rs_val("Unit tests")

# Get the most recent completed iteration details
new_iters = [i for i in iterations if i["pass"] > last_pass]

# Build the report
parts = []
parts.append("[Opus] asterisk progress\n")

# Report each new iteration
for it in new_iters:
    mins = it["duration"] / 60
    emoji = "❌" if it["result"] not in ("continued", "complete") else ""
    result_note = f" {emoji} [{it['result']}]" if it["result"] not in ("continued",) else ""
    parts.append(f"Iter {it['iter']} done: {it['story']} ({it['duration']:.0f}s / ~{mins:.0f}min){result_note}")

# Add details from graph observations (latest insights)
obs_section = re.search(r"## Observations\n(.*?)(?:\n## |\Z)", graph, re.DOTALL)
if obs_section:
    obs_lines = [l.strip() for l in obs_section.group(1).splitlines() if l.strip().startswith("- `") and "none" not in l.lower()]
    if obs_lines:
        # Show last 3 observations as bullet points
        recent_obs = obs_lines[-3:]
        for o in recent_obs:
            # Extract notes
            notes_m = re.search(r"notes=([^|]+)", o)
            if notes_m:
                parts.append(f"- {notes_m.group(1).strip()}")

# Spec completion milestone
if spec_complete == "true":
    parts.append("- ALL COMMITMENT STORIES COMPLETE (Original spec complete: true)")

# Currently running
if current_story:
    track_label = current_track.upper() if current_track else ""
    is_explore = "explore:" in current_story
    final_note = ""
    # Check if this might be the last
    pending_commitment = commitment_total - commitment_done
    if pending_commitment <= 1 and not is_explore:
        final_note = " (FINAL commitment)"
    parts.append(f"\nIter {current_iter} running: {current_story}{final_note}")

    # Add reason/context
    reason = rs_val("Reason")
    if reason and reason.lower() not in ("none", ""):
        parts.append(f"- {reason}")

    # Test/build status
    status_parts = []
    if test_status and test_status not in ("not yet run", ""):
        status_parts.append(test_status)
    if build_status and build_status not in ("not yet run", ""):
        status_parts.append(f"build: {build_status}")
    if status_parts:
        parts.append(f"- {', '.join(status_parts)}")

# Summary stats
parts.append(f"\nStories done: {total_done}/{total_stories}")
parts.append(f"Utility: {contract}")
parts.append(f"Pressure: {pressure} | Divergence: {divergence}")
if top_opp:
    parts.append(f"Top opp: {top_opp}")
parts.append(f"Total elapsed: ~{total_min:.0f}min")

# Failures
failures = sum(1 for i in iterations if i["result"] not in ("continued", "complete"))
if failures:
    parts.append(f"⚠️ {failures} failed pass(es)")

# Completion
if done_val == "true" or any(i["result"] == "complete" for i in iterations):
    parts.append("\n🏁 RALPH COMPLETED!")

print(f"UPDATE<SEP>{max_pass}<SEP>" + "\n".join(parts))
PYEOF
)

  FIRST_LINE=$(echo "$REPORT" | head -1)
  if [[ "$FIRST_LINE" == NO_UPDATE* ]]; then
    LAST_PASS=$(echo "$FIRST_LINE" | sed 's/NO_UPDATE<SEP>//')
    echo "$LAST_PASS" > "$LAST_PASS_FILE"
    continue
  fi

  LAST_PASS=$(echo "$FIRST_LINE" | sed 's/UPDATE<SEP>\([0-9]*\)<SEP>.*/\1/')
  echo "$LAST_PASS" > "$LAST_PASS_FILE"
  # Message is everything after the first <SEP>number<SEP>
  MSG=$(echo "$REPORT" | sed '1s/^UPDATE<SEP>[0-9]*<SEP>//')
  send_telegram "$MSG"
done
