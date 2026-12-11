import { Component, inject, Inject, ChangeDetectionStrategy } from '@angular/core';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { Site } from '@app/models/site.model';

import { SiteService } from '@app/services/sites.service';
import { Diagnostic } from '@app/models/diagnostic.model';
import { Labels } from '@app/utils/labels';

//Alerte à la création ou modification d'un site
@Component({
    selector: 'app-alerte-site',
    templateUrl: './alerte-site.component.html',
    styleUrls: ['./alerte-site.component.css'],
    changeDetection: ChangeDetectionStrategy.Eager,
    imports: [MatDialogModule, MatButtonModule]
})
export class AlerteSiteComponent {
  
  constructor(
    public dialogRef: MatDialogRef<AlerteSiteComponent>,
    @Inject(MAT_DIALOG_DATA) public data: { 
      title: string; 
      message: string; 
      site:Site, 
      labels :Labels,
      diagnostic:Diagnostic,
      previousPage:string;
    }
  ) {}
  
  private siteService = inject(SiteService);

  navigate(path:string,diagnostic:Diagnostic){
    if (path.includes("create")){
      this.data.site.is_creation = true;
    }
    this.siteService.navigateAndCache(path,diagnostic,undefined,true);
    this.dialogRef.close(this.data.site);
  }

  close(){
    this.dialogRef.close();
  }
  
} 