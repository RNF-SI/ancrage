#!/usr/bin/env python3
"""
Remplace les tables étrangères du schéma `utilisateurs` par des tables locales.

Jusqu'ici, `utilisateurs` n'était fait que de tables ÉTRANGÈRES (postgres_fdw,
serveur `usershub_server`) pointant vers geonature_global. Avec Keycloak,
Ancrage tient sa propre liste d'utilisateurs : `t_roles` et `bib_organismes`
deviennent des tables ordinaires, alimentées à la connexion (cf. auth.py), et
les colonnes created_by / modified_by / id_organisme reçoivent enfin des clés
étrangères.

En une seule transaction :
  1. recopie depuis les tables étrangères les utilisateurs cités par
     t_diagnostics, t_sites et t_acteurs, et leurs organismes ;
  2. s'arrête si un identifiant cité est introuvable — la clé étrangère
     échouerait de toute façon, autant le dire avant d'avoir rien touché ;
  3. supprime toutes les tables étrangères du schéma `utilisateurs` ;
  4. crée les tables locales et y verse la copie ;
  5. remplace les 0 (« inconnu ») des colonnes d'utilisateur par NULL ;
  6. pose les clés étrangères ;
  7. crée la séquence des id_role générés localement.

L'identifiant stable d'un utilisateur est son `uuid_role`, le `sub` Keycloak,
commun à toutes les applications. L'`id_role` n'est que la clé locale : repris
d'UsersHub quand le compte en a un (`legacy_id_role`), sinon tiré de la séquence
`utilisateurs.t_roles_id_role_seq`, qui part de 1 000 000 pour ne jamais
rencontrer un identifiant UsersHub. Sur une base déjà basculée, le script ne
rejoue que l'étape 7 et la contrainte NOT NULL sur uuid_role.

Le serveur étranger n'est supprimé qu'avec --supprimer-serveur : il porte les
identifiants de connexion à geonature_global (user mapping).

Usage (depuis backend/, venv actif) :
  python3 scripts/bascule_utilisateurs_locaux.py --dry-run
  python3 scripts/bascule_utilisateurs_locaux.py --execute [--supprimer-serveur]
"""

import argparse
import os
import sys

# Permet d'exécuter le script depuis backend/ : python3 scripts/...
_BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

from sqlalchemy import create_engine, text

from config import Config

#: Colonnes qui désignent un utilisateur, et le nom de leur clé étrangère.
COLONNES_UTILISATEUR = [
    ("t_diagnostics", "created_by", "fk_t_diagnostics_created_by"),
    ("t_sites", "created_by", "fk_t_sites_created_by"),
    ("t_sites", "modified_by", "fk_t_sites_modified_by"),
    ("t_acteurs", "created_by", "fk_t_acteurs_created_by"),
    ("t_acteurs", "modified_by", "fk_t_acteurs_modified_by"),
]

IDS_CITES = " UNION ".join(
    f"SELECT {col} AS id_role FROM public.{table} WHERE {col} IS NOT NULL AND {col} <> 0"
    for table, col, _ in COLONNES_UTILISATEUR
)

DDL = """
CREATE TABLE utilisateurs.bib_organismes (
    id_organisme integer PRIMARY KEY,
    uuid_organisme uuid,
    nom_organisme character varying NOT NULL,
    date_update timestamp without time zone
);

CREATE TABLE utilisateurs.t_roles (
    id_role integer PRIMARY KEY,
    uuid_role uuid NOT NULL UNIQUE,
    identifiant character varying,
    nom_role character varying,
    prenom_role character varying,
    email character varying,
    id_organisme integer REFERENCES utilisateurs.bib_organismes (id_organisme),
    active boolean DEFAULT true,
    date_insert timestamp without time zone,
    date_update timestamp without time zone
);
"""


#: Séquence des id_role attribués par Ancrage aux comptes sans legacy_id_role.
SEQUENCE = """
CREATE SEQUENCE IF NOT EXISTS utilisateurs.t_roles_id_role_seq START WITH 1000000;
ALTER TABLE utilisateurs.t_roles ALTER COLUMN uuid_role SET NOT NULL;
"""


def tables_etrangeres(conn):
    return [
        r[0]
        for r in conn.execute(text(
            "SELECT foreign_table_name FROM information_schema.foreign_tables "
            "WHERE foreign_table_schema = 'utilisateurs' ORDER BY 1"
        ))
    ]


