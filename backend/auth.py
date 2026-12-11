"""Authentification par Keycloak et provisionnement des utilisateurs.

Le frontend obtient ses jetons du realm du SI de RNF (client public
`ancrage-spa`, Authorization Code + PKCE) et les présente en
`Authorization: Bearer`. Ce module, adapté de celui de tourbières :

- valide le jeton localement, par JWKS mis en cache : aucun appel à Keycloak
  sur le chemin ordinaire des requêtes ;
- retrouve l'utilisateur dans `utilisateurs.t_roles` par son `uuid_role`, le
  `sub` Keycloak : c'est l'identifiant stable, commun à toutes les
  applications du SI ;
- l'y crée à sa première requête, et le met à jour, organisme compris, à
  chaque appel de `/me`.

L'`id_role` n'est que la clé locale que portent created_by / modified_by. À
la première connexion d'un `sub` inconnu, on cherche si le compte est hérité
d'UsersHub : la plateforme d'inscription pose sur le compte Keycloak les
attributs `legacy_id_role` et `uuid_role` (l'uuid UsersHub, qui n'est pas
toujours le `sub`). Ils sont lus dans le jeton s'il les porte, sinon par
l'Admin API — aucun mapper n'est donc nécessaire. Une ligne locale qui
correspond à l'un d'eux est rattachée au `sub` au lieu d'en créer une autre.
Un compte créé directement dans Keycloak n'a ni l'un ni l'autre : Ancrage lui
tire un id_role de `utilisateurs.t_roles_id_role_seq`, qui part de 1 000 000
pour ne jamais rencontrer un identifiant UsersHub. Cet id_role diverge de
celui des autres applications ; seul l'uuid fait le lien.

Le contrôle d'accès n'est pas fait ici mais dans Keycloak, comme pour
GeoNature : le script « Client Access Guard » du browser flow exige le rôle
client `access` d'`ancrage-spa` (attribué par role mapping au groupe
/applications/ancrage) et refuse la connexion avant de délivrer le code, avec
un message qui ne confirme pas que les identifiants étaient bons. Un jeton
émis pour `ancrage-spa` vaut donc autorisation.

L'organisme est un groupe Keycloak `/organismes/<slug>` dont les attributs
(`id_organisme`, `nom_organisme`, `uuid_organisme`) ne sont pas dans le jeton :
ils sont lus par l'Admin API avec le compte de service `KEYCLOAK_ADMIN_CLIENT_ID`.
Une panne de ce côté n'empêche pas la connexion, l'organisme connu est gardé.

La configuration manquante ferme les routes (503) au lieu de les ouvrir, et il
n'existe volontairement aucun indicateur pour désactiver la vérification.
"""

import time
import uuid
from datetime import datetime
from functools import wraps

import jwt
import requests
from flask import current_app, g, jsonify, request
from jwt import PyJWKClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from models.models import Organisme, Role, db

#: Clients JWKS mémorisés par URL : PyJWKClient garde les clés en cache, le
#: recréer à chaque requête annulerait ce cache.
_jwks_clients = {}

#: Jeton du compte de service de l'Admin API, réutilisé jusqu'à son échéance.
_jeton_admin = {"valeur": None, "echeance": 0}


class ConfigurationManquante(Exception):
    """Le `config.py` ne décrit pas le realm à interroger."""


class AccesRefuse(Exception):
    """Jeton valide, mais dont le titulaire ne peut pas être enregistré dans t_roles."""


