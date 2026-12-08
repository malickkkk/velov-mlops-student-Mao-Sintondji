#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
host="${1:-localhost}"
if [[ ! "$host" =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]]; then
  printf 'Donner un nom DNS ou une adresse IPv4.\n' >&2
  exit 2
fi
san="DNS:$host"
if [[ "$host" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  san="IP:$host"
fi

umask 077
mkdir -p certs
if [[ -e certs/velov.key || -e certs/velov.crt ]]; then
  printf 'Certificat ou clé déjà présent dans certs/.\n' >&2
  exit 1
fi
openssl req -x509 -newkey rsa:2048 -nodes -days 90 -subj "/CN=$host" \
  -config <(printf '[req]\ndistinguished_name=dn\nx509_extensions=ext\n[dn]\n[ext]\nsubjectAltName=%s\n' "$san") \
  -keyout certs/velov.key -out certs/velov.crt
