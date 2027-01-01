#!/bin/sh
# Starts the tool and opens its page. In a terminal: sh start.sh
cd "$(dirname "$0")" || exit 1
for py in python3 python; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
    exec "$py" auto.py run --open "$@"
  fi
done
echo "Python 3.11 or newer is needed. Get it from https://www.python.org/downloads/ and start this again."
exit 1
