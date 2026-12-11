import { Observable } from 'rxjs';
import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Mail } from '@app/models/mail.model';
import { environment } from 'src/environments/environment';

/** Réponse de la route /mail/send, qui ouvre le ticket Zammad côté serveur. */
export interface ReponseContact {
  message: string;
  /** Numéro du ticket Zammad, quand l'API le renvoie. */
  ticketNumber?: string;
}

@Injectable({
  providedIn: 'root'
})
export class MailService {

  private BASE_URL = environment.flask_server+'mail';
  private http = inject(HttpClient);

  // Envoie le formulaire de contact : le serveur ouvre un ticket Zammad.
  // Le jeton Zammad ne transite jamais par le navigateur.
  sendMail(mail:Mail):Observable<ReponseContact>{
    // Jeton lu à l'envoi : le service est un singleton créé avant une
    // éventuelle connexion.
    const token = localStorage.getItem('tk_id_token');
    return this.http.post<ReponseContact>(this.BASE_URL + '/send', mail.toJson(),{
      headers: { Authorization: `Bearer ${token}` }
    });
  }

}
