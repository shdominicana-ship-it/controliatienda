#!/usr/bin/env bash
# Preflight by default. Only --launch starts the public proxy.
set -euo pipefail
cd "$(dirname "$0")/.."
mode="${1:---check}"
[[ "$mode" == "--check" || "$mode" == "--launch" ]] || { echo "Uso: bash scripts/install-production.sh [--check|--launch]"; exit 2; }
command -v docker >/dev/null
docker compose version
[[ -f .env.production ]] || { echo "Copia production.env.example a .env.production y completa los valores."; exit 1; }
chmod 600 .env.production
docker info >/dev/null
compose=(docker compose -p controlia-production --env-file .env.production -f compose.production.yml)
"${compose[@]}" config --quiet
# Validate resolved environment without printing the password.
"${compose[@]}" config --format json | python3 -c '
import json,sys,re
e=json.load(sys.stdin)["services"]["app"]["environment"]
host=e["CONTROLIA_ORIGIN"].removeprefix("https://")
pw=e["CONTROLIA_ADMIN_PASSWORD"]
if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?",host) or "." not in host or host.endswith((".example",".invalid",".test",".localhost")) or host in ("example.com","shop.example.com"):
    sys.exit("Define un dominio real, sin protocolo ni puerto.")
if len(pw)<16 or "REEMPLAZAR" in pw or "example" in pw.lower():
    sys.exit("Define una contraseña administrativa única de al menos 16 caracteres.")
print("Configuración básica válida; DNS, TLS y condiciones comerciales requieren verificación independiente.")
'
if [[ "$mode" == "--check" ]]; then
  echo "Preflight terminado. No se ha publicado ni iniciado la tienda."
  exit 0
fi
echo "ATENCIÓN: esto publicará la tienda. Completa antes la lista de lanzamiento comercial."
"${compose[@]}" up -d --build
"${compose[@]}" ps
echo "Verifica HTTPS, /health, /admin y un pedido de prueba autorizado. Nunca uses down -v en producción."
