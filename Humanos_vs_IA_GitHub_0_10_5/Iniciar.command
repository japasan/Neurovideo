#!/bin/bash
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
 echo "Necesitas Python 3.9 o posterior. Consulta LEEME.txt."
 exit 1
fi
exec python3 app.py
