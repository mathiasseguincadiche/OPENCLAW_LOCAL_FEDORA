#!/usr/bin/env bash
# Rôle : veille de nuit en lecture seule (versions, disque, preuves de jalons à requalifier).
# Usage : bash scripts/linux/25_night_watch.sh run|install|remove|status [--apply]
# Effets : run lit et affiche ; install/remove gèrent un minuteur systemd utilisateur.
# Aucun agent, aucune mise à jour, aucune écriture dans un projet : le planificateur
# d'OpenClaw reste désactivé par contrat (cron.enabled: false).
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$SCRIPT_DIR/lib/runtime.sh"
MODE="${1:-run}"
shift || true
case "$MODE" in
  run|install|remove|status) ;;
  *) echo "ERREUR: mode attendu run|install|remove|status" >&2; exit 2 ;;
esac
APPLY=0
if [[ "${1:-}" == "--apply" ]]; then APPLY=1; shift; fi
(($# == 0)) || { echo "ERREUR: argument inconnu" >&2; exit 2; }
((EUID != 0)) || { echo "ERREUR: utiliser le compte Fedora, pas root" >&2; exit 2; }
PYTHON="$(claw_python)"
REPO_ROOT="$(claw_repo_root)"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT=clawfedora-night-watch

if [[ "$MODE" == "run" ]]; then
  args=(--root "$REPO_ROOT" --runtime-root "$(claw_runtime_root)" --online)
  ((APPLY == 0)) || args+=(--write)
  PYTHONPATH="$REPO_ROOT/src${PYTHONPATH:+:$PYTHONPATH}" \
    nice -n 19 "$PYTHON" -m clawfedora.night_watch "${args[@]}"
  exit 0
fi
if [[ "$MODE" == "status" ]]; then
  systemctl --user list-timers "$UNIT.timer" --no-pager || true
  exit 0
fi

printf 'NIGHT_WATCH_PLAN=%s timer=03:30 persistent=true read_only=true\n' "$MODE"
((APPLY == 1)) || { echo "DRY_RUN=PASS"; exit 0; }

if [[ "$MODE" == "remove" ]]; then
  systemctl --user disable --now "$UNIT.timer" 2>/dev/null || true
  rm -f -- "$UNIT_DIR/$UNIT.service" "$UNIT_DIR/$UNIT.timer"
  systemctl --user daemon-reload
  echo "NIGHT_WATCH_TIMER=REMOVED"
  exit 0
fi

mkdir -p "$UNIT_DIR"
umask 077
cat > "$UNIT_DIR/$UNIT.service.tmp" <<UNIT_EOF
[Unit]
Description=ClawFedora : veille de nuit en lecture seule

[Service]
Type=oneshot
Environment=PYTHONPATH=$REPO_ROOT/src
ExecStart=$PYTHON -m clawfedora.night_watch --root $REPO_ROOT --runtime-root $(claw_runtime_root) --online --write
Nice=19
IOSchedulingClass=idle
NoNewPrivileges=yes
PrivateTmp=yes
TimeoutStartSec=10min
UNIT_EOF
cat > "$UNIT_DIR/$UNIT.timer.tmp" <<'UNIT_EOF'
[Unit]
Description=ClawFedora : veille de nuit, chaque jour à 03:30

[Timer]
OnCalendar=*-*-* 03:30
RandomizedDelaySec=15min
Persistent=true

[Install]
WantedBy=timers.target
UNIT_EOF
mv -f -- "$UNIT_DIR/$UNIT.service.tmp" "$UNIT_DIR/$UNIT.service"
mv -f -- "$UNIT_DIR/$UNIT.timer.tmp" "$UNIT_DIR/$UNIT.timer"
systemctl --user daemon-reload
systemctl --user enable --now "$UNIT.timer"
echo "NIGHT_WATCH_TIMER=INSTALLED"
