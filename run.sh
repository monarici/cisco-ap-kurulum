#!/bin/bash
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ ! -d "$DIR/.venv" ]; then
    echo "Sanal ortam (.venv) bulunamadı, önce ./install.sh çalıştırılıyor..."
    "$DIR/install.sh"
fi
exec "$DIR/.venv/bin/python" "$DIR/ap_kurulum.py" "$@"
