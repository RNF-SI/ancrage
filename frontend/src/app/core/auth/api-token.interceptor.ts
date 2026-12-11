import { HttpInterceptorFn, HttpRequest } from '@angular/common/http';
import { inject } from '@angular/core';
import { throwError } from 'rxjs';
import { catchError, switchMap } from 'rxjs/operators';

import { environment } from 'src/environments/environment';
import { AuthService } from './auth-service.service';

const avecJeton = (request: HttpRequest<unknown>) => {
  const access = localStorage.getItem('access_token');
  return access ? request.clone({ setHeaders: { Authorization: `Bearer ${access}` } }) : request;
};

/**
 * Porte le jeton d'accès Keycloak sur les appels à l'API d'Ancrage.
 *
 * Seules les requêtes vers `environment.flask_server` sont touchées : les
 * appels au point de terminaison de jetons de Keycloak passent par le même
 * `HttpClient`, et un en-tête `Authorization` y ferait échouer l'échange du
 * code. Le jeton est rafraîchi au besoin avant l'envoi.
 */
export const apiTokenInterceptor: HttpInterceptorFn = (request, next) => {
  const racine = (environment.flask_server || '').replace(/\/$/, '');
  const authService = inject(AuthService);
  if (!racine || !request.url.startsWith(racine) || !authService.authenticated) {
    return next(request);
  }

  return authService.ensureFreshToken().pipe(
    switchMap(() => next(avecJeton(request))),
    catchError((err: { status?: number }) => {
      // Un 401 malgré un jeton jugé frais : l'horloge locale ou le realm ont
      // bougé. Une seule nouvelle tentative, après rafraîchissement.
      if (err?.status === 401 && authService.hasRefreshTokenValid()) {
        return authService.refreshAccessToken().pipe(
          switchMap((ok) => (ok ? next(avecJeton(request)) : throwError(() => err)))
        );
      }
      return throwError(() => err);
    })
  );
};
