import { HttpClient, HttpHeaders } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { from, Observable, of } from 'rxjs';
import { catchError, finalize, map, shareReplay, switchMap, tap } from 'rxjs/operators';

import { AppConfig } from 'src/conf/app.config';
import { environment } from 'src/environments/environment';
import { User } from './user.model';

const LS_ACCESS = 'access_token';
const LS_ID = 'tk_id_token';
const LS_EXPIRES = 'expires_at';
const LS_REFRESH = 'refresh_token';
const LS_REFRESH_EXPIRES = 'refresh_expires_at';
const LS_CURRENT_USER = 'current_user';

const SS_VERIFIER = 'pkce_code_verifier';
const SS_STATE = 'oidc_state';
const SS_REDIRECT = 'post_login_redirect';

/** L'API n'a pas pu rattacher le compte à un id_role (403 sur /me). */
export class AccesRefuseError extends Error {}

/**
 * Authentification OIDC contre Keycloak, en Authorization Code + PKCE,
 * reprise de tourbières.
 *
 * Le client `ancrage-spa` est **public** : l'échange du code se fait ici,
 * dans le navigateur, et le code de vérification (PKCE, S256) remplace le
 * secret client. L'API valide les jetons et n'a aucune route de connexion.
 *
 * Différence avec tourbières : Ancrage rattache ses données à l'`id_role`
 * historique d'UsersHub. Après l'échange du code, `/me` le fournit — et
 * enregistre au passage l'utilisateur côté API. C'est cette réponse, et non
 * l'`id_token`, que renvoie `getCurrentUser()`.
 */
@Injectable({
  providedIn: 'root',
})
export class AuthService {
  private http = inject(HttpClient);
  private restoreInFlight: Observable<boolean> | null = null;
  /**
   * `/me` déjà appelé depuis le chargement de l'application. L'utilisateur
   * gardé en `localStorage` peut dater d'une session précédente (nom,
   * organisme, et même id_role quand le compte a été rattaché à sa ligne
   * UsersHub entre-temps) : on le recharge une fois par démarrage.
   */
  private utilisateurAJour = false;

  private get kc() {
    return {
      keycloakUrl: AppConfig.KEYCLOAK_URL.replace(/\/$/, ''),
      realm: AppConfig.KEYCLOAK_REALM,
      clientId: AppConfig.KEYCLOAK_CLIENT_ID,
    };
  }

  private get oidcUrl(): string {
    const { keycloakUrl, realm } = this.kc;
    return `${keycloakUrl}/realms/${realm}/protocol/openid-connect`;
  }

  /** URI de retour, déclarée telle quelle dans le client Keycloak. */
  private get redirectUri(): string {
    return `${window.location.origin}/auth/callback`;
  }

  /**
   * Évite la boucle OIDC : ne pas renvoyer vers /login ni /auth/callback ni
   * /logout après la connexion.
   */
  normalizeReturnUrl(returnUrl?: string | null): string | null {
    if (returnUrl == null || !String(returnUrl).trim()) {
      return null;
    }
    const path = String(returnUrl).split('?')[0].split('#')[0];
    const blocked = ['/login', '/logout', '/auth/callback'];
    if (blocked.some((b) => path === b || path.startsWith(`${b}/`))) {
      return null;
    }
    if (path === '/' || path === '') {
      return null;
    }
    return returnUrl;
  }

  /** Cible après le callback : toujours une route sûre. */
  safePostLoginTarget(stored: string | null): string {
    return this.normalizeReturnUrl(stored) || '/';
  }

