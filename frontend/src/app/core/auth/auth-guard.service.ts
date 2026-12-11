import { inject } from '@angular/core';
import { CanActivateFn } from '@angular/router';
import { of } from 'rxjs';
import { map, switchMap } from 'rxjs/operators';

import { AuthService } from './auth-service.service';

/**
 * Garde des routes qui exigent une session.
 *
 * Il n'y a plus de formulaire de connexion à ouvrir : on renvoie directement
 * vers Keycloak, en lui confiant l'URL demandée pour y revenir ensuite.
 */
export const authGuard: CanActivateFn = (_route, state) => {
  const authService = inject(AuthService);
  return authService.restoreSession().pipe(
    switchMap((ok) => {
      if (ok && authService.getCurrentUser()) {
        return of(true);
      }
      return authService.beginKeycloakLogin$(state.url).pipe(map(() => false));
    })
  );
};
