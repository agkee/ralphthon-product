#!/bin/bash
set -euo pipefail

PROJECT_DIR="${1:-$PWD}"
"$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/loop.sh" 1 "$PROJECT_DIR"
