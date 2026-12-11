/**
 * Utilisateur connecté, tel que le renvoie la route `/me` de l'API.
 *
 * `id_role` est l'identifiant historique d'UsersHub (attribut Keycloak
 * `legacy_id_role`) : c'est lui que portent created_by / modified_by, et que
 * les composants comparent pour accorder les droits d'édition.
 */
export interface User {
  id_role: number;
  identifiant: string;
  prenom_role: string;
  nom_role: string;
  email: string;
  id_organisme: number | null;
  nom_organisme: string | null;
}