  /**
   * Lance la redirection vers Keycloak.
   *
   * La promesse ne se résout qu'après avoir posé `window.location` : le code
   * de vérification PKCE est produit par `crypto.subtle`, qui est asynchrone.
   */
  async beginKeycloakLogin(returnUrl?: string): Promise<void> {
    const safe = this.normalizeReturnUrl(returnUrl);
    if (safe) {
      sessionStorage.setItem(SS_REDIRECT, safe);
    } else {
      sessionStorage.removeItem(SS_REDIRECT);
    }

    const verifier = this.randomUrlSafeString(64);
    const state = this.randomUrlSafeString(16);
    const challenge = await this.sha256Base64Url(verifier);

    // sessionStorage et non localStorage : le code de vérification ne vaut que
    // pour cet onglet et cette tentative de connexion.
    sessionStorage.setItem(SS_VERIFIER, verifier);
    sessionStorage.setItem(SS_STATE, state);

    const params = new URLSearchParams({
      client_id: this.kc.clientId,
      redirect_uri: this.redirectUri,
      response_type: 'code',
      scope: 'openid profile email',
      state,
      code_challenge: challenge,
      code_challenge_method: 'S256',
    });
    window.location.href = `${this.oidcUrl}/auth?${params.toString()}`;
  }

  /** Démarre la connexion en Observable, pour les gardes de route. */
  beginKeycloakLogin$(returnUrl?: string): Observable<void> {
    return from(this.beginKeycloakLogin(returnUrl));
  }

  /** `state` attendu au retour de Keycloak, pour écarter un code injecté. */
  expectedState(): string | null {
    return sessionStorage.getItem(SS_STATE);
  }

  /** Cible mémorisée avant le départ vers Keycloak, consommée une fois. */
  consumePostLoginTarget(): string {
    const cible = this.safePostLoginTarget(sessionStorage.getItem(SS_REDIRECT));
    sessionStorage.removeItem(SS_REDIRECT);
    return cible;
  }

  /**
   * Échange le code d'autorisation contre les jetons, puis charge
   * l'utilisateur depuis `/me`.
   *
   * Le code de vérification est consommé dans tous les cas : un code
   * d'autorisation ne sert qu'une fois, le garder n'aiderait qu'un rejeu.
   * Émet une `AccesRefuseError` si l'API refuse ce compte (403).
   */
  handleOAuthCallback(code: string): Observable<User> {
    const verifier = sessionStorage.getItem(SS_VERIFIER);
    sessionStorage.removeItem(SS_VERIFIER);
    sessionStorage.removeItem(SS_STATE);

    if (!verifier) {
      throw new Error('code de vérification PKCE absent');
    }

    const body = new URLSearchParams({
      grant_type: 'authorization_code',
      client_id: this.kc.clientId,
      code,
      redirect_uri: this.redirectUri,
      code_verifier: verifier,
    });

    return this.postToken(body).pipe(
      tap((tokens) => this.storeTokens(tokens)),
      switchMap(() => this.chargerUtilisateur())
    );
  }

  /** Charge l'utilisateur depuis l'API et le mémorise. */
  chargerUtilisateur(): Observable<User> {
    return this.http.get<User>(`${environment.flask_server}me`).pipe(
      tap((user) => {
        localStorage.setItem(LS_CURRENT_USER, JSON.stringify(user));
        this.utilisateurAJour = true;
      }),
      catchError((err: { status?: number }) => {
        if (err?.status === 403) {
          throw new AccesRefuseError('compte non rattaché à Ancrage');
        }
        throw err;
      })
    );
  }

  private postToken(body: URLSearchParams): Observable<Record<string, unknown>> {
    const headers = new HttpHeaders({ 'Content-Type': 'application/x-www-form-urlencoded' });
    return this.http.post<Record<string, unknown>>(`${this.oidcUrl}/token`, body.toString(), { headers });
  }

  private storeTokens(tokens: Record<string, unknown>): void {
    const access = tokens['access_token'] as string;
    const idToken = tokens['id_token'] as string;
    const refresh = tokens['refresh_token'] as string;
    const exp = this.accessDeadline(access, tokens['expires_in']);
    const refreshExp = tokens['refresh_expires_in']
      ? String(Date.now() + Number(tokens['refresh_expires_in']) * 1000)
      : '';

    if (access) {
      localStorage.setItem(LS_ACCESS, access);
    }
    if (idToken) {
      localStorage.setItem(LS_ID, idToken);
    }
    if (refresh) {
      localStorage.setItem(LS_REFRESH, refresh);
    }
    if (exp) {
      localStorage.setItem(LS_EXPIRES, exp);
    }
    if (refreshExp) {
      localStorage.setItem(LS_REFRESH_EXPIRES, refreshExp);
    }
  }

