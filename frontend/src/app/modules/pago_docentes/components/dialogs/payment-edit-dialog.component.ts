import { Component, inject, signal } from '@angular/core';
import {
  MAT_DIALOG_DATA,
  MatDialogModule,
  MatDialogRef,
} from '@angular/material/dialog';
import { PaymentCreateFormComponent } from '../payment-create-form/payment-create-form.component';
import type { PaymentCreateForm } from '../../models/payment-form';
import type { PaymentLookups } from '../../models/payment.models';

export interface PaymentEditDialogData {
  form: PaymentCreateForm;
  lookups: PaymentLookups;
  paymentId: number;
}

@Component({
  selector: 'app-payment-edit-dialog',
  imports: [MatDialogModule, PaymentCreateFormComponent],
  template: `
    <mat-dialog-content class="dialog-content">
      <app-payment-create-form
        [form]="data.form"
        [lookups]="data.lookups"
        [editingId]="data.paymentId"
        (started)="error.set('')"
        (saved)="dialogRef.close(true)"
        (failed)="error.set($event)"
        (cancelled)="dialogRef.close(false)"
      />
      @if (error()) {
        <p class="dialog-error" role="alert">{{ error() }}</p>
      }
    </mat-dialog-content>
  `,
  styles: `
    .dialog-content {
      max-height: 88vh;
      padding: 0 8px 8px;
    }

    .dialog-error {
      margin: 0 12px 12px;
      color: #b20f29;
    }
  `,
})
export class PaymentEditDialogComponent {
  readonly data = inject<PaymentEditDialogData>(MAT_DIALOG_DATA);
  readonly error = signal('');
  readonly dialogRef = inject<MatDialogRef<PaymentEditDialogComponent, boolean>>(
    MatDialogRef,
  );
}
