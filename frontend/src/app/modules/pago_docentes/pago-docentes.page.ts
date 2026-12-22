import { Component, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { EMPTY, Subject } from 'rxjs';
import { catchError, debounceTime, distinctUntilChanged, map, switchMap } from 'rxjs/operators';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatToolbarModule } from '@angular/material/toolbar';
import { Router } from '@angular/router';

import { AuthService } from '../../core/auth/auth.service';
import { PaymentCreateFormComponent } from './components/payment-create-form/payment-create-form.component';
import { CareerFilterComponent } from './components/career-filter/career-filter.component';
import { PaymentActionDialogComponent, PaymentActionDialogResult } from './components/dialogs/payment-action-dialog.component';
import { PaymentDeleteDialogComponent } from './components/dialogs/payment-delete-dialog.component';
import { PaymentEditDialogComponent } from './components/dialogs/payment-edit-dialog.component';
import { PaymentInfoDialogComponent } from './components/dialogs/payment-info-dialog.component';
import { PaymentListComponent } from './components/payment-list/payment-list.component';
import { PaymentOverviewComponent } from './components/payment-overview/payment-overview.component';
import { createPaymentForm } from './models/payment-form';
import type { PaymentActionType } from './models/payment-action';
import type {
  PaymentAlert,
  PaymentDraft,
  PaymentLookups,
  PaymentSummary,
  ThresholdUnit,
  TeacherPayment,
} from './models/payment.models';
import { PaymentsService } from './services/payments.service';

@Component({
  selector: 'app-pago-docentes-page',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatToolbarModule,
    PaymentCreateFormComponent,
    CareerFilterComponent,
    PaymentListComponent,
    PaymentOverviewComponent,
  ],
  templateUrl: './pago-docentes.page.html',
  styleUrl: './pago-docentes.page.scss',
})
export class PagoDocentesPage implements OnInit {
  // El servicio concentra las llamadas HTTP y FormBuilder construye formularios
  // reactivos con validaciones que la pantalla puede mostrar al usuario.
  private readonly api = inject(PaymentsService);
  protected readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly dialog = inject(MatDialog);
  private readonly fb = inject(FormBuilder);
  private readonly destroyRef = inject(DestroyRef);
  private readonly paymentRequests = new Subject<void>();

  // Signals guardan el estado visible de la pantalla. Al cambiar, Angular
  // actualiza automáticamente las partes de la plantilla que los consultan.
  protected readonly loading = signal(true);
  protected readonly error = signal('');
  protected readonly notice = signal('');
  protected readonly payments = signal<TeacherPayment[]>([]);
  protected readonly lookups = signal<PaymentLookups>({
    docentes: [],
    periodos: [],
    carreras: [],
  });
  protected readonly summary = signal<PaymentSummary | null>(null);
  protected readonly alerts = signal<PaymentAlert[]>([]);
  protected readonly total = signal(0);
  protected readonly page = signal(1);
  protected readonly pageSize = 20;
  protected readonly threshold = signal(30);
  protected readonly thresholdUnit = signal<ThresholdUnit>('DIAS');
  protected readonly showCreateForm = signal(false);
  protected readonly loadingEdit = signal(false);
  protected readonly months = [
    'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
    'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre',
  ];
  // Filtros de consulta; al cambiar cualquiera, ngOnInit reinicia la página
  // y vuelve a pedir los resultados que correspondan.
  protected readonly filters = this.fb.group({
    q: [''],
    periodo: [''],
    mes: [''],
    carrera: [''],
    estado: [''],
  });

  protected readonly createForm = createPaymentForm(this.fb);

