import re

from flask import request, jsonify
from routes import bp,current_app
import requests
from configs.logger_config import logger
from pypnusershub.decorators import check_auth


@bp.route("/mail/send", methods=["POST"])
@check_auth(1)
def send_mail():
    """Ouvre un ticket Zammad depuis le formulaire de contact, sur le modèle de SOCLE.

    Le jeton d'API Zammad et la clé secrète reCAPTCHA ne quittent jamais le
    serveur : le frontend ne connaît que cette route.
    """
    config = current_app.config
    zammad_url = (config.get("ZAMMAD_URL") or "").rstrip("/")
    zammad_token = config.get("ZAMMAD_TOKEN")
    zammad_groupe = config.get("ZAMMAD_GROUP")
    secret = config.get("RECAPTCHA_SECRET_KEY")

    # Échoue volontairement fermée : sans configuration complète, on refuse
    # plutôt que d'ouvrir un ticket sans vérification anti-robot.
    if not zammad_url or not zammad_token or not zammad_groupe or not secret:
        logger.error("Configuration incomplète : ZAMMAD_URL, ZAMMAD_TOKEN, ZAMMAD_GROUP ou RECAPTCHA_SECRET_KEY absent.")
        return jsonify({"error": "Le service de contact n'est pas configuré"}), 500

    data = request.get_json(silent=True) or {}

    token = data.get("token")
    if not token:
        logger.error("Token captcha manquant")
        return jsonify({"error": "Token captcha manquant"}), 400

    try:
        response = requests.post(
            "https://www.google.com/recaptcha/api/siteverify",
            data={"secret": secret, "response": token},
            timeout=5
        )
        result = response.json()
    except Exception as e:
        logger.error(f"Erreur appel reCAPTCHA: {e}")
        return jsonify({"error": "Vérification reCAPTCHA impossible"}), 500

    if not result.get("success") or result.get("score", 0) < 0.5:
        return jsonify({"error": "Échec reCAPTCHA"}), 403

    nom = (data.get("nom") or "").strip()[:120]
    expediteur = (data.get("expediteur") or "").strip().lower()[:254]
    objet = (data.get("objet") or "").strip()[:200]
    message = (data.get("message") or "").strip()[:4000]

    # Validation volontairement souple : écarter les saisies qui n'ont aucune
    # chance d'être valides, sans réimplémenter la RFC 5322.
    if not nom or not objet or not message or not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$", expediteur):
        return jsonify({"error": "Formulaire incomplet ou invalide"}), 400

    # Corps en texte brut : lisible dans Zammad comme dans la notification par
    # courriel, et aucun risque d'injection HTML.
    corps = "\n".join([
        f"Nom : {nom}",
        f"Adresse : {expediteur}",
        f"Objet : {objet}",
        "",
        message,
        "",
        "— Envoyé depuis le formulaire de contact d'Ancrage.",
    ])

    try:
        reponse = requests.post(
            f"{zammad_url}/api/v1/tickets",
            headers={
                "Authorization": f"Token token={zammad_token}",
                "Content-Type": "application/json",
            },
            json={
                "title": f"[Ancrage] {objet} — {nom}",
                "group": zammad_groupe,
                # Zammad crée l'utilisateur à la volée s'il ne connaît pas
                # l'adresse, ce qui rattache l'échange au bon demandeur.
                "customer_id": f"guess:{expediteur}",
                "article": {
                    "subject": objet,
                    # Pas de type « email » : Zammad exigerait alors un
                    # destinataire et refuserait en 422 (constaté sur SOCLE).
                    "type": "web",
                    # sender « Customer » attribue l'article au demandeur et non
                    # à l'agent du jeton. Sans lui, « Répondre » ne retrouve pas
                    # l'adresse à qui écrire.
                    "sender": "Customer",
                    "from": f"{nom} <{expediteur}>",
                    "reply_to": expediteur,
                    "body": corps,
                    "internal": False,
                    "content_type": "text/plain",
                },
            },
            timeout=15,
        )
    except requests.RequestException as e:
        logger.error(f"Zammad injoignable : {e}")
        return jsonify({"error": "Erreur lors de l'envoi du message"}), 502

    if not reponse.ok:
        # Le détail reste côté serveur : la réponse de Zammad peut contenir
        # des informations internes.
        logger.error(f"Zammad a refusé la création du ticket ({reponse.status_code}) : {reponse.text}")
        return jsonify({"error": "Erreur lors de l'envoi du message"}), 502

    numero = (reponse.json() or {}).get("number")
    return jsonify({"message": "Message envoyé avec succès", "ticketNumber": numero}), 200
