import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { of } from 'rxjs';
import { map, switchMap } from 'rxjs/operators';

import { AuthService } from './auth-service.service';

/**
 * Garde de la route `/login`, qui remplace le `LazyDialogLoader` du socle.
 *
 * La saisie des identifiants a lieu sur Keycloak : la route n'est jamais
 * activée, elle déclenche la redirection — ou renvoie à l'accueil celui qui
 * est déjà connecté.
 */
export const loginRedirect: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);
  return auth.restoreSession().pipe(
    switchMap((ok) => {
      if (ok) {
        return of(router.createUrlTree(['/']));
      }
      // Ne pas passer /login comme cible : le retour relancerait ce garde en
      // boucle après le passage par Keycloak.
      return auth.beginKeycloakLogin$().pipe(map(() => false));
    })
  );
};
