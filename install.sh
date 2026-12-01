#!/bin/bash
set -e

echo "=== Cisco AP Kurulum Aracı - Bağımlılık Kurulumu ==="

if ! command -v python3 >/dev/null 2>&1; then
    echo "Hata: python3 bulunamadı. Lütfen python3 kurun."
    exit 1
fi

if ! python3 -m venv --help >/dev/null 2>&1; then
    echo "python3-venv kuruluyor..."
    sudo apt-get update && sudo apt-get install -y python3-venv
fi

if ! command -v curl >/dev/null 2>&1; then
    echo "curl kuruluyor..."
    sudo apt-get update && sudo apt-get install -y curl
fi

python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

chmod +x ap_kurulum.py run.sh install.sh

echo ""
echo "Kurulum tamamlandı! Başlatmak için:"
echo "  ./run.sh"
