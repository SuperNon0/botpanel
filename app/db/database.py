"""Gestion de la connexion SQLite et initialisation du schema."""

from __future__ import annotations

import logging
import sqlite3
from contextlib import asynccontextmanager
from typing import AsyncIterator

import aiosqlite

from app.config import settings

logger = logging.getLogger(__name__)


SCHEMA = """
-- ==========================================================
-- NOTIFICATIONS
-- Chaque notification est identifiee par un slug unique
-- appele depuis HA via rest_command.
-- ==========================================================
CREATE TABLE IF NOT EXISTS notifications (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    slug            TEXT NOT NULL UNIQUE,             -- ex: notif_porte_entree
    channel_id      TEXT NOT NULL,                    -- channel Discord cible
    title           TEXT NOT NULL,
    message         TEXT NOT NULL,
    color           INTEGER NOT NULL DEFAULT 16776960,-- couleur embed (0xFFFF00)
    icon_url        TEXT,                             -- thumbnail optionnel (petite image)
    image_url       TEXT,                             -- grande image optionnelle (affiche)
    footer          TEXT,
    show_timestamp  INTEGER NOT NULL DEFAULT 0,       -- 0/1
    delete_button   INTEGER NOT NULL DEFAULT 0,       -- 0/1
    snooze_button   INTEGER NOT NULL DEFAULT 0,       -- 0/1
    snooze_minutes  INTEGER NOT NULL DEFAULT 15,
    snooze_choices  TEXT,                             -- liste JSON (minutes ou heures), NULL = duree fixe
    group_name      TEXT,                             -- nom du fil (thread) / post (forum) Discord
    list_group      TEXT,                             -- rangement sur la liste du site (independant de Discord)
    thread_mode     TEXT DEFAULT 'none',              -- none / thread / forum
    mention         TEXT,                             -- mention Discord envoyee avec la notif
    importance      TEXT NOT NULL DEFAULT 'normal',   -- discret / normal / important
    blocks_json     TEXT,                             -- message enrichi (liste JSON), NULL = classique
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ==========================================================
-- BOUTONS CUSTOM D'UNE NOTIFICATION
-- action : 'ha' (service HA), 'link' (ouvre url), 'webhook' (POST vers url).
-- ==========================================================
CREATE TABLE IF NOT EXISTS notification_buttons (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    notification_id INTEGER NOT NULL,
    position        INTEGER NOT NULL DEFAULT 0,
    label           TEXT NOT NULL,
    style           TEXT NOT NULL DEFAULT 'primary',  -- primary/secondary/success/danger
    emoji           TEXT,
    ha_service      TEXT NOT NULL,                    -- ex: light.turn_on ('' si lien/webhook)
    ha_entity_id    TEXT,                             -- ex: light.salon
    ha_data_json    TEXT,                             -- payload extra JSON
    action          TEXT NOT NULL DEFAULT 'ha',       -- ha / link / webhook
    url             TEXT,                             -- lien ou webhook ({var:...} acceptes)
    confirm         INTEGER NOT NULL DEFAULT 0,       -- 1 = « Tu es sur ? » avant d'agir
    form_json       TEXT,                             -- questions posees au clic (liste JSON)
    menu            INTEGER NOT NULL DEFAULT 0,       -- 1 = dans le menu « … » (message enrichi)
    menu_group      TEXT,                             -- titre au-dessus, dans le menu
    description     TEXT,                             -- petite ligne dessous, dans le menu
    FOREIGN KEY (notification_id) REFERENCES notifications(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_buttons_notif
    ON notification_buttons(notification_id);

-- ==========================================================
-- VARIABLES D'UN MESSAGE ENVOYE
-- Les {var:...} passees a /api/notify, gardees pour les boutons (resolues au
-- clic) et le Snooze. Purge automatique apres 30 jours.
-- ==========================================================
CREATE TABLE IF NOT EXISTS message_vars (
    message_id      TEXT PRIMARY KEY,
    vars_json       TEXT NOT NULL,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ==========================================================
-- RAPPELS (SNOOZE) EN ATTENTE
-- En base pour survivre a un redemarrage (« demain matin »). La ligne est
-- retiree au moment de l'envoi. quand : secondes depuis 1970.
-- ==========================================================
CREATE TABLE IF NOT EXISTS rappels (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    notification_id INTEGER NOT NULL,
    quand           INTEGER NOT NULL,
    discret         INTEGER NOT NULL DEFAULT 0,       -- 1 = sans sonner
    vars_json       TEXT,
    FOREIGN KEY (notification_id) REFERENCES notifications(id) ON DELETE CASCADE
);

-- ==========================================================
-- CHAMPS (FIELDS) D'UNE NOTIFICATION
-- Affiches dans l'embed Discord. value_template peut contenir
-- des placeholders resolus au moment de l'envoi :
--   {state:sensor.xxx}             -> etat brut
--   {state:sensor.xxx|--}          -> avec fallback si indisponible
--   {attr:sensor.xxx:friendly_name}
--   {unit:sensor.xxx}              -> unit_of_measurement
-- ==========================================================
CREATE TABLE IF NOT EXISTS notification_fields (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    notification_id INTEGER NOT NULL,
    position        INTEGER NOT NULL DEFAULT 0,
    name            TEXT NOT NULL,                    -- intitule du field
    value_template  TEXT NOT NULL,                    -- texte avec placeholders
    inline          INTEGER NOT NULL DEFAULT 1,       -- 0/1
    FOREIGN KEY (notification_id) REFERENCES notifications(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_fields_notif
    ON notification_fields(notification_id);

-- ==========================================================
-- COMMANDES SLASH DISCORD
-- Gerees depuis le site, re-synchronisees avec Discord a chaque modif.
-- ==========================================================
CREATE TABLE IF NOT EXISTS slash_commands (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL UNIQUE,             -- ex: allumer_salon
    description     TEXT NOT NULL,
    action_type     TEXT NOT NULL,                    -- service|script|scene|notification|message
    ha_service      TEXT,                             -- si action_type=service
    ha_entity_id    TEXT,
    ha_data_json    TEXT,                             -- payload JSON extra
    notification_slug TEXT,                           -- si action_type=notification
    response_message TEXT NOT NULL DEFAULT 'OK',      -- reponse (placeholders HA resolus)
    response_ephemeral INTEGER NOT NULL DEFAULT 1,    -- 1 = visible seulement par l'auteur
    response_embed  INTEGER NOT NULL DEFAULT 0,       -- 1 = reponse en embed
    response_title  TEXT,
    response_color  INTEGER NOT NULL DEFAULT 15254855,-- 0xE8C547
    response_image_url TEXT,
    buttons_json    TEXT NOT NULL DEFAULT '[]',       -- boutons d'action HA sous la reponse
    list_group      TEXT,                             -- rangement sur la liste du site
    enabled         INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ==========================================================
-- BLOCS DE MONITORING
-- N blocs custom (creation libre depuis le site).
-- Chaque bloc = un message Discord epingle, edite a intervalle regulier.
-- config_json : { "description", "thumbnail_url", "image_url", "buttons": [...],
--                 "fields": [{label, icon, entity_id, attribute, suffix, decimals,
--                             value_template, inline}, ...] }
-- ==========================================================
CREATE TABLE IF NOT EXISTS monitoring_blocks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL DEFAULT 'Bloc',
    icon            TEXT,                             -- emoji ou URL
    color           INTEGER NOT NULL DEFAULT 4827743, -- 0x49A0DF (bleu) par defaut
    enabled         INTEGER NOT NULL DEFAULT 0,
    channel_id      TEXT,
    message_id      TEXT,
    message_channel_id TEXT,                          -- salon ou se trouve ce message
    interval_seconds INTEGER NOT NULL DEFAULT 300,
    footer          TEXT,
    config_json     TEXT NOT NULL DEFAULT '{}',
    list_group      TEXT,                             -- rangement sur la liste du site
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ==========================================================
-- SETTINGS (key/value JSON)
-- Stocke les preferences globales : presets de couleurs,
-- presets de channels, etc.
-- ==========================================================
CREATE TABLE IF NOT EXISTS settings (
    key             TEXT PRIMARY KEY,
    value_json      TEXT NOT NULL DEFAULT '[]',
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Ancien compte admin a mot de passe : supprime (passerelle Authentik, 2026-12-04).
DROP TABLE IF EXISTS admin_auth;

-- ==========================================================
-- COMPTES (passerelle Authentik)
-- Un compte par e-mail (en minuscules), cree a la premiere visite.
-- role : 'admin' (groupe « authentik Admins ») ou 'membre', relu a chaque
-- visite. actif = 0 suspend la personne dans BotPanel seulement.
-- ==========================================================
CREATE TABLE IF NOT EXISTS comptes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    email           TEXT NOT NULL UNIQUE,
    nom             TEXT NOT NULL DEFAULT '',
    role            TEXT NOT NULL DEFAULT 'membre',
    actif           INTEGER NOT NULL DEFAULT 1,
    cree_le         TEXT NOT NULL DEFAULT (datetime('now')),
    vu_le           TEXT NOT NULL DEFAULT (datetime('now'))
);

-- ==========================================================
-- THREADS DISCORD
-- Associe un group_name + channel_id a un thread_id Discord.
-- Permet de retrouver le thread existant sans scanner Discord.
-- ==========================================================
CREATE TABLE IF NOT EXISTS notification_threads (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    group_name      TEXT NOT NULL,
    channel_id      TEXT NOT NULL,
    thread_id       TEXT NOT NULL,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(group_name, channel_id)
);

-- ==========================================================
-- HISTORIQUE
-- Log des notifications envoyees et des clics sur les boutons.
-- kind = 'send' | 'button' | 'snooze' | 'delete' | 'command' | 'monitoring'
--      | 'refus' (appel d'une machine refuse : cle fausse, droit manquant)
-- ==========================================================
CREATE TABLE IF NOT EXISTS notification_logs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    notification_id INTEGER,                          -- nullable (notif supprimee)
    notification_slug TEXT,
    channel_id      TEXT,
    message_id      TEXT,
    kind            TEXT NOT NULL,                    -- send / button / snooze / delete
    user_id         TEXT,                             -- pour les clics
    user_name       TEXT,
    button_label    TEXT,
    detail          TEXT,                             -- libre (service appele, erreur, ...)
    source          TEXT,                             -- origine d'un envoi : manuel / test / home_assistant / api
    success         INTEGER NOT NULL DEFAULT 1,       -- 0 si erreur
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_logs_notif
    ON notification_logs(notification_id);
CREATE INDEX IF NOT EXISTS idx_logs_kind_created
    ON notification_logs(kind, created_at);
CREATE INDEX IF NOT EXISTS idx_logs_created
    ON notification_logs(created_at);

-- ==========================================================
-- LA VIE DE CHAQUE NOTIFICATION
-- Compteurs tenus a chaque ligne d'historique (repositories/logs.py), a part de
-- l'historique : le vider ne les remet pas a zero. Envois d'essai non comptes.
-- ==========================================================
CREATE TABLE IF NOT EXISTS notification_stats (
    notification_id INTEGER PRIMARY KEY,
    envois          INTEGER NOT NULL DEFAULT 0,
    echecs          INTEGER NOT NULL DEFAULT 0,
    clics           INTEGER NOT NULL DEFAULT 0,
    dernier_envoi   TEXT,
    dernier_echec   TEXT,
    dernier_clic    TEXT,
    FOREIGN KEY (notification_id) REFERENCES notifications(id) ON DELETE CASCADE
);

-- ==========================================================
-- VALEURS DU DERNIER VRAI ENVOI
-- Les {var:...} du dernier envoi reussi de chaque notification (essais et envois sans
-- valeurs non comptes) : l'apercu de l'editeur, « Tester » et /demande les relisent.
-- ==========================================================
CREATE TABLE IF NOT EXISTS notification_valeurs (
    notification_id INTEGER PRIMARY KEY,
    vars_json       TEXT NOT NULL,
    envoye_le       TEXT NOT NULL,
    FOREIGN KEY (notification_id) REFERENCES notifications(id) ON DELETE CASCADE
);

-- ==========================================================
-- CLES API PAR APPAREIL (Passerelle, Home Assistant, Proxmox...)
-- Seule l'empreinte SHA-256 de la cle est gardee : la cle n'est montree
-- qu'une fois, a la creation ou a la regeneration.
-- droits : liste JSON parmi notifications / monitoring / integration.
-- ==========================================================
CREATE TABLE IF NOT EXISTS cles_api (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    nom             TEXT NOT NULL,
    empreinte       TEXT NOT NULL UNIQUE,
    debut           TEXT NOT NULL DEFAULT '',         -- 6 premiers caracteres (pour la reconnaitre)
    droits          TEXT NOT NULL DEFAULT '[]',
    cree_le         TEXT NOT NULL DEFAULT (datetime('now')),
    dernier_appel   TEXT,
    revoquee        INTEGER NOT NULL DEFAULT 0
);

-- Les derniers appels de chaque cle (200 au plus par cle).
CREATE TABLE IF NOT EXISTS cles_api_appels (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    cle_id          INTEGER NOT NULL,
    quand           TEXT NOT NULL DEFAULT (datetime('now')),
    methode         TEXT NOT NULL DEFAULT '',
    chemin          TEXT NOT NULL DEFAULT '',
    statut          INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (cle_id) REFERENCES cles_api(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_cles_appels ON cles_api_appels(cle_id, id);

-- ==========================================================
-- JOURNAL DU SERVEUR (app/log_buffer.py)
-- Avertissements et erreurs, 500 lignes au plus. Un message identique revu
-- dans les 24 h augmente `fois` au lieu d'ajouter une ligne.
-- ==========================================================
CREATE TABLE IF NOT EXISTS journal_serveur (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    premier         TEXT NOT NULL DEFAULT (datetime('now')),
    dernier         TEXT NOT NULL DEFAULT (datetime('now')),
    niveau          TEXT NOT NULL DEFAULT 'WARNING',
    source          TEXT NOT NULL DEFAULT '',
    message         TEXT NOT NULL DEFAULT '',
    fois            INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_journal_dernier ON journal_serveur(dernier);
"""


