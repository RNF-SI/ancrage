import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';

import { AuthService } from './auth-service.service';

/**
 * Garde de la route `/logout` : déconnecte et renvoie à l'accueil.
 *
 * La déconnexion part vers le point de terminaison OIDC du realm, pour fermer
 * aussi la session Keycloak — sans quoi un nouveau clic sur « se connecter »
 * reconnecterait silencieusement la même personne.
 */
export const logoutLink: CanActivateFn = () => {
  const auth = inject(AuthService);
  if (auth.authenticated) {
    auth.logout();
  }
  return inject(Router).createUrlTree(['/']);
};
