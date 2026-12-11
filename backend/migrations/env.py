"""Environnement Alembic d'Ancrage (Flask-Migrate).

Les migrations sont versionnées dans le dépôt et sont le seul moyen de faire
évoluer le schéma : `flask db migrate -m "…"` pour en générer une, la relire,
puis `flask db upgrade`. Pas de script SQL ni Python lancé à la main.

Particularités de cette base :
- PostGIS : les helpers de GeoAlchemy2 rendent les colonnes Geometry et leurs
  index spatiaux correctement, et ignorent les tables de l'extension
  (spatial_ref_sys…) ;
- deux schémas gérés, `public` et `utilisateurs` (t_roles, bib_organismes) ;
  tout autre schéma de la base est ignoré.
"""
import logging
from logging.config import fileConfig

from alembic import context
from flask import current_app
from geoalchemy2 import alembic_helpers

config = context.config
fileConfig(config.config_file_name)
logger = logging.getLogger('alembic.env')

#: Schémas dont Alembic compare et migre le contenu.
SCHEMAS_GERES = {None, 'public', 'utilisateurs'}


def get_engine():
    try:
        return current_app.extensions['migrate'].db.get_engine()
    except (TypeError, AttributeError):
        return current_app.extensions['migrate'].db.engine


def get_engine_url():
    try:
        return get_engine().url.render_as_string(hide_password=False).replace('%', '%%')
    except AttributeError:
        return str(get_engine().url).replace('%', '%%')


config.set_main_option('sqlalchemy.url', get_engine_url())
target_db = current_app.extensions['migrate'].db


def get_metadata():
    if hasattr(target_db, 'metadatas'):
        return target_db.metadatas[None]
    return target_db.metadata


def include_name(name, type_, parent_names):
    if type_ == 'schema':
        return name in SCHEMAS_GERES
    return True


def include_object(obj, name, type_, reflected, compare_to):
    if type_ == 'table' and name == 'alembic_version':
        return False
    # Tables de PostGIS et index spatiaux gérés par GeoAlchemy2.
    return alembic_helpers.include_object(obj, name, type_, reflected, compare_to)


def options_communes():
    return dict(
        target_metadata=get_metadata(),
        include_schemas=True,
        include_name=include_name,
        include_object=include_object,
        render_item=alembic_helpers.render_item,
        compare_type=True,
    )


def run_migrations_offline():
    """Génère le SQL sans se connecter (`flask db upgrade --sql`)."""
    context.configure(url=config.get_main_option("sqlalchemy.url"), literal_binds=True, **options_communes())
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    def process_revision_directives(context, revision, directives):
        # Les opérations géospatiales de GeoAlchemy2 d'abord…
        alembic_helpers.writer(context, revision, directives)
        # …puis pas de fichier vide quand rien n'a changé.
        if getattr(config.cmd_opts, 'autogenerate', False):
            script = directives[0]
            if script.upgrade_ops.is_empty():
                directives[:] = []
                logger.info('Aucune modification du schéma détectée.')

    conf_args = dict(current_app.extensions['migrate'].configure_args)
    conf_args.setdefault("process_revision_directives", process_revision_directives)

    with get_engine().connect() as connection:
        context.configure(connection=connection, **{**options_communes(), **conf_args})
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