  private parseMs(key: string): number {
    const raw = localStorage.getItem(key);
    if (!raw) {
      return 0;
    }
    const n = Number(raw);
    return Number.isFinite(n) ? n : 0;
  }

  isAccessTokenExpired(skewSec = 20): boolean {
    if (!localStorage.getItem(LS_ACCESS)) {
      return true;
    }
    const exp = this.parseMs(LS_EXPIRES);
    if (!exp) {
      return true;
    }
    return Date.now() + skewSec * 1000 >= exp;
  }

  hasRefreshTokenValid(skewSec = 20): boolean {
    if (!localStorage.getItem(LS_REFRESH)) {
      return false;
    }
    const exp = this.parseMs(LS_REFRESH_EXPIRES);
    if (!exp) {
      // Expiration non fournie : on tente quand même le rafraîchissement.
      return true;
    }
    return Date.now() + skewSec * 1000 < exp;
  }

  refreshAccessToken(): Observable<boolean> {
    const refresh = localStorage.getItem(LS_REFRESH);
    if (!refresh || !this.hasRefreshTokenValid()) {
      this.cleanLocalStorage();
      return of(false);
    }
    const body = new URLSearchParams({
      grant_type: 'refresh_token',
      client_id: this.kc.clientId,
      refresh_token: refresh,
    });
    return this.postToken(body).pipe(
      tap((tokens) => this.storeTokens(tokens)),
      map(() => true),
      catchError(() => {
        this.cleanLocalStorage();
        return of(false);
      })
    );
  }

  ensureFreshToken(): Observable<boolean> {
    if (!this.isAccessTokenExpired()) {
      return of(true);
    }
    return this.refreshAccessToken();
  }

  /**
   * Restaure la session locale après un rechargement de page.
   *
   * Mutualisée : le garde de route et le bandeau de navigation la demandent
   * tous deux au démarrage, et deux rafraîchissements concurrents useraient le
   * jeton de rafraîchissement l'un de l'autre.
   */
  restoreSession(): Observable<boolean> {
    if (!this.restoreInFlight) {
      this.restoreInFlight = this.doRestoreSession().pipe(
        shareReplay(1),
        finalize(() => {
          this.restoreInFlight = null;
        })
      );
    }
    return this.restoreInFlight;
  }

  private doRestoreSession(): Observable<boolean> {
    const hasAccess = !!localStorage.getItem(LS_ACCESS);
    const hasRefresh = !!localStorage.getItem(LS_REFRESH);
    if (!hasAccess && !hasRefresh) {
      return of(false);
    }
    const jetons$ = this.isAccessTokenExpired() ? this.refreshAccessToken() : of(true);
    return jetons$.pipe(
      switchMap((ok) => {
        if (!ok) {
          return of(false);
        }
        if (this.utilisateurAJour && localStorage.getItem(LS_CURRENT_USER)) {
          return of(true);
        }
        // Premier passage depuis le chargement : l'utilisateur mémorisé peut
        // être périmé, on le recharge depuis l'API.
        return this.chargerUtilisateur().pipe(
          map(() => true),
          catchError((err: { status?: number }) => {
            // Une panne passagère de l'API ne déconnecte pas : on garde
            // l'utilisateur mémorisé s'il y en a un. Un refus, si.
            const refus = err instanceof AccesRefuseError || err?.status === 401;
            if (!refus && localStorage.getItem(LS_CURRENT_USER)) {
              return of(true);
            }
            this.cleanLocalStorage();
            return of(false);
          })
        );
      })
    );
  }

  public get authenticated(): boolean {
    const hasAccess = !!localStorage.getItem(LS_ACCESS);
    const hasRefresh = !!localStorage.getItem(LS_REFRESH);
    if (!hasAccess && !hasRefresh) {
      return false;
    }
    if (this.hasRefreshTokenValid()) {
      return true;
    }
    return !this.isAccessTokenExpired();
  }

