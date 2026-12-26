#!/usr/bin/env bash
# G05-T6b : pièces de la bascule vers OpenClaw seul, utilisées par 29_bascule.sh.
# À charger après lib/runtime.sh et lib/relay.sh. Aucune action au chargement.

CLAW_ATELIER_UNIT=clawfedora-dashboard.service
CLAW_ATELIER_PORT=18890
CLAW_APPLICATIONS="$HOME/.local/share/applications"

claw_bascule_ops() {
  local runtime="$1" repo_root python
  shift
  repo_root="$(claw_repo_root)" || return $?
  python="$(claw_python)" || return $?
  # The check restores a whole backup: on the data disk, not in the memory-backed /tmp.
  TMPDIR="$runtime/backups" PYTHONPATH="$repo_root/src${PYTHONPATH:+:$PYTHONPATH}" \
    "$python" -m clawfedora.ops_cli --root "$repo_root" --runtime-root "$runtime" "$@"
}

# The Atelier is stopped: its history no longer changes. Archive it, back everything up,
# then prove that this very backup gives the archive and each conversation back.
claw_bascule_archive() {
  local runtime="$1" answer
  claw_bascule_ops "$runtime" atelier-history export || return 1
  answer="$("$(claw_repo_root)/scripts/linux/08_backup_restore.sh" backup)" || {
    printf '%s\n' "$answer" >&2; return 1;
  }
  CLAW_BASCULE_BACKUP="$(sed -n 's/^BACKUP_RESULT=PASS path=//p' <<<"$answer")"
  [[ -f "$CLAW_BASCULE_BACKUP" ]] || { echo "ERREUR: sauvegarde introuvable" >&2; return 1; }
  answer="$(claw_bascule_ops "$runtime" atelier-history check --backup "$CLAW_BASCULE_BACKUP" || true)"
  if ! claw_daily_py ready <<<"$answer"; then
    printf '%s\n' "$answer" >&2
    echo "ERREUR: archive des discussions incomplète; l'Atelier reste l'interface" >&2
    return 1
  fi
}

claw_bascule_launcher() {
  mkdir -p "$CLAW_APPLICATIONS" || return 1
  cat > "$CLAW_APPLICATIONS/clawfedora-openclaw.desktop" <<'DESKTOP' || return 1
[Desktop Entry]
Type=Application
Name=OpenClaw local
Comment=Discussions, projets et outils locaux
Exec=xdg-open http://10.77.0.2:18790
Icon=applications-development
Terminal=false
Categories=Development;
DESKTOP
  rm -f -- "$CLAW_APPLICATIONS/clawfedora-atelier.desktop"
}

claw_bascule_enable() {
  local runtime="$1"
  claw_retire_units "$CLAW_ATELIER_UNIT" || return 1
  # Also an Atelier opened by hand in a terminal: it would still write its history.
  if claw_port_listening "$CLAW_ATELIER_PORT"; then
    echo "ERREUR: un Atelier répond encore sur le port $CLAW_ATELIER_PORT; le fermer d'abord" >&2
    return 1
  fi
  claw_bascule_archive "$runtime" || return 1
  claw_daily_py native "$runtime" || return 1
  claw_bascule_launcher || return 1
  claw_relay_reaches_gateway || return 1
  [[ "$(claw_daily_py state "$runtime")" == native ]]
}

# Nothing was deleted: the marker goes, the Atelier is what it was.
claw_bascule_undo() {
  local runtime="$1" enabled="$2" active="$3" launcher="$4" failed=0
  trap '' INT TERM HUP
  echo "Bascule impossible ou interrompue : retour à l'état précédent" >&2
  claw_daily_py atelier "$runtime" || failed=1
  rm -f -- "$CLAW_APPLICATIONS/clawfedora-openclaw.desktop" || failed=1
  ((launcher == 0)) || claw_atelier_launcher || failed=1
  ((enabled == 0)) || systemctl --user enable "$CLAW_ATELIER_UNIT" || failed=1
  ((active == 0)) || systemctl --user start "$CLAW_ATELIER_UNIT" || failed=1
  if ((failed == 0)); then
    echo "BASCULE_RESULT=FAIL état précédent rétabli" >&2
  else
    echo "BASCULE_RESULT=FAIL retour arrière incomplet; lancer : 29_bascule.sh disable --apply" >&2
  fi
}

claw_bascule_enable_or_undo() {
  local runtime="$1" enabled=0 active=0 launcher=0 undo
  ! systemctl --user is-enabled --quiet "$CLAW_ATELIER_UNIT" || enabled=1
  ! systemctl --user is-active --quiet "$CLAW_ATELIER_UNIT" || active=1
  [[ ! -e "$CLAW_APPLICATIONS/clawfedora-atelier.desktop" ]] || launcher=1
  printf -v undo 'claw_bascule_undo %q %d %d %d; exit 130' "$runtime" "$enabled" "$active" "$launcher"
  # shellcheck disable=SC2064  # the state is written now
  trap "$undo" INT TERM HUP
  if claw_bascule_enable "$runtime"; then
    trap - INT TERM HUP
    return 0
  fi
  claw_bascule_undo "$runtime" "$enabled" "$active" "$launcher"
  return 1
}

# Safe to run again after a failure. The archive and the backups stay.
claw_bascule_disable() {
  local runtime="$1"
  claw_daily_py atelier "$runtime" || return 1
  bash "$(claw_repo_root)/scripts/linux/21_atelier.sh" install --apply || return 1
  rm -f -- "$CLAW_APPLICATIONS/clawfedora-openclaw.desktop"
}
