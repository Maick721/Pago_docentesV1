import { Component, input, output } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import type { PaymentActionType } from '../../models/payment-action';
import type { PaymentStatus, TeacherPayment } from '../../models/payment.models';

@Component({
  selector: 'app-payment-list',
  imports: [MatButtonModule, MatProgressSpinnerModule],
  templateUrl: './payment-list.component.html',
  styleUrl: './payment-list.component.scss',
})
export class PaymentListComponent {
  readonly loading = input.required<boolean>();
  readonly payments = input.required<TeacherPayment[]>();
  readonly total = input.required<number>();
  readonly page = input.required<number>();
  readonly pageSize = input.required<number>();
  readonly actionRequested = output<{ payment: TeacherPayment; action: PaymentActionType }>();
  readonly editRequested = output<TeacherPayment>();
  readonly deleteRequested = output<TeacherPayment>();
  readonly receiptRequested = output<TeacherPayment>();
  readonly historyRequested = output<TeacherPayment>();
  readonly detailsRequested = output<TeacherPayment>();
  readonly pageChanged = output<number>();
  readonly canEditModules = input.required<boolean>();
  readonly canDeleteModules = input.required<boolean>();
  readonly canMarkReady = input.required<boolean>();
  readonly canApprovePayments = input.required<boolean>();
  readonly canRejectPayments = input.required<boolean>();
  readonly canCompletePayments = input.required<boolean>();

  private readonly statusLabels: Record<PaymentStatus, string> = {
    borrador: 'Borrador',
    listo: 'Listo para pago',
    aprobado: 'Por pagar',
    pagado: 'Pagado',
    anulado: 'Anulado',
  };

  pageCount(): number {
    return Math.max(1, Math.ceil(this.total() / this.pageSize()));
  }

  statusLabel(status: PaymentStatus): string {
    return this.statusLabels[status];
  }

  formatMoney(amount: number | string | null): string {
    if (amount === null) return 'Sin monto';
    return new Intl.NumberFormat('es-EC', { style: 'currency', currency: 'USD' }).format(Number(amount));
  }

}
