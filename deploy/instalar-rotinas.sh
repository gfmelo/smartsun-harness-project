#!/usr/bin/env bash
# Instala (ou atualiza) no crontab do usuário atual a rotina diária de backup.
# Pode rodar de novo sem duplicar. A limpeza do banco (tokens vencidos, auditoria antiga)
# roda dentro do próprio Fóton, a cada FOTON_LIMPEZA_HORAS.
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)"
LINHA="30 3 * * * $DIR/deploy/backup.sh >> $DIR/dados/backup.log 2>&1"
( crontab -l 2>/dev/null | grep -v 'deploy/backup.sh' || true; echo "$LINHA" ) | crontab -
echo "crontab:"; crontab -l | grep 'deploy/backup.sh'
if ! pgrep -x cron >/dev/null 2>&1 && ! pgrep -x crond >/dev/null 2>&1; then
  echo "AVISO: o serviço cron não está rodando (ex.: sudo systemctl enable --now cron)" >&2
fi
