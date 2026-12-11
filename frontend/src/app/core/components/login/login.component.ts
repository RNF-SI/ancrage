import { ChangeDetectionStrategy, Component } from '@angular/core';

import { LoadingSpinnerComponent } from '../loading-spinner/loading-spinner.component';

/**
 * Page `/login`.
 *
 * La saisie des identifiants a lieu sur Keycloak : le garde `loginRedirect`
 * redirige avant que la route ne s'active, et ce composant ne s'affiche que le
 * temps du départ.
 */
@Component({
  selector: 'pnx-login',
  changeDetection: ChangeDetectionStrategy.Eager,
  imports: [LoadingSpinnerComponent],
  template: `
    <div class="redirection">
      <p>Redirection vers la page de connexion…</p>
      <app-loading-spinner />
    </div>
  `,
  styles: `.redirection { text-align: center; margin: 4rem auto; }`,
})
export class LoginComponent {}
