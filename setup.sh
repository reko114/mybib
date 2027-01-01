#!/usr/bin/env bash
# mybib installer / updater / rollback / backup helper.
# Single-file contract: install | update | rollback | status | logs | backup | restore | uninstall [--purge]
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

IMAGE_REPO="${MYBIB_IMAGE_REPO:-ghcr.io/reko114/mybib}"
CONTAINER_NAME="mybib"
INSTALL_DIR="${MYBIB_INSTALL_DIR:-/opt/mybib}"
DATA_DIR="$INSTALL_DIR/data"
CONFIG_DIR="$INSTALL_DIR/config"
ENV_FILE="$CONFIG_DIR/.env"
STATE_FILE="$INSTALL_DIR/state"
HISTORY_FILE="$INSTALL_DIR/history"
BACKUP_DIR="$INSTALL_DIR/backups"
DEFAULT_PORT="8080"
HEALTH_TIMEOUT="${MYBIB_HEALTH_TIMEOUT:-90}"

log() { printf '[mybib] %s\n' "$*"; }
die() {
  printf '[mybib] ERROR: %s\n' "$*" >&2
  exit 1
}

require_root() {
  if [ "$(id -u)" -ne 0 ]; then
    die "Bitte als root ausführen (z. B.: sudo $0 install)."
  fi
}

require_docker() {
  command -v docker >/dev/null 2>&1 || die "Docker ist nicht installiert. Bitte zuerst 'install' ausführen."
}

install_docker() {
  if command -v docker >/dev/null 2>&1; then
    return 0
  fi
  log "Docker wird installiert ..."
  if command -v apt-get >/dev/null 2>&1; then
    apt-get update
    DEBIAN_FRONTEND=noninteractive apt-get install -y ca-certificates curl docker.io
  elif command -v dnf >/dev/null 2>&1; then
    dnf install -y ca-certificates curl docker
  elif command -v yum >/dev/null 2>&1; then
    yum install -y ca-certificates curl docker
  elif command -v apk >/dev/null 2>&1; then
    apk add --no-cache ca-certificates curl docker docker-cli-compose
  elif command -v pacman >/dev/null 2>&1; then
    pacman -Sy --noconfirm docker
  else
    curl -fsSL https://get.docker.com | sh
  fi
  if command -v systemctl >/dev/null 2>&1; then
    systemctl enable --now docker || true
  elif command -v service >/dev/null 2>&1; then
    service docker start || true
  fi
  command -v docker >/dev/null 2>&1 || die "Docker konnte nicht installiert werden."
}

read_env_value() {
  local key="$1" default="${2:-}" value=""
  if [ -f "$ENV_FILE" ]; then
    value="$(grep -E "^${key}=" "$ENV_FILE" | tail -n 1 | cut -d= -f2- || true)"
  fi
  printf '%s' "${value:-$default}"
}

generate_password() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 16
  else
    od -An -N16 -tx1 /dev/urandom | tr -d ' \n'
  fi
}

ensure_config() {
  mkdir -p "$DATA_DIR" "$CONFIG_DIR" "$BACKUP_DIR"
  if [ ! -f "$ENV_FILE" ]; then
    if [ -f "$SCRIPT_DIR/.env.example" ]; then
      cp "$SCRIPT_DIR/.env.example" "$ENV_FILE"
    else
      : >"$ENV_FILE"
    fi
    local password
    password="$(generate_password)"
    if grep -q '^MYBIB_ADMIN_PASSWORD=' "$ENV_FILE"; then
      sed -i.bak "s|^MYBIB_ADMIN_PASSWORD=.*|MYBIB_ADMIN_PASSWORD=${password}|" "$ENV_FILE"
      rm -f "${ENV_FILE}.bak"
    else
      printf '\nMYBIB_ADMIN_PASSWORD=%s\n' "$password" >>"$ENV_FILE"
    fi
    log "Neue Konfiguration angelegt: $ENV_FILE"
    log "Das generierte Admin-Passwort steht dort in MYBIB_ADMIN_PASSWORD."
  fi
  if ! grep -q '^MYBIB_HOST_PORT=' "$ENV_FILE"; then
    printf '\nMYBIB_HOST_PORT=%s\n' "$DEFAULT_PORT" >>"$ENV_FILE"
  fi
  if ! grep -q '^MYBIB_PUBLIC_URL=' "$ENV_FILE"; then
    printf 'MYBIB_PUBLIC_URL=http://localhost:%s\n' "$(read_env_value MYBIB_HOST_PORT "$DEFAULT_PORT")" >>"$ENV_FILE"
  fi
  chmod 600 "$ENV_FILE"
  chown -R 10001:10001 "$DATA_DIR"
}

