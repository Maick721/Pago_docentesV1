import { Component, inject } from '@angular/core';
import {
  MAT_DIALOG_DATA,
  MatDialogModule,
  MatDialogRef,
} from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import type { TeacherPayment } from '../../models/payment.models';

@Component({
  selector: 'app-payment-delete-dialog',
  imports: [MatButtonModule, MatDialogModule],
  template: `
    <h2 mat-dialog-title>Anular módulo</h2>
    <mat-dialog-content>
      <p>
        ¿Deseas anular el borrador <strong>{{ data.payment.modulo }}</strong>
        de {{ data.payment.docente }}?
      </p>
      <p>El módulo dejará de estar activo, pero su historial se conservará.</p>
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button mat-button type="button" (click)="dialogRef.close(false)">Cancelar</button>
      <button mat-flat-button color="primary" type="button" (click)="dialogRef.close(true)">
        Anular módulo
      </button>
    </mat-dialog-actions>
  `,
})
export class PaymentDeleteDialogComponent {
  readonly data = inject<{ payment: TeacherPayment }>(MAT_DIALOG_DATA);
  readonly dialogRef = inject<MatDialogRef<PaymentDeleteDialogComponent, boolean>>(
    MatDialogRef,
  );
}