def _reglages():
    config = current_app.config
    base_url = (config.get("KEYCLOAK_BASE_URL") or "").rstrip("/")
    realm = config.get("KEYCLOAK_REALM") or ""
    client_id = config.get("KEYCLOAK_APP_CLIENT_ID") or ""
    if not base_url or not realm or not client_id:
        raise ConfigurationManquante(
            "KEYCLOAK_BASE_URL, KEYCLOAK_REALM et KEYCLOAK_APP_CLIENT_ID doivent être renseignés dans config.py"
        )
    return {
        "base_url": base_url,
        "realm": realm,
        "issuer": f"{base_url}/realms/{realm}",
        "jwks_url": f"{base_url}/realms/{realm}/protocol/openid-connect/certs",
        "client_id": client_id,
        # Tolérance d'écart d'horloge entre Keycloak et ce serveur.
        "leeway": config.get("KEYCLOAK_LEEWAY", 60),
        "timeout": config.get("KEYCLOAK_HTTP_TIMEOUT", 10),
    }


def _client_jwks(jwks_url, timeout):
    client = _jwks_clients.get(jwks_url)
    if client is None:
        client = PyJWKClient(jwks_url, cache_keys=True, timeout=timeout)
        _jwks_clients[jwks_url] = client
    return client


def reinitialiser_caches():
    """Oublie les clés et le jeton d'administration — après changement de realm."""
    _jwks_clients.clear()
    _jeton_admin.update(valeur=None, echeance=0)


def _jeton_de_la_requete():
    morceaux = request.headers.get("Authorization", "").split(None, 1)
    if len(morceaux) != 2 or morceaux[0].lower() != "bearer":
        return None
    return morceaux[1].strip() or None


def verifier_jeton(token):
    """Renvoie les revendications du jeton, ou lève `jwt.InvalidTokenError`.

    L'audience n'est pas confiée à PyJWT : Keycloak place souvent `account`
    dans `aud` et omet le client demandeur. On accepte donc un jeton dont `aud`
    contient notre client, ou à défaut dont `azp` l'est — c'est ce qui
    distingue un jeton émis pour Ancrage d'un jeton du realm obtenu par une
    autre application.
    """
    reglages = _reglages()
    cle = _client_jwks(reglages["jwks_url"], reglages["timeout"]).get_signing_key_from_jwt(token)
    claims = jwt.decode(
        token,
        cle.key,
        algorithms=["RS256", "RS512", "ES256", "ES512"],
        issuer=reglages["issuer"],
        leeway=reglages["leeway"],
        options={"verify_aud": False, "require": ["exp", "iat", "iss", "sub"]},
    )
    audience = claims.get("aud") or []
    if isinstance(audience, str):
        audience = [audience]
    if reglages["client_id"] not in audience and claims.get("azp") != reglages["client_id"]:
        raise jwt.InvalidAudienceError(f"jeton émis pour un autre client que {reglages['client_id']}")
    return claims


def _premiere_valeur(brut):
    """Un attribut Keycloak, ou un mapper multivalué, donne une liste."""
    if isinstance(brut, list):
        brut = brut[0] if brut else None
    return None if brut in (None, "") else brut


def _id_role_hérité(brut, sub):
    brut = _premiere_valeur(brut)
    if brut is None:
        return None
    try:
        return int(brut)
    except (TypeError, ValueError):
        current_app.logger.warning("legacy_id_role inexploitable (%r) pour %s, ignoré", brut, sub)
        return None


def _uuid_hérité(brut, sub):
    brut = _premiere_valeur(brut)
    if brut is None:
        return None
    try:
        return str(uuid.UUID(str(brut)))
    except ValueError:
        current_app.logger.warning("uuid_role inexploitable (%r) pour %s, ignoré", brut, sub)
        return None


def heritage_usershub(claims):
    """`(id_role, uuid)` UsersHub du compte, chacun pouvant valoir None.

    Lus dans le jeton s'il les porte, sinon dans les attributs du compte par
    l'Admin API. Si celle-ci est injoignable, l'exception remonte : mieux vaut
    refuser une première connexion que créer une seconde identité à un
    utilisateur qui en a déjà une.
    """
    sub = claims["sub"]
    sources = [claims]
    if _premiere_valeur(claims.get("legacy_id_role")) is None and _premiere_valeur(claims.get("uuid_role")) is None:
        sources.append(attributs_keycloak(sub))
    source = sources[-1]
    return (_id_role_hérité(source.get("legacy_id_role"), sub),
            _uuid_hérité(source.get("uuid_role"), sub))


