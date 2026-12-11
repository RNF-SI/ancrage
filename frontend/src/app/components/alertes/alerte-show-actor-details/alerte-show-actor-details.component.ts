import { Component, Inject, ChangeDetectionStrategy } from '@angular/core';
import { MatDialogRef, MAT_DIALOG_DATA, MatDialogModule } from '@angular/material/dialog';
import { AlerteSiteComponent } from '../alerte-site/alerte-site.component';

import { MatButtonModule } from '@angular/material/button';
import { Acteur } from '@app/models/acteur.model';
import { Labels } from '@app/utils/labels';

//Alerte pour visualiser les infos supplémentaires : Bouton i sur ligne acteur
@Component({
    selector: 'app-alerte-show-actor-details',
    templateUrl: './alerte-show-actor-details.component.html',
    styleUrls: ['./alerte-show-actor-details.component.css'],
    changeDetection: ChangeDetectionStrategy.Eager,
    imports: [MatDialogModule, MatButtonModule]
})
export class AlerteShowActorDetailsComponent {
  constructor(
      public dialogRef: MatDialogRef<AlerteSiteComponent>,
      @Inject(MAT_DIALOG_DATA) public data: { 
        title: string; 
        actor:Acteur, 
        labels:Labels
        
      }
    ) {}

  close(){
    this.dialogRef.close();
  }
}
