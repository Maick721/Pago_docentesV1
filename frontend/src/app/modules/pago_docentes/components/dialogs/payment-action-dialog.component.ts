import { Component, inject, signal } from '@angular/core';
import {
  MAT_DIALOG_DATA,
  MatDialogModule,
  MatDialogRef,
} from '@angular/material/dialog';
import { PaymentActionComponent } from '../payment-action/payment-action.component';
import type { PaymentActionType } from '../../models/payment-action';
import type { TeacherPayment } from '../../models/payment.models';

export interface PaymentActionDialogData {
  payment: TeacherPayment;
  action: PaymentActionType;
}

export interface PaymentActionDialogResult {
  action: PaymentActionType;
  message: string;
}

@Component({
  selector: 'app-payment-action-dialog',
  imports: [MatDialogModule, PaymentActionComponent],
  template: `
    <mat-dialog-content class="dialog-content">
      <app-payment-action
        [payment]="data.payment"
        [action]="data.action"
        (started)="error.set('')"
        (completed)="complete($event)"
        (failed)="error.set($event)"
        (cancelled)="dialogRef.close()"
      />
      @if (error()) {
        <p class="dialog-error" role="alert">{{ error() }}</p>
      }
    </mat-dialog-content>
  `,
  styles: `
    .dialog-content {
      max-height: 88vh;
      margin: 0;
      padding: 0 24px 20px;
    }

    .dialog-error {
      margin: 0 12px 12px;
      color: #b20f29;
    }
  `,
})
export class PaymentActionDialogComponent {
  readonly data = inject<PaymentActionDialogData>(MAT_DIALOG_DATA);
  readonly error = signal('');
  readonly dialogRef = inject<
    MatDialogRef<PaymentActionDialogComponent, PaymentActionDialogResult>
  >(MatDialogRef);

  protected complete(message: string): void {
    this.dialogRef.close({ action: this.data.action, message });
  }
}
