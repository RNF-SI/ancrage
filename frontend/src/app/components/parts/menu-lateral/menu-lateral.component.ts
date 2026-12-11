
import { Component, Input, ChangeDetectionStrategy } from '@angular/core';
import { Nomenclature } from '@app/models/nomenclature.model';
import { MatExpansionModule } from '@angular/material/expansion';
import { MatListModule } from '@angular/material/list';

//Menu latéral des questions
@Component({
    selector: 'app-menu-lateral',
    templateUrl: './menu-lateral.component.html',
    styleUrls: ['./menu-lateral.component.css'],
    changeDetection: ChangeDetectionStrategy.Eager,
    imports: [MatExpansionModule, MatListModule]
})

export class MenuLateralComponent{
 
  @Input() themes:Nomenclature[]=[];
  //positionne le défilement sur la question
  scrollToQuestion(id: number) {
    const el = document.getElementById('question-' + id);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }

}
