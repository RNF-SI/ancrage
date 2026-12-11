from flask import g, jsonify

from auth import auth_requise_avec_rafraichissement
from routes import bp


@bp.route('/me', methods=['GET'])
@auth_requise_avec_rafraichissement
def utilisateur_connecte():
    """Utilisateur connecté, tel qu'Ancrage le connaît.

    Appelée par le frontend à chaque ouverture de session : elle recopie au
    passage nom, adresse et organisme depuis Keycloak, et donne au frontend
    l'`id_role` dont dépendent created_by et les droits d'édition.
    """
    role = g.utilisateur
    return jsonify({
        "id_role": role.id_role,
        "identifiant": role.identifiant,
        "prenom_role": role.prenom_role,
        "nom_role": role.nom_role,
        "email": role.email,
        "id_organisme": role.id_organisme,
        "nom_organisme": role.organisme.nom_organisme if role.organisme else None,
    })
