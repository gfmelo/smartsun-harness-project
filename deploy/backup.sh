#!/usr/bin/env bash
# Backup do Fóton: cópia consistente do SQLite (API de backup do SQLite, segura com o
# servidor rodando, conferida com integrity_check) + documentos + estrutura dos cofres.
#
# O .env NÃO entra no arquivo: ele tem segredos (HF_TOKEN, tokens legados). Guarde uma
# cópia do .env no cofre de senhas da empresa; sem ele o backup restaura igual, basta
# recriar o .env a partir do .env.example.
#
# Variáveis opcionais:
#   FOTON_BACKUP_DIR   destino (padrão: ~/backups-foton)
#   FOTON_BACKUP_DIAS  quantos dias guardar (padrão: 14)
# Rotina diária: deploy/instalar-rotinas.sh (cron às 03:30).
set -euo pipefail
cd "$(dirname "$0")/.."
DESTINO="${FOTON_BACKUP_DIR:-$HOME/backups-foton}"
DIAS="${FOTON_BACKUP_DIAS:-14}"
DATA="$(date +%Y%m%d-%H%M)"
ARQ="$DESTINO/foton-$DATA.tar.gz"
mkdir -p "$DESTINO" && chmod 700 "$DESTINO"
trap 'docker compose exec -T foton rm -f /dados/backup-tmp.db >/dev/null 2>&1 || true' EXIT

docker compose exec -T foton python -c "
import sqlite3, sqlite_vec
o = sqlite3.connect('/dados/foton.db'); d = sqlite3.connect('/dados/backup-tmp.db')
o.backup(d); o.close()
d.enable_load_extension(True); sqlite_vec.load(d)
ok = d.execute('PRAGMA integrity_check').fetchone()[0]
d.close()
assert ok == 'ok', 'integrity_check: ' + ok"

ITENS=(dados/backup-tmp.db conhecimento)
[ -f dados/estrutura.yaml ] && ITENS+=(dados/estrutura.yaml)
tar -czf "$ARQ" "${ITENS[@]}"
chmod 600 "$ARQ"
sha256sum "$ARQ" > "$ARQ.sha256"
find "$DESTINO" -name 'foton-*.tar.gz*' -mtime +"$DIAS" -delete
echo "$(date -Is) backup ok: $ARQ ($(du -h "$ARQ" | cut -f1))"