# Liste des ALTER TABLE pour migrer les bases existantes (avant la refonte
# multi-blocs). Idempotents : on ignore l'erreur si la colonne existe deja.
_MIGRATIONS_ALTER: list[str] = [
    "ALTER TABLE monitoring_blocks ADD COLUMN name TEXT NOT NULL DEFAULT 'Bloc'",
    "ALTER TABLE monitoring_blocks ADD COLUMN icon TEXT",
    "ALTER TABLE monitoring_blocks ADD COLUMN color INTEGER NOT NULL DEFAULT 4827743",
    "ALTER TABLE monitoring_blocks ADD COLUMN footer TEXT",
    "ALTER TABLE monitoring_blocks ADD COLUMN created_at TEXT",
    "ALTER TABLE notifications ADD COLUMN group_name TEXT",
    "ALTER TABLE notifications ADD COLUMN thread_mode TEXT DEFAULT 'none'",
    "ALTER TABLE notifications ADD COLUMN mention TEXT",
    "ALTER TABLE notifications ADD COLUMN list_group TEXT",
    "ALTER TABLE notifications ADD COLUMN image_url TEXT",
    "ALTER TABLE notification_logs ADD COLUMN source TEXT",
    "ALTER TABLE slash_commands ADD COLUMN response_ephemeral INTEGER NOT NULL DEFAULT 1",
    "ALTER TABLE slash_commands ADD COLUMN response_embed INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE slash_commands ADD COLUMN response_title TEXT",
    "ALTER TABLE slash_commands ADD COLUMN response_color INTEGER NOT NULL DEFAULT 15254855",
    "ALTER TABLE slash_commands ADD COLUMN response_image_url TEXT",
    "ALTER TABLE slash_commands ADD COLUMN buttons_json TEXT NOT NULL DEFAULT '[]'",
    "ALTER TABLE slash_commands ADD COLUMN list_group TEXT",
    "ALTER TABLE monitoring_blocks ADD COLUMN list_group TEXT",
    "ALTER TABLE notification_buttons ADD COLUMN action TEXT NOT NULL DEFAULT 'ha'",
    "ALTER TABLE notification_buttons ADD COLUMN url TEXT",
    "ALTER TABLE slash_commands ADD COLUMN url TEXT",
    "ALTER TABLE monitoring_blocks ADD COLUMN message_channel_id TEXT",
    "ALTER TABLE notifications ADD COLUMN importance TEXT NOT NULL DEFAULT 'normal'",
    "ALTER TABLE notifications ADD COLUMN blocks_json TEXT",
    "ALTER TABLE notification_buttons ADD COLUMN confirm INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE notifications ADD COLUMN snooze_choices TEXT",
    "ALTER TABLE notification_buttons ADD COLUMN form_json TEXT",
    "ALTER TABLE notification_buttons ADD COLUMN menu INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE notification_buttons ADD COLUMN menu_group TEXT",
    "ALTER TABLE notification_buttons ADD COLUMN description TEXT",
]