def _nouvel_id_role():
    return db.session.execute(text("SELECT nextval('utilisateurs.t_roles_id_role_seq')")).scalar()


def _role_pour_nouveau_compte(claims, maintenant):
    """Ligne `t_roles` à créer — ou à rattacher — pour un `sub` encore inconnu."""
    sub = claims["sub"]
    id_role, uuid_usershub = heritage_usershub(claims)

    existant = db.session.get(Role, id_role) if id_role is not None else None
    if existant is None and uuid_usershub:
        existant = Role.query.filter_by(uuid_role=uuid_usershub).first()
    if existant is not None:
        # Compte hérité, déjà connu sous son uuid UsersHub (ligne rechargée par
        # la bascule) : on le rattache au sub. Les attributs viennent de la
        # plateforme d'inscription, l'utilisateur ne peut pas les modifier.
        current_app.logger.info(
            "id_role %s rattaché au compte Keycloak %s (uuid précédent : %s)",
            existant.id_role, sub, existant.uuid_role,
        )
        existant.uuid_role = sub
        return existant

    if id_role is None:
        id_role = _nouvel_id_role()
    role = Role(id_role=id_role, uuid_role=sub, date_insert=maintenant, active=True)
    db.session.add(role)
    return role


def _jeton_admin_api(reglages):
    config = current_app.config
    client_id = config.get("KEYCLOAK_ADMIN_CLIENT_ID")
    secret = config.get("KEYCLOAK_ADMIN_CLIENT_SECRET")
    if not client_id or not secret:
        raise ConfigurationManquante("KEYCLOAK_ADMIN_CLIENT_ID et KEYCLOAK_ADMIN_CLIENT_SECRET absents")
    if _jeton_admin["valeur"] and time.time() < _jeton_admin["echeance"]:
        return _jeton_admin["valeur"]
    reponse = requests.post(
        f"{reglages['issuer']}/protocol/openid-connect/token",
        data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": secret},
        timeout=reglages["timeout"],
    )
    reponse.raise_for_status()
    donnees = reponse.json()
    # Marge de 30 s : un jeton qui expire pendant l'appel serait refusé.
    _jeton_admin.update(valeur=donnees["access_token"],
                        echeance=time.time() + int(donnees.get("expires_in", 60)) - 30)
    return _jeton_admin["valeur"]


def _admin_get(chemin, **params):
    reglages = _reglages()
    jeton = _jeton_admin_api(reglages)
    reponse = requests.get(
        f"{reglages['base_url']}/admin/realms/{reglages['realm']}{chemin}",
        params=params,
        headers={"Authorization": f"Bearer {jeton}"},
        timeout=reglages["timeout"],
    )
    reponse.raise_for_status()
    return reponse.json()


def attributs_keycloak(sub):
    """Attributs du compte Keycloak (`legacy_id_role`, `uuid_role`…)."""
    return _admin_get(f"/users/{sub}").get("attributes") or {}


def organisme_keycloak(sub):
    """Attributs du groupe `/organismes/<slug>` de l'utilisateur, ou None."""
    groupes = _admin_get(f"/users/{sub}/groups", briefRepresentation="false")
    organismes = [gr for gr in groupes if (gr.get("path") or "").startswith("/organismes/")]
    if not organismes:
        return None
    if len(organismes) > 1:
        current_app.logger.warning("%s appartient à plusieurs organismes, le premier est retenu", sub)
    attributs = organismes[0].get("attributes") or {}
    premier = lambda cle: (attributs.get(cle) or [None])[0]
    try:
        id_organisme = int(premier("id_organisme"))
    except (TypeError, ValueError):
        current_app.logger.warning("Groupe %s sans id_organisme exploitable", organismes[0].get("path"))
        return None
    return {
        "id_organisme": id_organisme,
        "uuid_organisme": premier("uuid_organisme"),
        "nom_organisme": premier("nom_organisme") or organismes[0].get("name"),
    }


