#!/usr/bin/env bash
# Local self-check: syntax, help output, and the bash 3.2 trap where a multibyte
# character right after $VAR gets swallowed into the variable name.
set -euo pipefail

cd "$(dirname "$0")/.."

fail=0

# 1) syntax
bash -n bin/dyt || fail=1

# 2) non-ASCII glued to a variable name (bash 3.2 -> "unbound variable")
bad="$(perl -ne 'print "$ARGV:$.: $_" if /\$[A-Za-z_][A-Za-z0-9_]*[\x80-\xff]/' bin/dyt)"
if [ -n "$bad" ]; then
  echo "x non-ASCII right after a variable name; use \${VAR}:"
  printf '%s\n' "$bad"
  fail=1
fi

# 3) help must run
./bin/dyt -h >/dev/null 2>&1 || { echo "x dyt -h failed"; fail=1; }

[ "$fail" = 0 ] && echo "ok: check passed"
exit "$fail"