state_get() {
  local key="$1"
  if [ -f "$STATE_FILE" ]; then
    grep -E "^${key}=" "$STATE_FILE" | tail -n 1 | cut -d= -f2- || true
  fi
}

state_write() {
  local current="$1" previous="$2"
  umask 077
  printf 'current=%s\nprevious=%s\n' "$current" "$previous" >"$STATE_FILE"
}

record_history() {
  local image="$1"
  printf '%s\n' "$image" >>"$HISTORY_FILE"
  tail -n 5 "$HISTORY_FILE" >"${HISTORY_FILE}.tmp"
  mv "${HISTORY_FILE}.tmp" "$HISTORY_FILE"
}

resolve_image() {
  local requested="${1:-}"
  if [ -z "$requested" ]; then
    requested="${MYBIB_VERSION:-latest}"
  fi
  case "$requested" in
    */*) printf '%s' "$requested" ;;
    *) printf '%s:%s' "$IMAGE_REPO" "$requested" ;;
  esac
}

container_exists() {
  docker inspect "$CONTAINER_NAME" >/dev/null 2>&1
}

wait_healthy() {
  local timeout="${1:-$HEALTH_TIMEOUT}"
  local deadline=$((SECONDS + timeout))
  while [ "$SECONDS" -lt "$deadline" ]; do
    if container_exists; then
      local status health
      status="$(docker inspect -f '{{.State.Status}}' "$CONTAINER_NAME" 2>/dev/null || echo missing)"
      health="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$CONTAINER_NAME" 2>/dev/null || echo unknown)"
      if [ "$health" = "healthy" ]; then
        return 0
      fi
      if [ "$health" = "unhealthy" ] || [ "$status" = "exited" ] || [ "$status" = "dead" ]; then
        return 1
      fi
    fi
    sleep 2
  done
  return 1
}

start_container() {
  local image="$1"
  local host_port
  host_port="$(read_env_value MYBIB_HOST_PORT "$DEFAULT_PORT")"
  log "Starte Container mit $image ..."
  docker rm -f "$CONTAINER_NAME" >/dev/null 2>&1 || true
  docker run -d \
    --name "$CONTAINER_NAME" \
    --restart unless-stopped \
    --env-file "$ENV_FILE" \
    -v "$DATA_DIR:/data" \
    -p "${host_port}:8000" \
    "$image" >/dev/null
}

public_url_hint() {
  local host_port
  host_port="$(read_env_value MYBIB_HOST_PORT "$DEFAULT_PORT")"
  printf 'http://localhost:%s' "$host_port"
}

cmd_install() {
  require_root "$@"
  install_docker
  require_docker
  ensure_config

  local image previous
  image="$(resolve_image "${1:-}")"
  previous="$(state_get current)"

  if container_exists && [ -n "$previous" ] && [ "$previous" = "$image" ]; then
    if [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER_NAME" 2>/dev/null || echo false)" = "true" ]; then
      log "mybib ist bereits installiert und läuft unter $(public_url_hint)."
      return 0
    fi
  fi

  if ! docker image inspect "$image" >/dev/null 2>&1; then
    docker pull "$image"
  fi
  start_container "$image"
  if wait_healthy "$HEALTH_TIMEOUT"; then
    state_write "$image" "$previous"
    record_history "$image"
    log "Installation abgeschlossen. mybib läuft unter $(public_url_hint)."
    log "Konfiguration: $ENV_FILE (MYBIB_PUBLIC_URL für Passkeys anpassen!)."
  else
    die "Healthcheck fehlgeschlagen. Logs: docker logs $CONTAINER_NAME"
  fi
}

cmd_update() {
  require_root "$@"
  require_docker
  [ -f "$ENV_FILE" ] || die "mybib ist nicht installiert ($ENV_FILE fehlt)."

  local target old
  target="$(resolve_image "${1:-}")"
  old="$(state_get current)"
  [ -n "$old" ] || die "Kein aktueller Stand in $STATE_FILE gefunden."

  log "Aktualisiere $old -> $target ..."
  if ! docker pull "$target"; then
    if docker image inspect "$target" >/dev/null 2>&1; then
      log "Pull fehlgeschlagen – verwende lokal vorhandenes Image $target."
    else
      die "Image $target konnte nicht geladen werden."
    fi
  fi
  start_container "$target"

  if wait_healthy "$HEALTH_TIMEOUT"; then
    state_write "$target" "$old"
    record_history "$target"
    log "Update erfolgreich auf $target."
    return 0
  fi

  log "Healthcheck fehlgeschlagen – automatischer Rollback auf $old ..."
  docker logs --tail 50 "$CONTAINER_NAME" || true
  start_container "$old"
  if wait_healthy "$HEALTH_TIMEOUT"; then
    log "Rollback erfolgreich. mybib läuft wieder mit $old."
  else
    printf '[mybib] WARNUNG: Rollback-Healthcheck ebenfalls fehlgeschlagen!\n' >&2
  fi
  die "Update fehlgeschlagen."
}

cmd_rollback() {
  require_root "$@"
  require_docker

  local current previous
  current="$(state_get current)"
  previous="$(state_get previous)"
  [ -n "$previous" ] || die "Keine vorherige Version in $STATE_FILE gespeichert."

  log "Rollback $current -> $previous ..."
  if ! docker image inspect "$previous" >/dev/null 2>&1; then
    docker pull "$previous" || die "Image $previous ist nicht verfügbar."
  fi
  start_container "$previous"
  wait_healthy "$HEALTH_TIMEOUT" || die "Healthcheck nach Rollback fehlgeschlagen."
  state_write "$previous" "$current"
  record_history "$previous"
  log "Rollback erfolgreich auf $previous."
}

cmd_status() {
  require_docker
  log "Container-Status:"
  docker ps -a --filter "name=^/${CONTAINER_NAME}$" --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'
  if [ -f "$STATE_FILE" ]; then
    log "Zustand ($STATE_FILE):"
    cat "$STATE_FILE"
  else
    log "Keine Zustandsdatei vorhanden."
  fi
  log "Konfiguration: $ENV_FILE"
  log "Daten: $DATA_DIR"
}

cmd_logs() {
  require_docker
  if [ "$#" -eq 0 ]; then
    docker logs --tail 200 "$CONTAINER_NAME"
  else
    docker logs "$CONTAINER_NAME" "$@"
  fi
}

cmd_backup() {
  require_root "$@"
  require_docker
  mkdir -p "$BACKUP_DIR"

  local ts archive tmp
  ts="$(date +%Y%m%d-%H%M%S)"
  archive="$BACKUP_DIR/mybib-${ts}.tar.gz"
  tmp="$(mktemp -d)"

  if [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER_NAME" 2>/dev/null || echo false)" = "true" ]; then
    docker exec "$CONTAINER_NAME" python -c \
      "import os, sqlite3; data=os.environ.get('MYBIB_DATA_DIR','/data'); src=os.path.join(data,'mybib.db'); dst=os.path.join(data,'.mybib-backup.db'); s=sqlite3.connect(src); d=sqlite3.connect(dst); s.backup(d); d.close(); s.close()"
    mv "$DATA_DIR/.mybib-backup.db" "$tmp/mybib.db"
  elif [ -f "$DATA_DIR/mybib.db" ]; then
    cp "$DATA_DIR/mybib.db" "$tmp/mybib.db"
  else
    rm -rf "$tmp"
    die "Datenbank nicht gefunden; Container läuft nicht."
  fi

  tar -C "$DATA_DIR" \
    --exclude='./mybib.db' \
    --exclude='./mybib.db-wal' \
    --exclude='./mybib.db-shm' \
    --exclude='./.mybib-backup.db' \
    -cf - . | tar -C "$tmp" -xf -
  tar -C "$tmp" -czf "$archive" .
  rm -rf "$tmp"
  chmod 600 "$archive"
  log "Backup erstellt: $archive"
}

cmd_restore() {
  require_root "$@"
  require_docker

  local archive="${1:-}"
  if [ -z "$archive" ]; then
    archive="$(ls -1t "$BACKUP_DIR"/mybib-*.tar.gz 2>/dev/null | head -n 1 || true)"
  fi
  [ -n "$archive" ] && [ -f "$archive" ] || die "Backup-Datei nicht gefunden."
  tar -tzf "$archive" >/dev/null || die "Ungültiges Backup-Archiv: $archive"

  log "Stelle Backup wieder her: $archive"
  docker rm -f "$CONTAINER_NAME" >/dev/null 2>&1 || true
  mkdir -p "$DATA_DIR"
  find "$DATA_DIR" -mindepth 1 -maxdepth 1 -exec rm -rf {} +
  tar -C "$DATA_DIR" -xzf "$archive"
  chown -R 10001:10001 "$DATA_DIR"

  local image
  image="$(state_get current)"
  [ -n "$image" ] || image="$(resolve_image latest)"
  start_container "$image"
  wait_healthy "$HEALTH_TIMEOUT" || die "Healthcheck nach Restore fehlgeschlagen."
  log "Restore erfolgreich."
}

cmd_uninstall() {
  require_root "$@"
  require_docker
  docker rm -f "$CONTAINER_NAME" >/dev/null 2>&1 || true
  if [ "${1:-}" = "--purge" ]; then
    rm -rf "$INSTALL_DIR"
    log "mybib und alle Daten unter $INSTALL_DIR entfernt."
  else
    log "Container entfernt. Daten und Konfiguration bleiben unter $INSTALL_DIR."
  fi
}

usage() {
  cat <<EOF
Usage: sudo $0 <command> [args]

Commands:
  install [version|image]   Install Docker if needed, create $INSTALL_DIR, start mybib
  update [version|image]    Pull new image; rollback automatically if healthcheck fails
  rollback                  Switch back to the previous image recorded in $STATE_FILE
  status                    Show container status and state file
  logs [docker-logs-args]   Show container logs (default: last 200 lines)
  backup                    Create a consistent backup under $BACKUP_DIR
  restore [archive]         Restore the given (or latest) backup archive
  uninstall [--purge]       Remove the container; --purge also removes $INSTALL_DIR
EOF
}

case "${1:-}" in
  install)
    shift
    cmd_install "$@"
    ;;
  update)
    shift
    cmd_update "$@"
    ;;
  rollback)
    shift
    cmd_rollback "$@"
    ;;
  status)
    shift
    cmd_status "$@"
    ;;
  logs)
    shift
    cmd_logs "$@"
    ;;
  backup)
    shift
    cmd_backup "$@"
    ;;
  restore)
    shift
    cmd_restore "$@"
    ;;
  uninstall)
    shift
    cmd_uninstall "$@"
    ;;
  *)
    usage
    exit 1
    ;;
esac
