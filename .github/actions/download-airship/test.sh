#!/usr/bin/env bash
# Exercise the composite action offline, including an interrupted asset transfer.
set -euo pipefail
script=$(sed -n '/^      run: |$/,$p' "$(dirname "$0")/action.yml" | tail -n +2 | sed 's/^        //')
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
cd "$root"
export INPUT_VERSION=airship-v1.0.0 INPUT_REPO=example/flat INPUT_FILE=airship.js

gh() {
  [[ $1 == release && $2 == download && $3 == "$INPUT_VERSION" ]] || return 2
  shift 3
  local dir=.
  while (($#)); do
    case $1 in
      --dir) dir=$2; shift 2 ;;
      --pattern|--repo) shift 2 ;;
      --clobber) shift ;;
      *) return 2 ;;
    esac
  done
  case $scenario in
    interrupted) printf partial > "$dir/airship.js"; return 1 ;;
    empty) : > "$dir/airship.js" ;;
    invalid) printf 'function (' > "$dir/airship.js" ;;
    valid) printf 'console.log(42)' > "$dir/airship.js" ;;
  esac
}
export -f gh
export scenario
printf 'console.log(1)' > airship.js
for scenario in interrupted empty invalid; do
  if bash -c "$script"; then echo "accepted $scenario" >&2; exit 1; fi
  [[ $(cat airship.js) == 'console.log(1)' ]] || { echo "lost prior asset: $scenario" >&2; exit 1; }
done
scenario=valid
bash -c "$script"
[[ $(cat airship.js) == 'console.log(42)' ]]
[[ $(ls -A) == airship.js ]]
