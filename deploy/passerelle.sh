#!/usr/bin/env bash
# BotPanel : passage à la passerelle Authentik (à lancer une fois, sur le LXC).
#
# Usage : sudo bash passerelle.sh [branche]      (branche par défaut : main)
#
# 1. Demande la clé de la passerelle (hub → « Brancher un projet »).
# 2. Si tu veux, génère les jetons des machines (le secret MCP reste vide).
# 3. Met le .env à jour (copie de sauvegarde avant) et retire les variables
#    Cloudflare / mot de passe devenues inutiles.
# 4. Récupère le code, installe les dépendances, redémarre le service.
# Relançable sans risque : une valeur déjà présente est proposée par défaut.
set -euo pipefail

APP_DIR="/opt/botpanel"
APP_USER="botpanel"
ENV_FILE="${APP_DIR}/.env"
BRANCHE="${1:-main}"
SITE="https://botpanel.super-nono.cc"

if [ "$(id -u)" -ne 0 ]; then
  echo "Lance ce script en root (sudo bash $0)." >&2
  exit 1
fi
[ -d "${APP_DIR}/.git" ] || { echo "BotPanel introuvable dans ${APP_DIR}." >&2; exit 1; }
touch "${ENV_FILE}"

lire() {  # lire <variable> : valeur actuelle dans le .env (vide si absente)
  grep -E "^$1=" "${ENV_FILE}" | tail -n1 | cut -d= -f2- || true
}
poser() {  # poser <variable> <valeur> : remplace ou ajoute la ligne
  local tmp
  tmp="$(mktemp)"
  grep -vE "^$1=" "${ENV_FILE}" > "${tmp}" || true
  printf '%s=%s\n' "$1" "$2" >> "${tmp}"
  cat "${tmp}" > "${ENV_FILE}"
  rm -f "${tmp}"
}
retirer() {
  local tmp
  tmp="$(mktemp)"
  grep -vE "^$1=" "${ENV_FILE}" > "${tmp}" || true
  cat "${tmp}" > "${ENV_FILE}"
  rm -f "${tmp}"
}
jeton() { openssl rand -hex "$1" 2>/dev/null || head -c "$1" /dev/urandom | od -An -tx1 | tr -d ' \n'; }

echo "== BotPanel : passerelle Authentik =="
SAUVEGARDE="${ENV_FILE}.avant-passerelle.$(date +%Y%m%d-%H%M%S)"
cp "${ENV_FILE}" "${SAUVEGARDE}"
echo "Sauvegarde du .env : ${SAUVEGARDE}"
echo

# --- 1. Clé de la passerelle -----------------------------------------------
ACTUELLE="$(lire PASSERELLE_CLE)"
while :; do
  if [ -n "${ACTUELLE}" ]; then
    read -r -s -p "Clé de la passerelle (Entrée = garder l'actuelle) : " CLE </dev/tty; echo
    CLE="${CLE:-${ACTUELLE}}"
  else
    read -r -s -p "Clé de la passerelle (hub → « Brancher un projet ») : " CLE </dev/tty; echo
  fi
  [ -n "${CLE}" ] && break
  echo "  La clé est obligatoire : sans elle, personne ne peut entrer."
done
poser PASSERELLE_CLE "${CLE}"

# --- 2. Adresse, MCP (PASSERELLE_MCP_SECRET reste vide) ----------------------
poser PASSERELLE_URL_SITE "${SITE}"
# PASSERELLE_MCP_SECRET : facultatif, laissé vide (clé OAuth tirée de PASSERELLE_CLE).
grep -qE "^PASSERELLE_MCP_SECRET=" "${ENV_FILE}" || poser PASSERELLE_MCP_SECRET ""
[ -n "$(lire PASSERELLE_MCP_POUR)" ] || poser PASSERELLE_MCP_POUR admins
[ -n "$(lire PASSERELLE_MCP_FICHIER)" ] || poser PASSERELLE_MCP_FICHIER ./data/mcp-oauth.json
[ -n "$(lire NOTIFY_JETON_REQUIS)" ] || poser NOTIFY_JETON_REQUIS 0
[ -n "$(lire MCP_ANCIENNE_ADRESSE)" ] || poser MCP_ANCIENNE_ADRESSE 0

# --- 3. Jetons des machines --------------------------------------------------
JETONS="$(lire SERVICE_JETONS)"
NOUVEAUX=""
if [ -n "${JETONS}" ]; then
  echo "Jetons des machines : déjà présents, gardés."
else
  read -r -p "Créer des jetons pour les machines (Home Assistant, hub) ? [o/N] " REP </dev/tty
  if [[ "${REP}" =~ ^[oOyY] ]]; then
    read -r -p "Noms des machines, séparés par des espaces [homeassistant hub] : " NOMS </dev/tty
    NOMS="${NOMS:-homeassistant hub}"
    for n in ${NOMS}; do
      j="$(jeton 24)"
      JETONS="${JETONS:+${JETONS},}${n}:${j}"
      NOUVEAUX="${NOUVEAUX}  ${n} : ${j}\n"
    done
  fi
  poser SERVICE_JETONS "${JETONS}"
fi

# --- 4. Ménage : Cloudflare et mot de passe ----------------------------------
for v in CF_ACCESS_TEAM_DOMAIN CF_ACCESS_AUD CF_VERIFY_JWT CF_TEAM_DOMAIN CF_AUD ALLOW_LOCAL_LOGIN ADMIN_PASSWORD; do retirer "$v"; done
chown "${APP_USER}:${APP_USER}" "${ENV_FILE}"
chmod 600 "${ENV_FILE}"
echo ".env à jour."
echo

# --- 5. Code, dépendances, redémarrage ---------------------------------------
echo "==> Récupération du code (branche ${BRANCHE})..."
chown -R "${APP_USER}:${APP_USER}" "${APP_DIR}"
sudo -u "${APP_USER}" git -C "${APP_DIR}" fetch origin "${BRANCHE}"
sudo -u "${APP_USER}" git -C "${APP_DIR}" checkout -B "${BRANCHE}" FETCH_HEAD
echo "==> Dépendances Python..."
sudo -u "${APP_USER}" "${APP_DIR}/.venv/bin/pip" install -q -r "${APP_DIR}/requirements.txt"
echo "==> Redémarrage..."
systemctl restart botpanel
sleep 3
if systemctl is-active --quiet botpanel; then
  echo "==> Service actif."
else
  echo "==> ERREUR : le service ne démarre pas. Derniers journaux :"
  journalctl -u botpanel -n 30 --no-pager
  exit 1
fi

echo
echo "C'est fait. Ouvre ${SITE} (tu passes par Authentik)."
echo "Claude : nouveau connecteur ${SITE}/api/mcp, Client ID et secret vides."
if [ -n "${NOUVEAUX}" ]; then
  echo
  echo "Jetons créés (à coller dans chaque machine, en-tête « Authorization: Bearer <jeton> ») :"
  printf "%b" "${NOUVEAUX}"
fi
