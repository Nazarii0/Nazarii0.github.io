#!/usr/bin/env bash
# Ставить або оновлює сканер вилок на сервері з Ubuntu чи Debian. Запускати від root, можна повторно.
set -euo pipefail

REPO=https://github.com/Nazarii0/Nazarii0.github.io.git
BRANCH=${ARB_BRANCH:-claude/project-thread-7pd90v}
DIR=/opt/cryptoksix

say() { printf '\n\033[1;33m%s\033[0m\n' "$*"; }
die() { printf '\n\033[1;31mНе вийшло: %s\033[0m\n' "$*" >&2; exit 1; }

main() {
  [ "$(id -u)" = 0 ] || die "потрібен root. Набери sudo -i, натисни Enter і повтори команду."
  command -v apt-get >/dev/null || die "потрібна Ubuntu або Debian."

  say "1/4 Ставлю потрібні програми"
  # NEEDRESTART_MODE=l: не перезапускати інші програми на цьому сервері.
  export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l
  apt-get update -qq
  apt-get install -y -qq git curl ca-certificates iproute2 >/dev/null
  if ! docker compose version >/dev/null 2>&1; then
    curl -fsSL https://get.docker.com -o /tmp/get-docker.sh
    sh /tmp/get-docker.sh >/dev/null
  fi

  say "2/4 Завантажую сканер"
  if [ -d "$DIR/.git" ]; then
    git -C "$DIR" fetch -q --depth 1 origin "$BRANCH"
    git -C "$DIR" checkout -q -f --detach FETCH_HEAD
  else
    git clone -q --depth 1 -b "$BRANCH" "$REPO" "$DIR"
  fi
  cd "$DIR/scanner"
  # config.toml і .env належать власнику сервера: оновлення їх не чіпає.
  [ -f config.toml ] || cp config.example.toml config.toml
  [ -f .env ] || cp .env.example .env
  chmod 600 .env

  local domain token ip
  domain=$(sed -n 's/^ARB_DOMAIN=//p' .env)
  if [ -z "$domain" ]; then
    ip=$(curl -4 -fsS --max-time 15 https://api.ipify.org) || die "не вдалося дізнатись IP-адресу сервера."
    domain=${ip//./-}.sslip.io
    sed -i "s/^ARB_DOMAIN=.*/ARB_DOMAIN=$domain/" .env
  fi
  if [ -z "$(docker compose ps -q caddy 2>/dev/null)" ] && ss -Hltn | awk '{print $4}' | grep -Eq ':(80|443)$'; then
    die "порти 80 або 443 уже зайняті іншою програмою (наприклад, іншим сайтом). Напиши про це Claude."
  fi

  if ! grep -q '^TELEGRAM_BOT_TOKEN=.' .env; then
    say "Токен Telegram-бота від @BotFather"
    echo "Встав токен і натисни Enter. Під час вставлення нічого не видно, так і має бути. Немає бота? Просто натисни Enter."
    token=
    { read -rs token </dev/tty; } 2>/dev/null || true
    token=${token//[[:space:]]/}
    if [[ $token =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]]; then
      sed -i "s/^TELEGRAM_BOT_TOKEN=.*/TELEGRAM_BOT_TOKEN=$token/" .env
      echo "Токен збережено."
    elif [ -n "$token" ]; then
      echo "Це не схоже на токен, пропускаю. Запусти команду ще раз, щоб додати бота."
    fi
  fi

  if command -v ufw >/dev/null && ufw status | grep -q '^Status: active'; then
    ufw allow 80/tcp >/dev/null
    ufw allow 443/tcp >/dev/null
  fi

  say "3/4 Запускаю (перший раз до кількох хвилин)"
  docker compose up -d --build --force-recreate --quiet-pull

  say "4/4 Чекаю перші коефіцієнти, це до двох хвилин"
  sleep 75
  docker compose exec -T arb python - <<'PY' || die "програма не відповіла. Надішли Claude те, що виведе: cd $DIR/scanner && docker compose logs --tail 40 arb"
import json, urllib.error, urllib.request
try:
    d = json.load(urllib.request.urlopen("http://127.0.0.1:8090/api/health", timeout=10))
except urllib.error.HTTPError as e:
    d = json.load(e)
for name, s in sorted(d["sources"].items()):
    print(f"  {'працює ' if s['ok'] else 'НЕ працює'} {name}: " + (f"матчів {s['events']}" if s["ok"] else s["error"]))
print(f"  спільних матчів: {d['stats']['matched']}")
PY
  local i ok=
  for i in 1 2 3 4 5 6; do
    curl -s --max-time 10 -o /dev/null "https://$domain/api/health" && ok=1 && break
    sleep 10
  done
  [ -n "$ok" ] || die "адреса https://$domain ще не відкривається. Перевір у панелі сервера, що порти 80 і 443 відкриті."
  say "Готово! Скопіюй у чат цей рядок і список контор вище:"
  echo "https://$domain"
}

main "$@"
