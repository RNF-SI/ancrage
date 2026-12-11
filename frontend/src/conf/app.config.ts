export const AppConfig = {
    "ID_APPLICATION_ANCRAGE":4,
    // Keycloak : realm du SI de RNF, client public propre à Ancrage
    // (Authorization Code + PKCE, cf. core/auth/auth-service.service.ts).
    "KEYCLOAK_URL": "https://keycloak.reserves-naturelles.org",
    "KEYCLOAK_REALM": "si-rnf",
    "KEYCLOAK_CLIENT_ID": "ancrage-spa",
    "appName": "Ancrage",
    "appTitle": "Ancrage Territorial",
    "appSubTitle": "Boîte à outils de diagnostic",
    "creditHeaderImage": "Brebis sur la réserve du Pinail. Photo : A. Menanteau",
    "SEARCH_INPUT": false,
    "SEARCH_ITEMS_ROUTE": "",
    "SEARCH_PREFIXE": "",
    "SEARCH_PLACEHOLDER": "",
    "contact": "ancrage@rnfrance.org",
    "datesFormation":"1er au 3 avril 2026 et 18 au 20 novembre 2026 à Dijon (21)",
    "displayPartners":false,
    "displayFooter":true,
    "menucompte": [
        {
            "texte": "Déconnexion",
            "classFa": "fas" as const,
            "nomFa": "right-from-bracket" as const,
            "lien": "logout"
        },
        {
            "texte":"Mes diagnostics",
            "classFa":"fas" as const,
            "nomFa":"chart-pie" as const,
            "lien":"mes-diagnostics"
        },
    ],
    "menu": [
        {
            "nom":"accueil", 
            "classFa":"fas" as const,
            "nomFa":"house" as const,
            "lien":""
        },{
            "nom":"méthodologie", 
            "classFa":"far" as const,
            "nomFa":"file-lines" as const,
            "lien":"methodologie"
        },
        {
            "nom":"diagnostics",
            "classFa":"fas" as const,
            "nomFa":"chart-pie" as const,
            "lien":"diagnostics-liste"
        },
        {
            "nom":"contacter", 
            "classFa":"far" as const,
            "nomFa":"address-book" as const,
            "lien":"contact"
        },
        {
            "nom":"mentions légales", 
            "classFa":"fas" as const,
            "nomFa":"file-signature" as const,
            "lien":"mentions"
        }
    ]
}