def basculer(conn, supprimer_serveur):
    etrangeres = tables_etrangeres(conn)
    if "t_roles" not in etrangeres:
        print("utilisateurs.t_roles n'est pas une table étrangère : bascule déjà faite.")
        conn.execute(text(SEQUENCE))
        print("Séquence des id_role et contrainte NOT NULL sur uuid_role en place.")
        return True

    # 1. Copie de ce qui est cité, tant que les tables étrangères existent.
    conn.execute(text(f"""
        CREATE TEMP TABLE _roles ON COMMIT DROP AS
        SELECT id_role, uuid_role, identifiant, nom_role, prenom_role, email,
               id_organisme, active, date_insert, date_update
        FROM utilisateurs.t_roles
        WHERE id_role IN ({IDS_CITES})
    """))
    conn.execute(text("""
        CREATE TEMP TABLE _organismes ON COMMIT DROP AS
        SELECT id_organisme, uuid_organisme, nom_organisme
        FROM utilisateurs.bib_organismes
        WHERE id_organisme IN (
            SELECT id_organisme FROM _roles WHERE id_organisme IS NOT NULL
            UNION SELECT id_organisme FROM public.t_diagnostics WHERE id_organisme IS NOT NULL
        )
    """))

    # 2. Aucun identifiant cité ne doit manquer.
    manquants = [r[0] for r in conn.execute(text(
        f"SELECT id_role FROM ({IDS_CITES}) c WHERE id_role NOT IN (SELECT id_role FROM _roles) ORDER BY 1"
    ))]
    orgs_manquants = [r[0] for r in conn.execute(text(
        "SELECT DISTINCT id_organisme FROM public.t_diagnostics WHERE id_organisme IS NOT NULL "
        "AND id_organisme NOT IN (SELECT id_organisme FROM _organismes) ORDER BY 1"
    ))]
    if manquants or orgs_manquants:
        raise SystemExit(
            f"Identifiants introuvables dans UsersHub — id_role : {manquants}, "
            f"id_organisme : {orgs_manquants}. Rien n'a été modifié."
        )

    nb_roles = conn.execute(text("SELECT count(*) FROM _roles")).scalar()
    nb_orgs = conn.execute(text("SELECT count(*) FROM _organismes")).scalar()
    print(f"{nb_roles} utilisateurs cités et {nb_orgs} organismes à recopier.")

    # 3. Suppression des tables étrangères.
    for nom in etrangeres:
        conn.execute(text(f'DROP FOREIGN TABLE utilisateurs."{nom}"'))
    print(f"{len(etrangeres)} tables étrangères supprimées : {', '.join(etrangeres)}")
    if supprimer_serveur:
        conn.execute(text("DROP SERVER IF EXISTS usershub_server CASCADE"))
        print("Serveur étranger usershub_server supprimé.")

    # 4. Tables locales.
    conn.execute(text(DDL))
    conn.execute(text("""
        INSERT INTO utilisateurs.bib_organismes (id_organisme, uuid_organisme, nom_organisme, date_update)
        SELECT id_organisme, uuid_organisme, nom_organisme, now() FROM _organismes
    """))
    conn.execute(text("""
        INSERT INTO utilisateurs.t_roles (id_role, uuid_role, identifiant, nom_role, prenom_role,
                                          email, id_organisme, active, date_insert, date_update)
        SELECT id_role, uuid_role, identifiant, nom_role, prenom_role,
               email, id_organisme, coalesce(active, true), date_insert, date_update
        FROM _roles
    """))

    # 5. et 6. Les 0 désignaient un auteur inconnu : NULL, puis clés étrangères.
    for table, col, contrainte in COLONNES_UTILISATEUR:
        n = conn.execute(text(f"UPDATE public.{table} SET {col} = NULL WHERE {col} = 0")).rowcount
        if n:
            print(f"{table}.{col} : {n} valeurs 0 passées à NULL.")
        conn.execute(text(
            f"ALTER TABLE public.{table} ADD CONSTRAINT {contrainte} "
            f"FOREIGN KEY ({col}) REFERENCES utilisateurs.t_roles (id_role)"
        ))
    conn.execute(text(
        "ALTER TABLE public.t_diagnostics ADD CONSTRAINT fk_t_diagnostics_id_organisme "
        "FOREIGN KEY (id_organisme) REFERENCES utilisateurs.bib_organismes (id_organisme)"
    ))
    print(f"{len(COLONNES_UTILISATEUR) + 1} clés étrangères posées.")
    conn.execute(text(SEQUENCE))
    print("Séquence des id_role créée (départ à 1 000 000).")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="tout exécuter puis annuler la transaction")
    mode.add_argument("--execute", action="store_true", help="exécuter et valider")
    parser.add_argument("--supprimer-serveur", action="store_true",
                        help="supprimer aussi le serveur étranger usershub_server")
    args = parser.parse_args()

    engine = create_engine(Config.SQLALCHEMY_DATABASE_URI)
    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            fait = basculer(conn, args.supprimer_serveur)
        except BaseException:
            transaction.rollback()
            raise
        if fait and args.execute:
            transaction.commit()
            print("Bascule validée.")
        else:
            transaction.rollback()
            if fait:
                print("--dry-run : transaction annulée, la base est inchangée.")


if __name__ == "__main__":
    main()