def provisionner(claims, rafraichir=False):
    """Recopie l'utilisateur du jeton dans `t_roles` et renvoie sa ligne.

    Sans `rafraichir`, une ligne existante est rendue telle quelle : c'est le
    cas de toutes les requêtes ordinaires. `/me`, appelé à chaque ouverture de
    session, rafraîchit nom, adresse et organisme.
    """
    role = Role.query.filter_by(uuid_role=claims["sub"]).first()
    if role is not None and not rafraichir:
        return role

    maintenant = datetime.now()
    if role is None:
        role = _role_pour_nouveau_compte(claims, maintenant)
    role.identifiant = claims.get("preferred_username")
    role.prenom_role = claims.get("given_name")
    role.nom_role = claims.get("family_name")
    role.email = claims.get("email")
    role.date_update = maintenant

    try:
        organisme = organisme_keycloak(claims["sub"])
    except (ConfigurationManquante, requests.RequestException, ValueError) as erreur:
        # L'organisme n'est pas indispensable pour travailler : on garde celui
        # qu'on connaît plutôt que de refuser la connexion.
        current_app.logger.error("Organisme de %s illisible dans Keycloak : %s", claims["sub"], erreur)
        organisme = None
    if organisme:
        ligne = db.session.get(Organisme, organisme["id_organisme"]) or Organisme(id_organisme=organisme["id_organisme"])
        ligne.uuid_organisme = organisme["uuid_organisme"]
        ligne.nom_organisme = organisme["nom_organisme"]
        ligne.date_update = maintenant
        db.session.add(ligne)
        role.id_organisme = ligne.id_organisme

    try:
        db.session.commit()
    except IntegrityError as erreur:
        db.session.rollback()
        # Deux premières requêtes simultanées du même compte : la seconde
        # trouvera la ligne créée par la première à la prochaine requête.
        raise AccesRefuse(f"utilisateur {claims['sub']} non enregistrable : {erreur.orig}")
    return role


def _authentifier(rafraichir):
    """Valide la requête ; renvoie `(role, None)` ou `(None, réponse d'erreur)`."""
    token = _jeton_de_la_requete()
    if not token:
        return None, (jsonify({"error": "authentification requise"}), 401)
    try:
        claims = verifier_jeton(token)
        return provisionner(claims, rafraichir), None
    except ConfigurationManquante as erreur:
        current_app.logger.error("Keycloak mal configuré : %s", erreur)
        return None, (jsonify({"error": "service indisponible"}), 503)
    except jwt.PyJWTError as erreur:
        # La cause est journalisée, pas renvoyée : le client n'a pas à savoir
        # lequel des contrôles a échoué.
        current_app.logger.info("Jeton refusé : %s", erreur)
        return None, (jsonify({"error": "jeton invalide"}), 401)
    except AccesRefuse as erreur:
        current_app.logger.warning("Utilisateur non rattachable : %s", erreur)
        return None, (jsonify({"error": "compte non rattaché à Ancrage"}), 403)
    except Exception as erreur:  # réseau JWKS, clé introuvable…
        current_app.logger.error("Validation du jeton impossible : %s", erreur)
        return None, (jsonify({"error": "service indisponible"}), 503)


def auth_requise(view):
    """Exige un utilisateur d'Ancrage authentifié ; l'expose en `g.utilisateur`."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        role, erreur = _authentifier(rafraichir=False)
        if erreur:
            return erreur
        g.utilisateur = role
        return view(*args, **kwargs)

    return wrapper


def auth_requise_avec_rafraichissement(view):
    """Comme `auth_requise`, en remettant à jour l'utilisateur depuis Keycloak."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        role, erreur = _authentifier(rafraichir=True)
        if erreur:
            return erreur
        g.utilisateur = role
        return view(*args, **kwargs)

    return wrapper