  /**
   * Utilisateur connecté, tel que `/me` l'a renvoyé.
   *
   * L'instantané de `localStorage` survit à la disparition des jetons (session
   * expirée, onglet rouvert longtemps après). Sans ce garde, l'interface
   * croirait l'utilisateur connecté alors qu'aucune session n'existe : on en
   * profite pour purger le résidu.
   */
  getCurrentUser(): User | null {
    if (!this.authenticated) {
      if (localStorage.getItem(LS_CURRENT_USER)) {
        this.cleanLocalStorage();
      }
      return null;
    }
    const raw = localStorage.getItem(LS_CURRENT_USER);
    if (!raw) {
      return null;
    }
    try {
      return JSON.parse(raw) as User;
    } catch {
      localStorage.removeItem(LS_CURRENT_USER);
      return null;
    }
  }

  /** Ferme la session locale et celle de Keycloak. */
  logout(idTokenHint?: string | null): void {
    const idToken = idTokenHint || localStorage.getItem(LS_ID) || '';
    const target = `${window.location.origin}/`;
    this.cleanLocalStorage();

    const params = new URLSearchParams();
    // Paramètre OIDC des Keycloak récents…
    params.set('post_logout_redirect_uri', target);
    // …et compatibilité avec les comportements plus anciens.
    params.set('redirect_uri', target);
    params.set('client_id', this.kc.clientId);
    if (idToken) {
      params.set('id_token_hint', idToken);
    }
    window.location.href = `${this.oidcUrl}/logout?${params.toString()}`;
  }

  /** Efface la session locale sans passer par Keycloak. */
  clearSession(): void {
    this.cleanLocalStorage();
  }

  private cleanLocalStorage(): void {
    localStorage.removeItem(LS_CURRENT_USER);
    localStorage.removeItem(LS_ID);
    localStorage.removeItem(LS_ACCESS);
    localStorage.removeItem(LS_EXPIRES);
    localStorage.removeItem(LS_REFRESH);
    localStorage.removeItem(LS_REFRESH_EXPIRES);
  }

  /**
   * Échéance réelle du jeton d'accès, lue dans sa charge utile.
   *
   * Se fier au seul `expires_in` masque un jeton émis déjà périmé : le client
   * le croit frais, l'envoie, et l'API le rejette. L'`exp` du jeton, lui, est
   * exactement ce que l'API vérifiera.
   */
  private accessDeadline(token: string, expiresIn: unknown): string {
    const claims = this.jwtPayload(token);
    const exp = claims && typeof claims['exp'] === 'number' ? (claims['exp'] as number) * 1000 : null;
    if (exp) {
      return String(exp);
    }
    return expiresIn ? String(Date.now() + Number(expiresIn) * 1000) : '';
  }

  private jwtPayload(token: string): Record<string, unknown> | null {
    try {
      const part = (token || '').split('.')[1];
      if (!part) {
        return null;
      }
      const base64 = part.replace(/-/g, '+').replace(/_/g, '/');
      const json = atob(base64 + '==='.slice((base64.length + 3) % 4));
      // Les revendications sont en UTF-8 ; `atob` rend des octets.
      const text = decodeURIComponent(
        Array.from(json, (c) => '%' + c.charCodeAt(0).toString(16).padStart(2, '0')).join('')
      );
      return JSON.parse(text) as Record<string, unknown>;
    } catch {
      return null;
    }
  }

  private randomUrlSafeString(byteLength: number): string {
    const bytes = new Uint8Array(byteLength);
    crypto.getRandomValues(bytes);
    return this.base64UrlEncode(bytes);
  }

  private async sha256Base64Url(value: string): Promise<string> {
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(value));
    return this.base64UrlEncode(new Uint8Array(digest));
  }

  private base64UrlEncode(bytes: Uint8Array): string {
    let binary = '';
    bytes.forEach((b) => (binary += String.fromCharCode(b)));
    return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }
}