  protected readonly thresholdForm = this.fb.group({
    valor: [30, [Validators.required, Validators.min(1), Validators.max(365)]],
    unidad: this.fb.control<ThresholdUnit>('DIAS', Validators.required),
  });
  ngOnInit(): void {
    this.paymentRequests
      .pipe(
        switchMap(() =>
          this.api.getPayments(this.paymentQuery()).pipe(
            catchError(() => {
              this.error.set('No se pudo cargar la bandeja de pagos.');
              this.loading.set(false);
              return EMPTY;
            }),
          ),
        ),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((result) => {
        this.payments.set(result.items);
        this.total.set(result.total);
        this.loading.set(false);
      });

    this.filters.valueChanges
      .pipe(
        map(() => JSON.stringify(this.filters.getRawValue())),
        debounceTime(300),
        distinctUntilChanged(),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe(() => {
        this.page.set(1);
        this.loadPayments();
      });

    this.loadAll();
  }

  protected loadAll(): void {
    // Actualiza los tres bloques de datos que componen el panel: resumen,
    // configuración de mora y listado filtrado.
    this.loading.set(true);
    this.error.set('');
    this.api.getSummary().subscribe({
      next: (summary) => this.summary.set(summary),
      error: () => this.error.set('No se pudo cargar el resumen de pagos.'),
    });
    this.api.getAlerts().subscribe({
      next: (alerts) => this.alerts.set(alerts),
      error: () => this.error.set('No se pudieron cargar las alertas de pago.'),
    });
    this.api.getSettings().subscribe({
      next: ({ valor, unidad }) => {
        this.threshold.set(valor);
        this.thresholdUnit.set(unidad);
        this.thresholdForm.controls.valor.setValue(valor, {
          emitEvent: false,
        });
        this.thresholdForm.controls.unidad.setValue(unidad, { emitEvent: false });
      },
      error: () => this.error.set('No se pudo cargar la configuración de mora.'),
    });
    this.api.getLookups().subscribe({
      next: (lookups) => this.lookups.set(lookups),
      error: () => this.error.set('No se pudieron cargar docentes, carreras y períodos.'),
    });
    this.loadPayments();
  }

  protected loadPayments(): void {
    this.loading.set(true);
    this.paymentRequests.next();
  }

  private paymentQuery(): Record<string, string | number | null> {
    const values = this.filters.getRawValue();
    return {
      q: values.q?.trim() || null,
      periodo: values.periodo?.trim() || null,
      mes: values.mes ? Number(values.mes) : null,
      carrera: values.carrera?.trim() || null,
      estado: values.estado || null,
      page: this.page(),
      page_size: this.pageSize,
    };
  }

  protected paymentSubmissionStarted(): void {
    this.error.set('');
    this.notice.set('');
  }

  protected paymentSaved(): void {
    this.showCreateForm.set(false);
    this.createForm.reset();
    this.notice.set('El registro del docente se creó correctamente.');
    this.loadAll();
  }

  protected toggleCreateForm(): void {
    if (this.showCreateForm()) {
      this.cancelForm();
      return;
    }
    if (this.hasOpenDialog()) return;
    this.createForm.reset();
    this.showCreateForm.set(true);
  }

  protected cancelForm(): void {
    this.error.set('');
    this.showCreateForm.set(false);
    this.createForm.reset();
  }

  protected beginEdit(payment: TeacherPayment): void {
    this.error.set('');
    this.notice.set('');
    if (this.hasOpenDialog()) return;
    if (!this.closePristineModuleForm()) {
      this.error.set('Guarda o cancela los cambios actuales antes de editar otro módulo.');
      return;
    }
    this.loadingEdit.set(true);
    this.api.getEditablePayment(payment.id).subscribe({
      next: (draft) => {
        this.populatePaymentForm(draft);
        this.loadingEdit.set(false);
        const dialogRef = this.dialog.open(PaymentEditDialogComponent, {
          data: {
            form: this.createForm,
            lookups: this.lookups(),
            paymentId: payment.id,
          },
          width: '1100px',
          maxWidth: '96vw',
          maxHeight: '94vh',
          ariaLabel: 'Editar módulo docente',
          disableClose: true,
        });
        dialogRef.afterClosed().subscribe((saved) => {
          this.createForm.reset();
          if (saved) {
            this.notice.set('Se guardaron las correcciones del módulo.');
            this.loadAll();
          }
        });
      },
      error: (error: { error?: { detail?: string } }) => {
        this.error.set(error.error?.detail ?? 'No se pudo cargar el módulo para editar.');
        this.loadingEdit.set(false);
      },
    });
  }

  private populatePaymentForm(draft: PaymentDraft): void {
    const details = draft.datos_modelo;
    const isCareer = details.modelo === 'carrera';
    const text = (value: string | null | undefined): string => value ?? '';
    const number = (value: number | string | null | undefined): number | null =>
      value === null || value === undefined || value === '' ? null : Number(value);

    this.createForm.patchValue({
      modelo: draft.modelo,
      condicion: text(details.condicion),
      id_docente: draft.id_docente,
      modulo: draft.nombre_modulo,
      id_carrera: draft.id_carrera,
      id_periodo: draft.id_periodo,
      fecha_inicio: draft.fecha_inicio,
      fecha_fin: draft.fecha_fin,
      contrato: text(draft.contrato),
      codigo_eva: text(draft.codigo_eva),
      paralelo: text(draft.paralelo),
      numero_modulo: draft.numero_modulo,
      materia: text(details.materia),
      programa_grupo: text(details.programa_grupo),
      turno: text(details.turno),
      jornada: text(details.jornada),
      pao: isCareer ? text(details.pao) : '',
      nivel: isCareer ? text(details.nivel) : text(details.modulo_nucleo_ciclo),
      dias_clase: isCareer ? number(details.dias_clase) : null,
      aulas_virtuales: details.aulas_virtuales ?? '',
      pea: isCareer ? details.pea ?? '' : '',
      informes_finales: isCareer ? details.informes_finales ?? '' : '',
      guia_recursos: isCareer ? '' : details.guia_recursos ?? '',
      registro_notas: isCareer ? '' : details.registro_notas ?? '',
      portafolio_sga: isCareer ? '' : details.portafolio_sga ?? '',
      horas_proyectadas: number(details.horas_proyectadas),
      horas_reales: number(details.horas_reales),
      valor_hora: number(details.valor_hora),
      valor_facturar: isCareer ? number(details.valor_facturar) : null,
      descuento_porcentaje: isCareer ? number(details.descuento_porcentaje) : null,
      descuento_aplicado: isCareer ? number(details.descuento_aplicado) : null,
      retencion: number(details.retencion),
      criterio: text(details.criterio),
      criterio_tthh: isCareer ? text(details.criterio_tthh) : '',
      observaciones: text(details.observaciones),
      fecha_registro_informacion: isCareer ? text(details.fecha_registro_informacion) : '',
      fecha_entrega_coordinador: isCareer ? text(details.fecha_entrega_coordinador) : '',
      fecha_correcciones: text(details.fecha_correcciones),
      fecha_seguimiento: text(details.fecha_seguimiento),
      fecha_segundo_seguimiento: text(details.fecha_segundo_seguimiento),
      fecha_entrega_financiero: isCareer ? text(details.fecha_entrega_financiero) : '',
      fecha_actualizacion: isCareer ? '' : text(details.fecha_actualizacion),
      fecha_aprobacion_pago: isCareer ? '' : text(details.fecha_aprobacion_pago),
      numero_factura: text(details.numero_factura),
      fecha_factura: text(details.fecha_factura),
      seguimiento: isCareer ? text(details.seguimiento) : '',
    });
  }

  protected beginAction(payment: TeacherPayment, action: PaymentActionType): void {
    this.error.set('');
    this.notice.set('');
    if (this.hasOpenDialog()) return;
    if (!this.closePristineModuleForm()) {
      this.error.set('Guarda o cancela los cambios del módulo antes de iniciar esta acción.');
      return;
    }
    const dialogRef = this.dialog.open(PaymentActionDialogComponent, {
      data: { payment, action },
      width: '760px',
      maxWidth: '96vw',
      maxHeight: '94vh',
      ariaLabel: 'Acción de pago',
      disableClose: true,
    });
    dialogRef.afterClosed().subscribe((result) => {
      if (result) this.paymentActionCompleted(result);
    });
  }

  protected paymentActionCompleted(result: PaymentActionDialogResult): void {
    this.error.set('');
    this.notice.set(result.message);
    if (result.action === 'reject') {
      this.filters.controls.estado.setValue('borrador', { emitEvent: false });
      this.page.set(1);
    }
    this.loadAll();
  }

  private closePristineModuleForm(): boolean {
    if (!this.showCreateForm()) return true;
    if (this.createForm.dirty) return false;
    this.cancelForm();
    return true;
  }

  protected saveThreshold(): void {
    const valor = this.thresholdForm.controls.valor.value;
    const unidad = this.thresholdForm.controls.unidad.value;
    if (this.thresholdForm.invalid || valor === null || !unidad) {
      this.thresholdForm.markAllAsTouched();
      return;
    }
    this.api.saveSettings(valor, unidad).subscribe({
      next: (settings) => {
        this.threshold.set(settings.valor);
        this.thresholdUnit.set(settings.unidad);
        this.notice.set('Se actualizó el umbral de alerta por mora.');
        this.loadAll();
      },
      error: () => this.error.set('No se pudo guardar el umbral de mora.'),
    });
  }

  protected logout(): void {
    this.auth.logout();
    void this.router.navigateByUrl('/login');
  }

  protected downloadReceipt(payment: TeacherPayment): void {
    this.api.downloadReceipt(payment.id).subscribe({
      next: (file) => {
        const url = URL.createObjectURL(file);
        const link = document.createElement('a');
        link.href = url;
        link.download = payment.archivo_comprobante || `comprobante-${payment.id}`;
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 0);
      },
      error: () => this.error.set('No se pudo descargar el comprobante.'),
    });
  }

  protected openHistory(payment: TeacherPayment): void {
    this.openInfoDialog(payment, 'history');
  }

  protected openDetails(payment: TeacherPayment): void {
    this.openInfoDialog(payment, 'details');
  }

  protected beginDelete(payment: TeacherPayment): void {
    this.error.set('');
    this.notice.set('');
    if (this.hasOpenDialog()) return;
    if (!this.closePristineModuleForm()) {
      this.error.set('Guarda o cancela los cambios actuales antes de anular un módulo.');
      return;
    }
    const dialogRef = this.dialog.open(PaymentDeleteDialogComponent, {
      data: { payment },
      width: '480px',
      maxWidth: '94vw',
    });
    dialogRef.afterClosed().subscribe((confirmed) => {
      if (!confirmed) return;
      this.api.annulModule(payment.id).subscribe({
        next: () => {
          this.notice.set('El módulo se anuló y su historial fue conservado.');
          this.loadAll();
        },
        error: (error: { error?: { detail?: string } }) =>
          this.error.set(error.error?.detail ?? 'No se pudo anular el módulo.'),
      });
    });
  }

  private openInfoDialog(
    payment: TeacherPayment,
    kind: 'details' | 'history',
  ): void {
    if (this.hasOpenDialog()) return;
    this.dialog.open(PaymentInfoDialogComponent, {
      data: { payment, kind },
      width: '760px',
      maxWidth: '94vw',
      maxHeight: '90vh',
    });
  }

  private hasOpenDialog(): boolean {
    if (this.loadingEdit()) {
      this.error.set('Espera a que termine de cargar el módulo antes de continuar.');
      return true;
    }
    if (this.dialog.openDialogs.length === 0) return false;
    this.error.set('Cierra la ventana abierta antes de continuar.');
    return true;
  }

  protected pageCount(): number {
    // Siempre hay al menos una página, incluso cuando la búsqueda no devuelve
    // resultados, para mantener estable la navegación de la bandeja.
    return Math.max(1, Math.ceil(this.total() / this.pageSize));
  }

  protected changePage(page: number): void {
    // Evita solicitar números de página fuera del intervalo mostrado.
    if (page < 1 || page > this.pageCount()) {
      return;
    }
    this.page.set(page);
    this.loadPayments();
  }

}
