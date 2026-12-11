"""Formulaire de contact : ouverture d'un ticket Zammad (route /mail/send).

conftest.py ne neutralise pas check_auth : la vue est appelée sans son
décorateur, via __wrapped__, dans un contexte de requête. reCAPTCHA et Zammad
sont simulés, aucun appel réseau n'est fait.
"""
from unittest.mock import patch, MagicMock

import pytest
import requests

from routes.mail import send_mail

CONFIG_ZAMMAD = {
    "ZAMMAD_URL": "https://zammad.test/",
    "ZAMMAD_TOKEN": "jeton-test",
    "ZAMMAD_GROUP": "Support Ancrage",
    "RECAPTCHA_SECRET_KEY": "secret-test",
}

FORMULAIRE = {
    "token": "captcha-test",
    "expediteur": "Jean.Dupont@Test.fr",
    "nom": "Jean Dupont",
    "objet": "Question sur un diagnostic",
    "message": "Bonjour, ceci est un message de test.",
}


def reponse(json=None, ok=True, status=200):
    r = MagicMock()
    r.ok = ok
    r.status_code = status
    r.json.return_value = json or {}
    r.text = "détail Zammad"
    return r


CAPTCHA_OK = reponse({"success": True, "score": 0.9})


@pytest.fixture
def envoyer(app, monkeypatch):
    """Appelle la vue avec la configuration Zammad de test et le corps donné."""
    for cle, valeur in CONFIG_ZAMMAD.items():
        monkeypatch.setitem(app.config, cle, valeur)

    def _envoyer(corps):
        with app.test_request_context("/mail/send", method="POST", json=corps):
            rv = send_mail.__wrapped__()
            return rv if isinstance(rv, tuple) else (rv, rv.status_code)

    return _envoyer


class TestContactZammad:
    def test_cree_le_ticket_dans_le_groupe_configure(self, envoyer):
        with patch("routes.mail.requests.post",
                   side_effect=[CAPTCHA_OK, reponse({"number": "42001"})]) as post:
            rv, code = envoyer(FORMULAIRE)

        assert code == 200
        assert rv.get_json() == {"message": "Message envoyé avec succès", "ticketNumber": "42001"}

        url, = post.call_args_list[1].args
        appel = post.call_args_list[1].kwargs
        assert url == "https://zammad.test/api/v1/tickets"
        assert appel["headers"]["Authorization"] == "Token token=jeton-test"
        ticket = appel["json"]
        assert ticket["group"] == "Support Ancrage"
        assert ticket["title"] == "[Ancrage] Question sur un diagnostic — Jean Dupont"
        assert ticket["customer_id"] == "guess:jean.dupont@test.fr"
        assert ticket["article"]["sender"] == "Customer"
        assert ticket["article"]["type"] == "web"
        assert ticket["article"]["reply_to"] == "jean.dupont@test.fr"
        assert "Bonjour, ceci est un message de test." in ticket["article"]["body"]

    def test_configuration_incomplete_refuse_sans_appel(self, envoyer, app):
        app.config["ZAMMAD_TOKEN"] = ""
        with patch("routes.mail.requests.post") as post:
            _, code = envoyer(FORMULAIRE)
        assert code == 500
        post.assert_not_called()

    def test_captcha_refuse_pas_de_ticket(self, envoyer):
        with patch("routes.mail.requests.post",
                   return_value=reponse({"success": True, "score": 0.1})) as post:
            _, code = envoyer(FORMULAIRE)
        assert code == 403
        assert post.call_count == 1

    def test_adresse_invalide(self, envoyer):
        with patch("routes.mail.requests.post", return_value=CAPTCHA_OK) as post:
            _, code = envoyer({**FORMULAIRE, "expediteur": "pas-une-adresse"})
        assert code == 400
        assert post.call_count == 1

    def test_refus_de_zammad_donne_502_sans_detail(self, envoyer):
        with patch("routes.mail.requests.post",
                   side_effect=[CAPTCHA_OK, reponse(ok=False, status=403)]):
            rv, code = envoyer(FORMULAIRE)
        assert code == 502
        assert "Zammad" not in rv.get_json()["error"]

    def test_zammad_injoignable_donne_502(self, envoyer):
        with patch("routes.mail.requests.post",
                   side_effect=[CAPTCHA_OK, requests.ConnectionError("refusé")]):
            _, code = envoyer(FORMULAIRE)
        assert code == 502
