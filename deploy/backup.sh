#!/usr/bin/env bash
# Backup diário do Fóton: cópia consistente do SQLite (API de backup do
# SQLite, segura com o servidor rodando) + documentos, mantendo 14 dias.
# Instalar no cron do usuário foton:
#   crontab -e   ->   30 3 * * * $HOME/foton/deploy/backup.sh >> $HOME/foton/dados/backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
DESTINO="${FOTON_BACKUP_DIR:-$HOME/backups-foton}"
DATA="$(date +%Y%m%d-%H%M)"
mkdir -p "$DESTINO"
docker compose exec -T foton python -c "
import sqlite3
o = sqlite3.connect('/dados/foton.db'); d = sqlite3.connect('/dados/backup-tmp.db')
o.backup(d); d.close(); o.close()"
tar -czf "$DESTINO/foton-$DATA.tar.gz" dados/backup-tmp.db conhecimento .env dados/estrutura.yaml 2>/dev/null || \
  tar -czf "$DESTINO/foton-$DATA.tar.gz" dados/backup-tmp.db conhecimento .env
docker compose exec -T foton rm -f /dados/backup-tmp.db
find "$DESTINO" -name 'foton-*.tar.gz' -mtime +14 -delete
echo "$(date -Is) backup ok: $DESTINO/foton-$DATA.tar.gz"
