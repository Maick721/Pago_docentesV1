import { Component, inject, input, OnChanges, output, SimpleChanges } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { switchMap } from 'rxjs';
import type { PaymentActionType } from '../../models/payment-action';
import type { TeacherPayment } from '../../models/payment.models';
import { PaymentsService } from '../../services/payments.service';

@Component({
  selector: 'app-payment-action',
  imports: [ReactiveFormsModule, MatButtonModule, MatFormFieldModule, MatInputModule],
  templateUrl: './payment-action.component.html',
  styleUrl: './payment-action.component.scss',
})
export class PaymentActionComponent implements OnChanges {
  readonly payment = input.required<TeacherPayment>();
  readonly action = input.required<PaymentActionType>();
  readonly cancelled = output<void>();
  readonly completed = output<string>();
  readonly failed = output<string>();
  readonly started = output<void>();
  private readonly api = inject(PaymentsService);
  private readonly fb = inject(FormBuilder);
  readonly form = this.fb.group({
    monto: this.fb.control<number | null>(null, [Validators.required, Validators.min(0.01)]),
    observacion: [''],
    motivo: ['', [Validators.required, Validators.maxLength(1000)]],
    numero_factura: [''],
    numero_comprobante: [''],
  });
  protected selectedReceipt: File | null = null;
  protected receiptError = '';

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['payment'] || changes['action']) {
      this.form.reset();
      this.selectedReceipt = null;
      this.receiptError = '';
    }
  }

  protected selectReceipt(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0] ?? null;
    this.receiptError = '';
    this.selectedReceipt = null;
    if (!file) return;

    if (file.size > 10 * 1024 * 1024) {
      this.receiptError = 'El comprobante no puede superar 10 MB.';
      input.value = '';
      return;
    }
    if (!/\.(pdf|png|jpe?g|webp)$/i.test(file.name)) {
      this.receiptError = 'Selecciona un archivo PDF, PNG, JPG o WebP.';
      input.value = '';
      return;
    }
    this.selectedReceipt = file;
  }

  confirm(): void {
    const payment = this.payment();
    const action = this.action();
    const values = this.form.getRawValue();
    if (action === 'ready' && (values.monto === null || values.monto <= 0)) {
      this.form.markAllAsTouched();
      return;
    }
    const reason = values.motivo?.trim() ?? '';
    if (action === 'reject' && !reason) {
      this.form.controls.motivo.setErrors({ required: true });
      this.form.controls.motivo.markAsTouched();
      return;
    }
    if (action === 'paid' && !this.selectedReceipt) {
      this.receiptError = 'Selecciona el comprobante del pago.';
      return;
    }
    this.started.emit();

    const optionalText = (value: string | null): string | null => value?.trim() || null;
    const request = action === 'ready'
      ? this.api.markReady(payment.id, Number(values.monto))
      : action === 'approval'
        ? this.api.recordApproval(payment.id, optionalText(values.observacion))
        : action === 'reject'
          ? this.api.rejectPayment(payment.id, reason)
          : this.api.uploadReceipt(payment.id, this.selectedReceipt!).pipe(
              switchMap(() => this.api.markPaid(payment.id, {
                observacion: optionalText(values.observacion),
                numero_factura: optionalText(values.numero_factura),
                numero_comprobante: optionalText(values.numero_comprobante),
              })),
            );
    const message = action === 'ready'
      ? 'El módulo quedó listo y se creó el pago pendiente.'
      : action === 'approval'
        ? 'La aprobación quedó registrada manualmente.'
        : action === 'reject'
          ? 'El pago volvió a borrador con el motivo registrado.'
          : 'El pago quedó marcado como pagado y se adjuntó el comprobante.';

    request.subscribe({
      next: () => this.completed.emit(message),
      error: (error: { error?: { detail?: string } }) =>
        this.failed.emit(error.error?.detail ?? 'No se pudo actualizar el estado del pago.'),
    });
  }
}
