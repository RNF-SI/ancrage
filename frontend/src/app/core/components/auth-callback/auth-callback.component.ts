import { ChangeDetectionStrategy, Component, inject, OnInit, signal } from '@angular/core';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

import { AccesRefuseError, AuthService } from '../../auth/auth-service.service';
import { LoadingSpinnerComponent } from '../loading-spinner/loading-spinner.component';

/**
 * Retour de Keycloak (`/auth/callback`).
 *
 * Échange le code d'autorisation contre les jetons, charge l'utilisateur
 * depuis `/me`, puis renvoie vers la page initialement demandée. Le `state`
 * est vérifié avant tout échange : un code arrivé sans le `state` attendu, ou
 * avec un autre, n'est pas le nôtre.
 */
@Component({
  selector: 'app-auth-callback',
  changeDetection: ChangeDetectionStrategy.Eager,
  imports: [LoadingSpinnerComponent, RouterLink],
  template: `
    <div class="callback">
      @if (!erreur()) {
        <p>Connexion en cours…</p>
        <app-loading-spinner />
      } @else {
        <p class="erreur">{{ erreur() }}</p>
        @if (nonRattache()) {
          <p>Si le problème persiste, écrivez-nous depuis la page <a routerLink="/contact">Contact</a>.</p>
          <p><a href="" (click)="changerDeCompte($event)">Se connecter avec un autre compte</a></p>
        }
        <p><a routerLink="/">Revenir à l'accueil</a></p>
      }
    </div>
  `,
  styles: `
    .callback { text-align: center; margin: 4rem auto; max-width: 40rem; }
    .erreur { font-weight: bold; }
  `,
})
export class AuthCallbackComponent implements OnInit {
  private route = inject(ActivatedRoute);
  private router = inject(Router);
  private auth = inject(AuthService);

  erreur = signal<string | null>(null);
  nonRattache = signal(false);
  /** Gardé pour fermer la session Keycloak quand le compte n'est pas rattaché. */
  private idToken: string | null = null;

  ngOnInit(): void {
    const params = this.route.snapshot.queryParamMap;
    const code = params.get('code');
    const state = params.get('state');
    const expected = this.auth.expectedState();

    if (params.get('error')) {
      this.echec('La connexion a été refusée ou interrompue.');
      return;
    }
    if (!code) {
      this.echec('Réponse de connexion incomplète.');
      return;
    }
    if (!expected || state !== expected) {
      this.echec('Réponse de connexion inattendue.');
      return;
    }

    const cible = this.auth.consumePostLoginTarget();
    try {
      this.auth.handleOAuthCallback(code).subscribe({
        next: () => this.router.navigateByUrl(cible),
        error: (err: unknown) => {
          // L'accès lui-même est filtré par Keycloak (rôle client `access`) :
          // un 403 ici signifie un compte authentifié que l'API ne sait pas
          // rattacher à un id_role (claim legacy_id_role absent).
          if (err instanceof AccesRefuseError) {
            this.idToken = localStorage.getItem('tk_id_token');
            this.nonRattache.set(true);
            this.echec("Votre compte n'a pas pu être rattaché à Ancrage.");
          } else {
            this.echec('La session n’a pas pu être ouverte.');
          }
        },
      });
    } catch {
      this.echec('La session n’a pas pu être ouverte.');
    }
  }

  /** Ferme aussi la session Keycloak, sans quoi le même compte reviendrait. */
  changerDeCompte(event: Event): void {
    event.preventDefault();
    this.auth.logout(this.idToken);
  }

  /** Message à l'écran plutôt que page blanche, et session locale nettoyée. */
  private echec(message: string): void {
    this.auth.clearSession();
    this.erreur.set(message);
  }
}
