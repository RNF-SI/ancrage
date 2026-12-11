"""État initial du schéma métier, avant la bascule vers Keycloak.

Point de départ de l'historique : une base vierge se construit entièrement par
`flask db upgrade`. Une base existante, dont le schéma a été monté avant que
les migrations ne soient versionnées, est positionnée ici sans rien exécuter :

    flask db stamp --purge 0001
    flask db upgrade

(`--purge` efface une révision locale orpheline éventuelle.)

Les utilisateurs n'y figurent pas : à ce stade, `utilisateurs` était fait de
tables étrangères sur geonature_global, hors du périmètre d'Alembic. Ils
arrivent avec la révision 0002.

Revision ID: 0001
Revises:
Create Date: 2026-12-11 11:46:27.915759

"""
from alembic import op
import sqlalchemy as sa
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.create_table('t_nomenclatures',
    sa.Column('id_nomenclature', sa.Integer(), nullable=False),
    sa.Column('libelle', sa.String(), nullable=True),
    sa.Column('value', sa.Integer(), nullable=True),
    sa.Column('mnemonique', sa.String(), nullable=True),
    sa.Column('libelle_court', sa.String(), nullable=True),
    sa.Column('ordre', sa.Integer(), nullable=True),
    sa.PrimaryKeyConstraint('id_nomenclature')
    )
    op.create_geospatial_table('t_regions',
    sa.Column('id_region', sa.Integer(), nullable=False),
    sa.Column('geom', Geometry(geometry_type='MULTIPOLYGON', srid=4326, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry'), nullable=True),
    sa.Column('id_reg', sa.VARCHAR(length=24), nullable=True),
    sa.Column('nom_reg', sa.VARCHAR(length=255), nullable=True),
    sa.Column('insee_reg', sa.VARCHAR(length=255), nullable=True),
    sa.PrimaryKeyConstraint('id_region'),
    sa.UniqueConstraint('insee_reg')
    )
    with op.batch_alter_table('t_regions', schema=None) as batch_op:
        batch_op.create_geospatial_index('idx_t_regions_geom', ['geom'], unique=False, postgresql_using='gist', postgresql_ops={})

    op.create_geospatial_table('t_departement',
    sa.Column('id_departement', sa.Integer(), nullable=False),
    sa.Column('geom', Geometry(geometry_type='MULTIPOLYGON', srid=4326, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry'), nullable=True),
    sa.Column('id_dep', sa.VARCHAR(length=24), nullable=True),
    sa.Column('nom_dep', sa.VARCHAR(length=30), nullable=True),
    sa.Column('insee_dep', sa.VARCHAR(length=255), nullable=True),
    sa.Column('insee_reg', sa.VARCHAR(length=255), nullable=True),
    sa.ForeignKeyConstraint(['insee_reg'], ['t_regions.insee_reg'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id_departement'),
    sa.UniqueConstraint('insee_dep')
    )
    with op.batch_alter_table('t_departement', schema=None) as batch_op:
        batch_op.create_geospatial_index('idx_t_departement_geom', ['geom'], unique=False, postgresql_using='gist', postgresql_ops={})

    op.create_table('t_questions',
    sa.Column('id_question', sa.Integer(), nullable=False),
    sa.Column('libelle', sa.String(), nullable=True),
    sa.Column('indications', sa.String(), nullable=True),
    sa.Column('theme_id', sa.Integer(), nullable=True),
    sa.Column('libelle_graphique', sa.String(), nullable=True),
    sa.Column('ordre', sa.Integer(), nullable=True),
    sa.Column('metrique', sa.Integer(), nullable=True),
    sa.Column('theme_question_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['theme_id'], ['t_nomenclatures.id_nomenclature'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['theme_question_id'], ['t_nomenclatures.id_nomenclature'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id_question')
    )
    op.create_table('choix_reponses',
    sa.Column('question_id', sa.Integer(), nullable=False),
    sa.Column('nomenclature_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['nomenclature_id'], ['t_nomenclatures.id_nomenclature'], ),
    sa.ForeignKeyConstraint(['question_id'], ['t_questions.id_question'], ),
    sa.PrimaryKeyConstraint('question_id', 'nomenclature_id')
    )
    op.create_geospatial_table('t_communes',
    sa.Column('id_commune', sa.Integer(), nullable=False),
    sa.Column('geom', Geometry(geometry_type='MULTIPOLYGON', srid=4326, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry'), nullable=True),
    sa.Column('nom_com', sa.VARCHAR(length=50), nullable=True),
    sa.Column('insee_com', sa.VARCHAR(length=5), nullable=True),
    sa.Column('statut', sa.VARCHAR(length=24), nullable=True),
    sa.Column('population', sa.Integer(), nullable=True),
    sa.Column('insee_can', sa.VARCHAR(length=5), nullable=True),
    sa.Column('insee_arr', sa.VARCHAR(length=2), nullable=True),
    sa.Column('insee_dep', sa.VARCHAR(length=3), nullable=True),
    sa.Column('insee_reg', sa.VARCHAR(length=2), nullable=True),
    sa.Column('code_epci', sa.VARCHAR(length=20), nullable=True),
    sa.Column('latitude', sa.String(), nullable=True),
    sa.Column('longitude', sa.String(), nullable=True),
    sa.ForeignKeyConstraint(['insee_dep'], ['t_departement.insee_dep'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id_commune'),
    sa.UniqueConstraint('insee_com')
    )
    with op.batch_alter_table('t_communes', schema=None) as batch_op:
        batch_op.create_geospatial_index('idx_t_communes_geom', ['geom'], unique=False, postgresql_using='gist', postgresql_ops={})

    op.create_table('t_diagnostics',
    sa.Column('id_diagnostic', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(), nullable=False),
    sa.Column('annee', sa.Integer(), nullable=True),
    sa.Column('date_debut', sa.DateTime(), nullable=True),
    sa.Column('date_dernier_entretien', sa.DateTime(), nullable=True),
    sa.Column('date_fin', sa.DateTime(), nullable=True),
    sa.Column('date_rapport', sa.DateTime(), nullable=True),
    sa.Column('identite_createur', sa.String(), nullable=True),
    sa.Column('id_organisme', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.Column('modified_at', sa.DateTime(), nullable=True),
    sa.Column('created_by', sa.Integer(), nullable=True),
    sa.Column('is_read_only', sa.Boolean(), nullable=True),
    sa.Column('slug', sa.String(), nullable=True),
    sa.Column('is_disabled', sa.Boolean(), nullable=True),
    sa.PrimaryKeyConstraint('id_diagnostic')
    )
    op.create_geospatial_table('t_sites',
    sa.Column('id_site', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(), nullable=False),
    sa.Column('position_x', sa.String(), nullable=False),
    sa.Column('position_y', sa.String(), nullable=False),
    sa.Column('geom', Geometry(geometry_type='MULTIPOLYGON', srid=4326, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry'), nullable=True),
    sa.Column('geom_pt', Geometry(geometry_type='POINT', srid=4326, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry'), nullable=True),
    sa.Column('id_inpn', sa.String(), nullable=True),
    sa.Column('type_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.Column('modified_at', sa.DateTime(), nullable=True),
    sa.Column('created_by', sa.Integer(), nullable=True),
    sa.Column('modified_by', sa.Integer(), nullable=True),
    sa.Column('slug', sa.String(), nullable=True),
    sa.ForeignKeyConstraint(['type_id'], ['t_nomenclatures.id_nomenclature'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id_site')
    )
    with op.batch_alter_table('t_sites', schema=None) as batch_op:
        batch_op.create_geospatial_index('idx_t_sites_geom', ['geom'], unique=False, postgresql_using='gist', postgresql_ops={})
        batch_op.create_geospatial_index('idx_t_sites_geom_pt', ['geom_pt'], unique=False, postgresql_using='gist', postgresql_ops={})

    op.create_table('cor_site_departement',
    sa.Column('site_id', sa.Integer(), nullable=True),
    sa.Column('departement_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['departement_id'], ['t_departement.id_departement'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['site_id'], ['t_sites.id_site'], ondelete='CASCADE')
    )
    op.create_table('cor_site_habitat',
    sa.Column('site_id', sa.Integer(), nullable=True),
    sa.Column('habitat_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['habitat_id'], ['t_nomenclatures.id_nomenclature'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['site_id'], ['t_sites.id_site'], ondelete='CASCADE')
    )
    op.create_table('cor_sites_diagnostics',
    sa.Column('diagnostic_id', sa.Integer(), nullable=True),
    sa.Column('site_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['diagnostic_id'], ['t_diagnostics.id_diagnostic'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['site_id'], ['t_sites.id_site'], ondelete='CASCADE')
    )
    op.create_table('t_acteurs',
    sa.Column('id_acteur', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(), nullable=False),
    sa.Column('prenom', sa.String(), nullable=False),
    sa.Column('fonction', sa.String(), nullable=True),
    sa.Column('telephone', sa.String(), nullable=True),
    sa.Column('mail', sa.String(), nullable=True),
    sa.Column('commune_id', sa.Integer(), nullable=True),
    sa.Column('structure', sa.String(), nullable=True),
    sa.Column('diagnostic_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.Column('modified_at', sa.DateTime(), nullable=True),
    sa.Column('created_by', sa.Integer(), nullable=True),
    sa.Column('modified_by', sa.Integer(), nullable=True),
    sa.Column('statut_entretien_id', sa.Integer(), nullable=True),
    sa.Column('profil_cognitif_id', sa.Integer(), nullable=True),
    sa.Column('acteur_origine_id', sa.Integer(), nullable=True),
    sa.Column('is_copy', sa.Boolean(), nullable=True),
    sa.Column('slug', sa.String(), nullable=True),
    sa.Column('is_deleted', sa.Boolean(), nullable=True),
    sa.ForeignKeyConstraint(['commune_id'], ['t_communes.id_commune'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['diagnostic_id'], ['t_diagnostics.id_diagnostic'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['profil_cognitif_id'], ['t_nomenclatures.id_nomenclature'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['statut_entretien_id'], ['t_nomenclatures.id_nomenclature'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id_acteur')
    )
    op.create_table('t_documents',
    sa.Column('id_document', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(), nullable=False),
    sa.Column('diagnostic_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['diagnostic_id'], ['t_diagnostics.id_diagnostic'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id_document')
    )
    op.create_table('t_mots_cles',
    sa.Column('id_mot_cle', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('nom', sa.String(), nullable=True),
    sa.Column('categorie_id', sa.Integer(), nullable=True),
    sa.Column('mots_cles_groupe_id', sa.Integer(), nullable=True),
    sa.Column('diagnostic_id', sa.Integer(), nullable=True),
    sa.Column('is_actif', sa.Boolean(), nullable=True),
    sa.Column('nombre', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['categorie_id'], ['t_nomenclatures.id_nomenclature'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['diagnostic_id'], ['t_diagnostics.id_diagnostic'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['mots_cles_groupe_id'], ['t_mots_cles.id_mot_cle'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id_mot_cle')
    )
    op.create_table('cor_categorie_acteur',
    sa.Column('acteur_id', sa.Integer(), nullable=True),
    sa.Column('categorie_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['acteur_id'], ['t_acteurs.id_acteur'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['categorie_id'], ['t_nomenclatures.id_nomenclature'], ondelete='CASCADE')
    )
    op.create_table('cor_profil_acteur',
    sa.Column('acteur_id', sa.Integer(), nullable=True),
    sa.Column('profil_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['acteur_id'], ['t_acteurs.id_acteur'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['profil_id'], ['t_nomenclatures.id_nomenclature'], ondelete='CASCADE')
    )
    op.create_table('t_afom',
    sa.Column('id_afom', sa.Integer(), nullable=False),
    sa.Column('mot_cle_id', sa.Integer(), nullable=True),
    sa.Column('number', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['mot_cle_id'], ['t_mots_cles.id_mot_cle'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id_afom')
    )
    op.create_table('t_reponses',
    sa.Column('id_reponse', sa.Integer(), nullable=False),
    sa.Column('valeur_reponse_id', sa.Integer(), nullable=True),
    sa.Column('question_id', sa.Integer(), nullable=True),
    sa.Column('acteur_id', sa.Integer(), nullable=True),
    sa.Column('commentaires', sa.String(), nullable=True),
    sa.ForeignKeyConstraint(['acteur_id'], ['t_acteurs.id_acteur'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['question_id'], ['t_questions.id_question'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['valeur_reponse_id'], ['t_nomenclatures.id_nomenclature'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id_reponse'),
    sa.UniqueConstraint('acteur_id', 'question_id', name='uq_acteur_question')
    )
    op.create_table('cor_reponses_mots_cles',
    sa.Column('reponse_id', sa.Integer(), nullable=True),
    sa.Column('mot_cle_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['mot_cle_id'], ['t_mots_cles.id_mot_cle'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['reponse_id'], ['t_reponses.id_reponse'], ondelete='CASCADE')
    )


def downgrade():
    op.drop_table('cor_reponses_mots_cles')
    op.drop_table('t_reponses')
    op.drop_table('t_afom')
    op.drop_table('cor_profil_acteur')
    op.drop_table('cor_categorie_acteur')
    op.drop_table('t_mots_cles')
    op.drop_table('t_documents')
    op.drop_table('t_acteurs')
    op.drop_table('cor_sites_diagnostics')
    op.drop_table('cor_site_habitat')
    op.drop_table('cor_site_departement')
    with op.batch_alter_table('t_sites', schema=None) as batch_op:
        batch_op.drop_geospatial_index('idx_t_sites_geom_pt', postgresql_using='gist', column_name='geom_pt')
        batch_op.drop_geospatial_index('idx_t_sites_geom', postgresql_using='gist', column_name='geom')

    op.drop_geospatial_table('t_sites')
    op.drop_table('t_diagnostics')
    with op.batch_alter_table('t_communes', schema=None) as batch_op:
        batch_op.drop_geospatial_index('idx_t_communes_geom', postgresql_using='gist', column_name='geom')

    op.drop_geospatial_table('t_communes')
    op.drop_table('choix_reponses')
    op.drop_table('t_questions')
    with op.batch_alter_table('t_departement', schema=None) as batch_op:
        batch_op.drop_geospatial_index('idx_t_departement_geom', postgresql_using='gist', column_name='geom')

    op.drop_geospatial_table('t_departement')
    with op.batch_alter_table('t_regions', schema=None) as batch_op:
        batch_op.drop_geospatial_index('idx_t_regions_geom', postgresql_using='gist', column_name='geom')

    op.drop_geospatial_table('t_regions')
    op.drop_table('t_nomenclatures')
