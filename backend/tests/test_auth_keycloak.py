"""Authentification Keycloak et provisionnement des utilisateurs (auth.py).

Les jetons sont signés par une clé RSA générée pour les tests, servie à la
place du JWKS du realm ; l'Admin API est simulée. La base réelle est utilisée
pour t_roles / bib_organismes, avec des identifiants hors de toute plage réelle,
supprimés après chaque test.
"""
import time
from unittest.mock import patch, MagicMock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

import auth
from models.models import Organisme, Role, db

ISSUER = "https://keycloak.test/realms/si-rnf"
ID_ROLE = 990000001
ID_ORGANISME = 990000001
SUB = "6f1c3c1e-0000-4000-8000-000000000001"
AUTRE_SUB = "6f1c3c1e-0000-4000-8000-000000000002"
#: uuid UsersHub d'un compte hérité, différent de son sub Keycloak.
UUID_USERSHUB = "6f1c3c1e-0000-4000-8000-000000000003"

CLE = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jeton(**surcharges):
    claims = {
        "iss": ISSUER,
        "sub": SUB,
        "azp": "ancrage-spa",
        "aud": "account",
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,
        "preferred_username": "jdupont",
        "given_name": "Jean",
        "family_name": "Dupont",
        "email": "jean.dupont@test.fr",
        "legacy_id_role": str(ID_ROLE),
    }
    claims.update(surcharges)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, CLE, algorithm="RS256")


ORGANISME = {"id_organisme": ID_ORGANISME, "uuid_organisme": None, "nom_organisme": "Organisme de test"}


@pytest.fixture
def client_kc(app, client, monkeypatch):
    monkeypatch.setitem(app.config, "KEYCLOAK_BASE_URL", "https://keycloak.test")
    monkeypatch.setitem(app.config, "KEYCLOAK_REALM", "si-rnf")
    monkeypatch.setitem(app.config, "KEYCLOAK_APP_CLIENT_ID", "ancrage-spa")
    jwks = MagicMock()
    jwks.get_signing_key_from_jwt.return_value = MagicMock(key=CLE.public_key())
    monkeypatch.setattr(auth, "_client_jwks", lambda url, timeout: jwks)
    # Par défaut, un compte Keycloak sans attribut hérité d'UsersHub.
    monkeypatch.setattr(auth, "attributs_keycloak", lambda sub: {})
    yield client
    db.session.rollback()
    Role.query.filter(Role.uuid_role.in_([SUB, AUTRE_SUB, UUID_USERSHUB])).delete()
    Role.query.filter_by(id_role=ID_ROLE).delete()
    Organisme.query.filter_by(id_organisme=ID_ORGANISME).delete()
    db.session.commit()


def get_me(client, token):
    return client.get("/me", headers={"Authorization": f"Bearer {token}"})


class TestJeton:
    def test_sans_jeton_401(self, client_kc):
        assert client_kc.get("/me").status_code == 401

    def test_jeton_expire_401(self, client_kc):
        assert get_me(client_kc, jeton(exp=int(time.time()) - 3600)).status_code == 401

    def test_jeton_d_un_autre_client_401(self, client_kc):
        assert get_me(client_kc, jeton(azp="tourbieres-spa")).status_code == 401

    def test_jeton_d_un_autre_realm_401(self, client_kc):
        assert get_me(client_kc, jeton(iss="https://keycloak.test/realms/autre")).status_code == 401

    def test_configuration_manquante_503(self, client_kc, app):
        app.config["KEYCLOAK_REALM"] = ""
        assert get_me(client_kc, jeton()).status_code == 503


class TestAcces:
    """L'accès est contrôlé par Keycloak (rôle client `access`), pas ici."""

    def test_jeton_sans_claim_groups_accepte(self, client_kc):
        with patch.object(auth, "organisme_keycloak", return_value=None):
            assert get_me(client_kc, jeton(groups=None)).status_code == 200



class TestIdentite:
    """L'uuid (sub) identifie l'utilisateur ; l'id_role n'est qu'une clé locale."""

    def test_compte_sans_legacy_id_role_recoit_un_id_de_la_sequence(self, client_kc):
        with patch.object(auth, "organisme_keycloak", return_value=None):
            rv = get_me(client_kc, jeton(legacy_id_role=None))
        assert rv.status_code == 200
        id_role = rv.get_json()["id_role"]
        assert id_role >= 1_000_000
        assert str(db.session.get(Role, id_role).uuid_role) == SUB

    def test_utilisateur_retrouve_par_uuid_meme_si_legacy_change(self, client_kc):
        with patch.object(auth, "organisme_keycloak", return_value=None):
            get_me(client_kc, jeton())
            rv = get_me(client_kc, jeton(legacy_id_role=None))
        assert rv.get_json()["id_role"] == ID_ROLE



