#!/bin/bash

_ralph_trim() {
  local value="$1"
  value="${value#"${value%%[![:space:]]*}"}"
  value="${value%"${value##*[![:space:]]}"}"
  printf '%s' "$value"
}

_ralph_load_env_file() {
  local file_path="$1"
  local raw line key value

  while IFS= read -r raw || [[ -n "$raw" ]]; do
    line="${raw%$'\r'}"
    line="$(_ralph_trim "$line")"
    [[ -z "$line" || "${line:0:1}" == "#" ]] && continue

    if [[ "$line" == export[[:space:]]* ]]; then
      line="$(_ralph_trim "${line#export}")"
    fi

    if [[ ! "$line" =~ ^([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]]; then
      continue
    fi

    key="${BASH_REMATCH[1]}"
    value="${BASH_REMATCH[2]}"
    value="$(_ralph_trim "$value")"

    if [[ "$value" =~ ^\"(.*)\"$ ]]; then
      value="${BASH_REMATCH[1]}"
    elif [[ "$value" =~ ^\'(.*)\'$ ]]; then
      value="${BASH_REMATCH[1]}"
    else
      value="${value%%[[:space:]]#*}"
      value="$(_ralph_trim "$value")"
    fi

    printf -v "$key" '%s' "$value"
    export "$key"
  done < "$file_path"
}

load_ralph_project_env() {
  local project_dir="$1"
  local loaded=()
  local file

  for file in ".env.ralph" ".env.local" ".env"; do
    if [[ -f "$project_dir/$file" ]]; then
      _ralph_load_env_file "$project_dir/$file"
      loaded+=("$file")
    fi
  done

  if [[ ${#loaded[@]} -gt 0 ]]; then
    echo "Loaded project environment: ${loaded[*]}"
  fi
}

# Default model configuration — overridable via RALPH_MODEL env var
# Projects can set RALPH_MODEL in .env.ralph to control the model globally.
# Individual scripts may override with RALPH_LOOP_MODEL or RALPH_INIT_MODEL.
export RALPH_MODEL="${RALPH_MODEL:-claude-sonnet-4-6}"
export RALPH_LOOP_MODEL="${RALPH_LOOP_MODEL:-$RALPH_MODEL}"
export RALPH_INIT_MODEL="${RALPH_INIT_MODEL:-claude-opus-4-6}"
