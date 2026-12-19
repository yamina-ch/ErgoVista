#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
if [ ! -f .venv/listo ]; then
  echo "Primera vez: instalando. Tarda unos minutos..."
  python3 -c 'import sys; sys.exit("Necesitas Python 3.11 o más nuevo") if sys.version_info < (3, 11) else None'
  python3 -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt
  touch .venv/listo
fi
exec .venv/bin/python main.py "$@"