# Compteurs repris de l'historique deja en base. Une seule fois : ensuite chaque ligne
# d'historique les met a jour. L'historique d'avant porte parfois le slug sans l'id.
_REPRISE_STATS = """
INSERT INTO notification_stats (
    notification_id, envois, echecs, clics, dernier_envoi, dernier_echec, dernier_clic
)
SELECT n.id,
       SUM(l.kind = 'send' AND l.success = 1),
       SUM(l.kind = 'send' AND l.success = 0),
       SUM(l.kind IN ('button', 'snooze', 'delete')),
       MAX(CASE WHEN l.kind = 'send' AND l.success = 1 THEN l.created_at END),
       MAX(CASE WHEN l.kind = 'send' AND l.success = 0 THEN l.created_at END),
       MAX(CASE WHEN l.kind IN ('button', 'snooze', 'delete') THEN l.created_at END)
FROM notifications n
JOIN notification_logs l
  ON l.notification_id = n.id OR (l.notification_id IS NULL AND l.notification_slug = n.slug)
WHERE l.kind IN ('send', 'button', 'snooze', 'delete') AND COALESCE(l.source, '') != 'test'
GROUP BY n.id
"""

# Une seule fois : les valeurs des messages encore gardees pour leurs boutons (30 jours).
_REPRISE_VALEURS = """
INSERT INTO notification_valeurs (notification_id, vars_json, envoye_le)
SELECT l.notification_id, v.vars_json, l.created_at
FROM notification_logs l
JOIN message_vars v ON v.message_id = l.message_id
JOIN notifications n ON n.id = l.notification_id
WHERE l.id IN (
    SELECT MAX(l2.id) FROM notification_logs l2 JOIN message_vars v2 ON v2.message_id = l2.message_id
    WHERE l2.kind = 'send' AND l2.success = 1 AND COALESCE(l2.source, '') != 'test'
    GROUP BY l2.notification_id
)
"""