class TestHeritageUsersHub:
    """Un compte hérité retrouve sa ligne même si son sub n'est pas son uuid UsersHub."""

    @pytest.fixture
    def ligne_rechargee(self, client_kc):
        """Ligne telle que la bascule l'a recopiée : uuid UsersHub, pas le sub."""
        db.session.add(Role(id_role=ID_ROLE, uuid_role=UUID_USERSHUB, identifiant="ancien", active=True))
        db.session.commit()

    def test_rattache_par_legacy_id_role_lu_par_l_admin_api(self, client_kc, ligne_rechargee, monkeypatch):
        monkeypatch.setattr(auth, "attributs_keycloak", lambda sub: {"legacy_id_role": [str(ID_ROLE)]})
        with patch.object(auth, "organisme_keycloak", return_value=None):
            rv = get_me(client_kc, jeton(legacy_id_role=None))
        assert rv.status_code == 200
        assert rv.get_json()["id_role"] == ID_ROLE
        assert str(db.session.get(Role, ID_ROLE).uuid_role) == SUB
        assert Role.query.filter_by(uuid_role=SUB).count() == 1

    def test_rattache_par_uuid_usershub(self, client_kc, ligne_rechargee, monkeypatch):
        monkeypatch.setattr(auth, "attributs_keycloak", lambda sub: {"uuid_role": [UUID_USERSHUB]})
        with patch.object(auth, "organisme_keycloak", return_value=None):
            rv = get_me(client_kc, jeton(legacy_id_role=None))
        assert rv.get_json()["id_role"] == ID_ROLE

    def test_claim_du_jeton_dispense_de_l_admin_api(self, client_kc, ligne_rechargee, monkeypatch):
        admin = MagicMock()
        monkeypatch.setattr(auth, "attributs_keycloak", admin)
        with patch.object(auth, "organisme_keycloak", return_value=None):
            rv = get_me(client_kc, jeton())
        assert rv.get_json()["id_role"] == ID_ROLE
        admin.assert_not_called()

    def test_admin_api_injoignable_refuse_la_premiere_connexion(self, client_kc, monkeypatch):
        def panne(sub):
            raise auth.requests.ConnectionError("refusé")
        monkeypatch.setattr(auth, "attributs_keycloak", panne)
        rv = get_me(client_kc, jeton(legacy_id_role=None))
        assert rv.status_code == 503
        assert Role.query.filter_by(uuid_role=SUB).first() is None


class TestProvisionnement:
    def test_premiere_connexion_cree_utilisateur_et_organisme(self, client_kc):
        with patch.object(auth, "organisme_keycloak", return_value=ORGANISME):
            rv = get_me(client_kc, jeton())
        assert rv.status_code == 200
        assert rv.get_json() == {
            "id_role": ID_ROLE, "identifiant": "jdupont", "prenom_role": "Jean", "nom_role": "Dupont",
            "email": "jean.dupont@test.fr", "id_organisme": ID_ORGANISME, "nom_organisme": "Organisme de test",
        }
        role = db.session.get(Role, ID_ROLE)
        assert str(role.uuid_role) == SUB

    def test_me_rafraichit_le_nom(self, client_kc):
        with patch.object(auth, "organisme_keycloak", return_value=ORGANISME):
            get_me(client_kc, jeton())
            rv = get_me(client_kc, jeton(family_name="Durand"))
        assert rv.get_json()["nom_role"] == "Durand"

    def test_admin_api_en_panne_n_empeche_pas_la_connexion(self, client_kc):
        with patch.object(auth, "organisme_keycloak", side_effect=auth.requests.ConnectionError("refusé")):
            rv = get_me(client_kc, jeton())
        assert rv.status_code == 200
        assert rv.get_json()["id_organisme"] is None

    def test_route_ordinaire_provisionne_sans_appeler_l_admin_api_ensuite(self, client_kc, app):
        """Une fois l'utilisateur connu, une requête ordinaire ne touche pas Keycloak."""
        with patch.object(auth, "organisme_keycloak", return_value=ORGANISME):
            get_me(client_kc, jeton())
        with app.test_request_context(headers={"Authorization": f"Bearer {jeton()}"}), \
                patch.object(auth, "organisme_keycloak") as admin:
            vue = auth.auth_requise(lambda: auth.g.utilisateur.id_role)
            assert vue() == ID_ROLE
            admin.assert_not_called()


class TestOrganismeKeycloak:
    def test_lit_les_attributs_du_groupe_organisme(self, app, monkeypatch):
        monkeypatch.setitem(app.config, "KEYCLOAK_BASE_URL", "https://keycloak.test")
        monkeypatch.setitem(app.config, "KEYCLOAK_REALM", "si-rnf")
        monkeypatch.setitem(app.config, "KEYCLOAK_APP_CLIENT_ID", "ancrage-spa")
        monkeypatch.setitem(app.config, "KEYCLOAK_ADMIN_CLIENT_ID", "ancrage-admin")
        monkeypatch.setitem(app.config, "KEYCLOAK_ADMIN_CLIENT_SECRET", "secret")
        auth.reinitialiser_caches()
        jeton_admin = MagicMock(json=MagicMock(return_value={"access_token": "adm", "expires_in": 300}))
        groupes = MagicMock(json=MagicMock(return_value=[
            {"path": "/applications/ancrage", "attributes": {}},
            {"path": "/organismes/rnf", "name": "rnf",
             "attributes": {"id_organisme": ["12"], "nom_organisme": ["RNF"], "uuid_organisme": ["u-1"]}},
        ]))
        with patch.object(auth.requests, "post", return_value=jeton_admin) as post, \
                patch.object(auth.requests, "get", return_value=groupes) as get:
            assert auth.organisme_keycloak(SUB) == {"id_organisme": 12, "uuid_organisme": "u-1", "nom_organisme": "RNF"}
            auth.organisme_keycloak(SUB)
        # Le jeton du compte de service est réutilisé jusqu'à son échéance.
        assert post.call_count == 1
        assert get.call_args.args[0] == f"https://keycloak.test/admin/realms/si-rnf/users/{SUB}/groups"
        auth.reinitialiser_caches()
