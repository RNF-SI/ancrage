"""Les colonnes d'auteur restent sérialisées malgré leurs clés étrangères.

SQLAlchemyAutoSchema omet par défaut les colonnes porteuses d'une clé
étrangère. Quand created_by / modified_by / id_organisme en ont reçu une
(utilisateurs.t_roles, bib_organismes), elles ont disparu des réponses sans
erreur : le frontend comparait l'utilisateur connecté à `undefined`.
"""
import inspect

import pytest
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema

import schemas.metier as metier
from models.models import Acteur, Diagnostic, Site

COLONNES = {
    Site: ["created_by", "modified_by"],
    Acteur: ["created_by", "modified_by"],
    Diagnostic: ["created_by", "id_organisme"],
}

SCHEMAS = [
    cls for _, cls in inspect.getmembers(metier, inspect.isclass)
    if issubclass(cls, SQLAlchemyAutoSchema) and getattr(getattr(cls, "Meta", None), "model", None) in COLONNES
]


@pytest.mark.parametrize("schema", SCHEMAS, ids=lambda s: s.__name__)
def test_colonnes_d_auteur_serialisees(app, schema):
    exclus = set(getattr(schema.Meta, "exclude", ()) or ())
    attendues = [c for c in COLONNES[schema.Meta.model] if c not in exclus]
    instance = schema.Meta.model(**{c: 9 for c in attendues})
    donnees = schema().dump(instance)
    for colonne in attendues:
        assert donnees.get(colonne) == 9, f"{schema.__name__} ne sérialise plus {colonne}"