async def _migrate(db: aiosqlite.Connection) -> None:
    """Migrations douces pour bases pre-refonte (passage block_type fixe -> N blocs libres)."""
    # 1) Ajout colonnes manquantes (idempotent)
    for sql in _MIGRATIONS_ALTER:
        try:
            await db.execute(sql)
        except sqlite3.OperationalError as exc:
            if "duplicate column name" not in str(exc).lower():
                logger.warning("Migration ignoree (%s) : %s", sql, exc)

    # 2) Supprimer la contrainte UNIQUE sur block_type si presente.
    cursor = await db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='monitoring_blocks'"
    )
    row = await cursor.fetchone()
    create_sql = (row[0] or "") if row else ""
    if "block_type" in create_sql:
        # On reconstruit la table sans block_type (devient juste un name backfille).
        logger.info("Migration monitoring_blocks : suppression du block_type fixe.")
        await db.executescript(
            """
            CREATE TABLE monitoring_blocks_new (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                name            TEXT NOT NULL DEFAULT 'Bloc',
                icon            TEXT,
                color           INTEGER NOT NULL DEFAULT 4827743,
                enabled         INTEGER NOT NULL DEFAULT 0,
                channel_id      TEXT,
                message_id      TEXT,
                interval_seconds INTEGER NOT NULL DEFAULT 300,
                footer          TEXT,
                config_json     TEXT NOT NULL DEFAULT '{}',
                list_group      TEXT,
                created_at      TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
            );
            INSERT INTO monitoring_blocks_new (
                id, name, icon, color, enabled, channel_id, message_id,
                interval_seconds, footer, config_json, updated_at
            )
            SELECT
                id,
                COALESCE(NULLIF(name, ''), block_type, 'Bloc'),
                icon,
                COALESCE(color, 4827743),
                enabled,
                channel_id,
                message_id,
                interval_seconds,
                footer,
                COALESCE(config_json, '{}'),
                COALESCE(updated_at, datetime('now'))
            FROM monitoring_blocks;
            DROP TABLE monitoring_blocks;
            ALTER TABLE monitoring_blocks_new RENAME TO monitoring_blocks;
            """
        )
        await db.execute("ALTER TABLE monitoring_blocks ADD COLUMN message_channel_id TEXT")

    # 3) Messages postes avant la 2.4.0 : ils sont dans le salon actuel du bloc.
    await db.execute(
        "UPDATE monitoring_blocks SET message_channel_id = channel_id "
        "WHERE message_id IS NOT NULL AND message_channel_id IS NULL AND channel_id IS NOT NULL"
    )


