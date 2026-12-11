"""Utilisateurs locaux : t_roles et bib_organismes deviennent des tables d'Ancrage.

Avec Keycloak, Ancrage tient sa propre liste d'utilisateurs (cf. auth.py) au
lieu de lire les tables étrangères de geonature_global. Cette révision :

1. si `utilisateurs` contient encore les tables étrangères, recopie les
   utilisateurs cités par t_diagnostics, t_sites et t_acteurs, et leurs
   organismes, puis supprime ces tables étrangères — en s'arrêtant, sans rien
   modifier, si un identifiant cité est introuvable ;
2. crée les tables locales et y verse la copie ;
3. remplace les 0 (« auteur inconnu ») des colonnes d'utilisateur par NULL ;
4. pose les clés étrangères de created_by, modified_by et id_organisme ;
5. crée la séquence des id_role attribués aux comptes créés directement dans
   Keycloak (à partir de 1 000 000, hors de la plage d'UsersHub) ;
6. crée les index spatiaux de t_sites, absents des bases où les colonnes
   géométriques ont été ajoutées à la main.

Elle s'applique aussi à une base déjà basculée par l'ancien script
`bascule_utilisateurs_locaux.py` : chaque étape vérifie ce qui existe déjà.
Le serveur étranger `usershub_server` et son user mapping ne sont pas touchés.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-11 12:00:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

#: Colonnes qui désignent un utilisateur, et le nom de leur clé étrangère.
COLONNES_UTILISATEUR = [
    ("t_diagnostics", "created_by", "fk_t_diagnostics_created_by"),
    ("t_sites", "created_by", "fk_t_sites_created_by"),
    ("t_sites", "modified_by", "fk_t_sites_modified_by"),
    ("t_acteurs", "created_by", "fk_t_acteurs_created_by"),
    ("t_acteurs", "modified_by", "fk_t_acteurs_modified_by"),
]
FK_ORGANISME = "fk_t_diagnostics_id_organisme"

IDS_CITES = " UNION ".join(
    f"SELECT {col} AS id_role FROM public.{table} WHERE {col} IS NOT NULL AND {col} <> 0"
    for table, col, _ in COLONNES_UTILISATEUR
)


def _scalaire(sql, **params):
    return op.get_bind().execute(sa.text(sql), params).scalar()


def _tables_etrangeres():
    return [r[0] for r in op.get_bind().execute(sa.text(
        "SELECT foreign_table_name FROM information_schema.foreign_tables "
        "WHERE foreign_table_schema = 'utilisateurs' ORDER BY 1"
    ))]


def _table_locale_existe(nom):
    return bool(_scalaire(
        "SELECT 1 FROM information_schema.tables WHERE table_schema = 'utilisateurs' "
        "AND table_name = :nom AND table_type = 'BASE TABLE'", nom=nom))


def _contrainte_existe(nom):
    return bool(_scalaire("SELECT 1 FROM pg_constraint WHERE conname = :nom", nom=nom))


def _copier_puis_supprimer_les_tables_etrangeres(etrangeres):
    """Étape 1 : copie de ce qui est cité, tant que les tables étrangères existent."""
    op.execute(f"""
        CREATE TEMP TABLE _roles ON COMMIT DROP AS
        SELECT id_role, uuid_role, identifiant, nom_role, prenom_role, email,
               id_organisme, active, date_insert, date_update
        FROM utilisateurs.t_roles
        WHERE id_role IN ({IDS_CITES})
    """)
    op.execute("""
        CREATE TEMP TABLE _organismes ON COMMIT DROP AS
        SELECT id_organisme, uuid_organisme, nom_organisme
        FROM utilisateurs.bib_organismes
        WHERE id_organisme IN (
            SELECT id_organisme FROM _roles WHERE id_organisme IS NOT NULL
            UNION SELECT id_organisme FROM public.t_diagnostics WHERE id_organisme IS NOT NULL
        )
    """)
    manquants = [r[0] for r in op.get_bind().execute(sa.text(
        f"SELECT id_role FROM ({IDS_CITES}) c WHERE id_role NOT IN (SELECT id_role FROM _roles) ORDER BY 1"
    ))]
    orgs_manquants = [r[0] for r in op.get_bind().execute(sa.text(
        "SELECT DISTINCT id_organisme FROM public.t_diagnostics WHERE id_organisme IS NOT NULL "
        "AND id_organisme NOT IN (SELECT id_organisme FROM _organismes) ORDER BY 1"
    ))]
    if manquants or orgs_manquants:
        # La migration est transactionnelle : rien n'aura été modifié.
        raise RuntimeError(
            f"Identifiants introuvables dans UsersHub — id_role : {manquants}, "
            f"id_organisme : {orgs_manquants}."
        )
    for nom in etrangeres:
        op.execute(f'DROP FOREIGN TABLE utilisateurs."{nom}"')


def upgrade():
    op.execute("CREATE SCHEMA IF NOT EXISTS utilisateurs")

    etrangeres = _tables_etrangeres()
    copie = "t_roles" in etrangeres
    if copie:
        _copier_puis_supprimer_les_tables_etrangeres(etrangeres)

    # Étape 2 : tables locales.
    if not _table_locale_existe("bib_organismes"):
        op.create_table(
            'bib_organismes',
            sa.Column('id_organisme', sa.Integer(), autoincrement=False, nullable=False),
            sa.Column('uuid_organisme', postgresql.UUID(), nullable=True),
            sa.Column('nom_organisme', sa.String(), nullable=False),
            sa.Column('date_update', sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint('id_organisme'),
            schema='utilisateurs',
        )
    if not _table_locale_existe("t_roles"):
        op.create_table(
            't_roles',
            sa.Column('id_role', sa.Integer(), autoincrement=False, nullable=False),
            sa.Column('uuid_role', postgresql.UUID(), nullable=False),
            sa.Column('identifiant', sa.String(), nullable=True),
            sa.Column('nom_role', sa.String(), nullable=True),
            sa.Column('prenom_role', sa.String(), nullable=True),
            sa.Column('email', sa.String(), nullable=True),
            sa.Column('id_organisme', sa.Integer(), nullable=True),
            sa.Column('active', sa.Boolean(), nullable=True),
            sa.Column('date_insert', sa.DateTime(), nullable=True),
            sa.Column('date_update', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['id_organisme'], ['utilisateurs.bib_organismes.id_organisme']),
            sa.PrimaryKeyConstraint('id_role'),
            sa.UniqueConstraint('uuid_role'),
            schema='utilisateurs',
        )
    else:
        # Base basculée par l'ancien script avant qu'il n'impose la contrainte.
        op.execute("ALTER TABLE utilisateurs.t_roles ALTER COLUMN uuid_role SET NOT NULL")

    if copie:
        op.execute("""
            INSERT INTO utilisateurs.bib_organismes (id_organisme, uuid_organisme, nom_organisme, date_update)
            SELECT id_organisme, uuid_organisme, nom_organisme, now() FROM _organismes
        """)
        op.execute("""
            INSERT INTO utilisateurs.t_roles (id_role, uuid_role, identifiant, nom_role, prenom_role,
                                              email, id_organisme, active, date_insert, date_update)
            SELECT id_role, uuid_role, identifiant, nom_role, prenom_role,
                   email, id_organisme, coalesce(active, true), date_insert, date_update
            FROM _roles
        """)

    # Étapes 3 et 4 : les 0 désignaient un auteur inconnu ; puis clés étrangères.
    for table, col, contrainte in COLONNES_UTILISATEUR:
        op.execute(f"UPDATE public.{table} SET {col} = NULL WHERE {col} = 0")
        if not _contrainte_existe(contrainte):
            op.create_foreign_key(contrainte, table, 't_roles', [col], ['id_role'], referent_schema='utilisateurs')
    if not _contrainte_existe(FK_ORGANISME):
        op.create_foreign_key(FK_ORGANISME, 't_diagnostics', 'bib_organismes', ['id_organisme'], ['id_organisme'],
                              referent_schema='utilisateurs')

    # Étape 5.
    op.execute("CREATE SEQUENCE IF NOT EXISTS utilisateurs.t_roles_id_role_seq START WITH 1000000")

    # Étape 6.
    op.execute("CREATE INDEX IF NOT EXISTS idx_t_sites_geom ON public.t_sites USING gist (geom)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_t_sites_geom_pt ON public.t_sites USING gist (geom_pt)")


def downgrade():
    """Retire les tables locales et leurs clés étrangères.

    Les tables étrangères ne sont pas recréées : il faudrait les réimporter
    depuis geonature_global (IMPORT FOREIGN SCHEMA), et la liste des
    utilisateurs enregistrés depuis la bascule serait perdue.
    """
    op.drop_constraint(FK_ORGANISME, 't_diagnostics', type_='foreignkey')
    for table, _, contrainte in COLONNES_UTILISATEUR:
        op.drop_constraint(contrainte, table, type_='foreignkey')
    op.execute("DROP SEQUENCE IF EXISTS utilisateurs.t_roles_id_role_seq")
    op.drop_table('t_roles', schema='utilisateurs')
    op.drop_table('bib_organismes', schema='utilisateurs')
