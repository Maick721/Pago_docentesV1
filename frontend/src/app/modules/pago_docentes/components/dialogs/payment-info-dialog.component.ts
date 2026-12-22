import { Component, inject, OnInit, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import {
  MAT_DIALOG_DATA,
  MatDialogModule,
  MatDialogRef,
} from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import type {
  PaymentHistory,
  PaymentStatus,
  TeacherPayment,
} from '../../models/payment.models';
import { PaymentsService } from '../../services/payments.service';

export interface PaymentInfoDialogData {
  payment: TeacherPayment;
  kind: 'details' | 'history';
}

@Component({
  selector: 'app-payment-info-dialog',
  imports: [DatePipe, MatButtonModule, MatDialogModule],
  template: `
    <h2 mat-dialog-title>
      {{ data.kind === 'details' ? 'Detalle del módulo' : 'Historial de cambios' }}
    </h2>
    <mat-dialog-content class="dialog-content">
      <header class="payment-heading">
        <strong>{{ data.payment.docente }} · {{ data.payment.modulo }}</strong>
        <span>{{ data.payment.carrera }} · {{ data.payment.periodo_academico }}</span>
      </header>

      @if (data.kind === 'details') {
        <div class="payment-details">
          <span><b>Estado:</b> {{ formatStatus(data.payment.estado) }}</span>
          <span><b>Monto:</b> {{ formatMoney(data.payment.monto) }}</span>
          <span><b>Fecha de inicio:</b> {{ data.payment.fecha_inicio }}</span>
          <span><b>Fecha de fin:</b> {{ data.payment.fecha_fin }}</span>
          @if (data.payment.correo_docente) {
            <span class="details-wide"><b>Correo:</b> {{ data.payment.correo_docente }}</span>
          }
          @if (data.payment.aprobado_en) {
            <span><b>Aprobado:</b> {{ data.payment.aprobado_en | date: 'short' }}</span>
          }
          @if (data.payment.aprobado_por) {
            <span><b>Aprobado por:</b> {{ data.payment.aprobado_por }}</span>
          }
          @if (data.payment.pagado_en) {
            <span><b>Pagado:</b> {{ data.payment.pagado_en }}</span>
          }
          @if (data.payment.numero_factura) {
            <span><b>Factura:</b> {{ data.payment.numero_factura }}</span>
          }
          @if (data.payment.numero_comprobante) {
            <span><b>Comprobante:</b> {{ data.payment.numero_comprobante }}</span>
          }
          @if (data.payment.datos_modelo; as details) {
            <strong class="details-wide">
              Detalle del modelo {{ details.modelo === 'carrera' ? 'Carrera' : 'Validación' }}
            </strong>
            @if (details.contrato) { <span><b>Contrato:</b> {{ details.contrato }}</span> }
            @if (details.condicion) { <span><b>Condición:</b> {{ details.condicion }}</span> }
            @if (details.codigo_eva) { <span><b>Código EVA:</b> {{ details.codigo_eva }}</span> }
            @if (details.materia) { <span><b>Materia:</b> {{ details.materia }}</span> }
            @if (details.programa_grupo) { <span><b>Programa / grupo:</b> {{ details.programa_grupo }}</span> }
            @if (details.turno) { <span><b>Turno:</b> {{ details.turno }}</span> }
            @if (details.jornada) { <span><b>Jornada:</b> {{ details.jornada }}</span> }
            @if (details.horas_proyectadas !== null && details.horas_proyectadas !== undefined) {
              <span><b>Horas proyectadas:</b> {{ details.horas_proyectadas }}</span>
            }
            @if (details.horas_reales !== null && details.horas_reales !== undefined) {
              <span><b>Horas reales:</b> {{ details.horas_reales }}</span>
            }
            @if (details.valor_hora !== null && details.valor_hora !== undefined) {
              <span><b>Valor hora:</b> {{ formatMoney(details.valor_hora) }}</span>
            }
            @if (details.retencion !== null && details.retencion !== undefined) {
              <span><b>Retención:</b> {{ formatMoney(details.retencion) }}</span>
            }
            @if (details.numero_factura) { <span><b>Factura registrada:</b> {{ details.numero_factura }}</span> }
            @if (details.fecha_factura) { <span><b>Fecha de factura:</b> {{ details.fecha_factura }}</span> }
            @if (details.aulas_virtuales) { <span><b>Aulas virtuales:</b> {{ details.aulas_virtuales }}</span> }
            @if (details.fecha_seguimiento) {
              <span><b>Seguimiento:</b> {{ details.fecha_seguimiento }}</span>
            }
            @if (details.fecha_segundo_seguimiento) {
              <span><b>Segundo seguimiento:</b> {{ details.fecha_segundo_seguimiento }}</span>
            }
            @if (details.fecha_correcciones) {
              <span><b>Correcciones:</b> {{ details.fecha_correcciones }}</span>
            }
            @if (details.modelo === 'carrera') {
              @if (details.pea) { <span><b>PEA:</b> {{ details.pea }}</span> }
              @if (details.informes_finales) { <span><b>Informes:</b> {{ details.informes_finales }}</span> }
              @if (details.pao) { <span><b>PAO:</b> {{ details.pao }}</span> }
              @if (details.nivel) { <span><b>Nivel:</b> {{ details.nivel }}</span> }
              @if (details.dias_clase !== undefined && details.dias_clase !== null) {
                <span><b>Días de clase:</b> {{ details.dias_clase }}</span>
              }
              @if (details.valor_facturar !== null && details.valor_facturar !== undefined) {
                <span><b>Valor a facturar:</b> {{ formatMoney(details.valor_facturar) }}</span>
              }
              @if (details.descuento_porcentaje !== null && details.descuento_porcentaje !== undefined) {
                <span><b>Descuento:</b> {{ details.descuento_porcentaje }}%</span>
              }
              @if (details.descuento_aplicado !== null && details.descuento_aplicado !== undefined) {
                <span><b>Descuento aplicado:</b> {{ formatMoney(details.descuento_aplicado) }}</span>
              }
              @if (details.criterio_tthh) { <span><b>Criterio TTHH:</b> {{ details.criterio_tthh }}</span> }
              @if (details.fecha_entrega_financiero) {
                <span><b>Entrega a Financiero:</b> {{ details.fecha_entrega_financiero }}</span>
              }
              @if (details.fecha_registro_informacion) {
                <span><b>Registro de información:</b> {{ details.fecha_registro_informacion }}</span>
              }
              @if (details.fecha_entrega_coordinador) {
                <span><b>Entrega a coordinador:</b> {{ details.fecha_entrega_coordinador }}</span>
              }
              @if (details.seguimiento) { <span><b>Seguimiento:</b> {{ details.seguimiento }}</span> }
            } @else {
              @if (details.modulo_nucleo_ciclo) {
                <span><b>Módulo / núcleo / ciclo:</b> {{ details.modulo_nucleo_ciclo }}</span>
              }
              @if (details.guia_recursos) { <span><b>Guía / recursos:</b> {{ details.guia_recursos }}</span> }
              @if (details.registro_notas) { <span><b>Notas:</b> {{ details.registro_notas }}</span> }
              @if (details.portafolio_sga) { <span><b>Portafolio SGA:</b> {{ details.portafolio_sga }}</span> }
              @if (details.fecha_aprobacion_pago) {
                <span><b>Aprobación para pago:</b> {{ details.fecha_aprobacion_pago }}</span>
              }
              @if (details.fecha_actualizacion) {
                <span><b>Última actualización:</b> {{ details.fecha_actualizacion }}</span>
              }
            }
            @if (details.criterio) { <span><b>Criterio:</b> {{ details.criterio }}</span> }
            @if (details.observaciones) {
              <span class="details-wide"><b>Observaciones:</b> {{ details.observaciones }}</span>
            }
          }
        </div>
      } @else if (loading()) {
        <p role="status">Cargando historial...</p>
      } @else if (error()) {
        <p class="dialog-error" role="alert">{{ error() }}</p>
      } @else if (history().length === 0) {
        <p>No hay eventos de historial para este registro.</p>
      } @else {
        <ol class="history-list">
          @for (record of history(); track record.id) {
            <li>
              <strong>{{ record.evento }}</strong>
              <span>{{ record.detalle }}</span>
              <small>{{ record.actor }} · {{ formatDate(record.creado_en) }}</small>
            </li>
          }
        </ol>
      }
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button mat-button type="button" (click)="dialogRef.close()">Cerrar</button>
    </mat-dialog-actions>
  `,
  styles: `
    .dialog-content {
      max-height: 75vh;
    }

    .payment-heading {
      display: grid;
      gap: 5px;
      margin-bottom: 18px;
    }

    .payment-heading span,
    .history-list small {
      color: #686868;
    }

    .payment-details {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px 20px;
    }

    .payment-details b {
      color: #050505;
    }

    .details-wide {
      grid-column: 1 / -1;
    }

    .history-list {
      margin: 0;
      padding-left: 22px;
    }

    .history-list li {
      display: grid;
      gap: 4px;
      margin-bottom: 16px;
    }

    .dialog-error {
      color: #b20f29;
    }

    @media (max-width: 600px) {
      .payment-details {
        grid-template-columns: 1fr;
      }
    }
  `,
})
export class PaymentInfoDialogComponent implements OnInit {
  readonly data = inject<PaymentInfoDialogData>(MAT_DIALOG_DATA);
  readonly history = signal<PaymentHistory[]>([]);
  readonly loading = signal(false);
  readonly error = signal('');
  readonly dialogRef = inject<MatDialogRef<PaymentInfoDialogComponent>>(
    MatDialogRef,
  );
  private readonly api = inject(PaymentsService);

  ngOnInit(): void {
    if (this.data.kind !== 'history') return;
    this.loading.set(true);
    this.api.getHistory(this.data.payment.id).subscribe({
      next: (records) => {
        this.history.set(records);
        this.loading.set(false);
      },
      error: () => {
        this.error.set('No se pudo cargar el historial de este registro.');
        this.loading.set(false);
      },
    });
  }

  formatMoney(amount: number | string | null): string {
    if (amount === null) return 'Sin monto';
    return new Intl.NumberFormat('es-EC', {
      style: 'currency',
      currency: 'USD',
    }).format(Number(amount));
  }

  formatStatus(status: PaymentStatus): string {
    return {
      borrador: 'Borrador',
      listo: 'Listo para pago',
      aprobado: 'Por pagar',
      pagado: 'Pagado',
      anulado: 'Anulado',
    }[status];
  }

  formatDate(value: string): string {
    return new Intl.DateTimeFormat('es-EC', {
      dateStyle: 'short',
      timeStyle: 'short',
    }).format(new Date(value));
  }
}