async def init_db() -> None:
    """Cree le fichier SQLite et applique le schema s'il n'existe pas."""
    db_path = settings.database_path
    db_path.parent.mkdir(parents=True, exist_ok=True)

    async with aiosqlite.connect(db_path) as db:
        # WAL : lectures et ecritures en meme temps (taches de monitoring, API,
        # kit de la Passerelle) sans « database is locked ». Reglage garde dans le fichier.
        try:
            await db.execute("PRAGMA journal_mode = WAL")
        except sqlite3.OperationalError as exc:
            logger.warning("Mode WAL indisponible : %s", exc)
        await db.execute("PRAGMA foreign_keys = ON")
        cursor = await db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        tables = {r[0] for r in await cursor.fetchall()}
        await db.executescript(SCHEMA)
        await _migrate(db)
        for table, reprise in (("notification_stats", _REPRISE_STATS), ("notification_valeurs", _REPRISE_VALEURS)):
            if table not in tables:
                await db.execute(reprise)
        await db.commit()

    logger.info("Base SQLite initialisee : %s", db_path)

    # Anciennes cles (INTEGRATION_API_KEY, SERVICE_JETONS) -> cles par appareil, une fois.
    from app import cles_api

    await cles_api.reprendre_anciennes_cles()


def _ouvrir() -> sqlite3.Connection:
    """Ouverture et reglages d'un seul coup, dans le fil de la connexion."""
    db = sqlite3.connect(settings.database_path, timeout=10)
    # synchronous NORMAL (sans risque avec WAL) : le disque n'est plus force a chaque
    # enregistrement ; une coupure de courant peut perdre la derniere seconde, jamais la base.
    db.executescript("PRAGMA foreign_keys = ON; PRAGMA synchronous = NORMAL;")
    db.row_factory = sqlite3.Row
    return db


@asynccontextmanager
async def get_connection() -> AsyncIterator[aiosqlite.Connection]:
    """Context manager qui fournit une connexion SQLite configuree."""
    async with aiosqlite.Connection(_ouvrir, iter_chunk_size=64) as db:
        yield db
