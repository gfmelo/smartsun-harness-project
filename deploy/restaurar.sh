#!/usr/bin/env bash
# Restaura um backup feito por deploy/backup.sh.
#   deploy/restaurar.sh ~/backups-foton/foton-AAAAMMDD-HHMM.tar.gz
# Para o Fóton, guarda o banco atual em dados/foton.db.antes-da-restauracao(-wal/-shm), troca o
# banco, documentos e estrutura pelos do backup e sobe de novo (mesmo se algo falhar no meio).
# O .env não é mexido.
set -euo pipefail
cd "$(dirname "$0")/.."
ARQ="${1:?informe o arquivo .tar.gz do backup}"
[ -f "$ARQ.sha256" ] && (cd "$(dirname "$ARQ")" && sha256sum -c "$(basename "$ARQ").sha256")
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"; docker compose start foton >/dev/null' EXIT
tar -xzf "$ARQ" -C "$TMP"
[ -f "$TMP/dados/backup-tmp.db" ] || { echo "arquivo sem dados/backup-tmp.db" >&2; exit 1; }

docker compose stop foton
# A troca roda num contêiner do próprio Fóton (uid 1000, dono de dados/); os arquivos entram
# pela entrada padrão. O -wal/-shm do banco anterior vão junto para não perder nada dele.
docker compose run --rm --no-deps -T foton sh -euc '
  for s in "" -wal -shm; do
    if [ -f /dados/foton.db$s ]; then mv -f /dados/foton.db$s /dados/foton.db.antes-da-restauracao$s; fi
  done
  cat > /dados/foton.db' < "$TMP/dados/backup-tmp.db"
if [ -f "$TMP/dados/estrutura.yaml" ]; then
  docker compose run --rm --no-deps -T foton sh -c 'cat > /dados/estrutura.yaml' < "$TMP/dados/estrutura.yaml"
fi
if [ -d "$TMP/conhecimento" ]; then
  mkdir -p conhecimento && cp -a "$TMP/conhecimento/." conhecimento/
fi
echo "restaurado de $ARQ; banco anterior em dados/foton.db.antes-da-restauracao"
