import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { isPlatformBrowser } from '@angular/common';
import { inject, Injectable, PLATFORM_ID, signal } from '@angular/core';
import { catchError, map, Observable, of, tap, throwError } from 'rxjs';

import type {
  AuthUser,
  LoginRequest,
  LoginResponse,
  PaymentPermission,
} from './auth.models';

const ASISTENTE_FINANCIERO_PERMISSIONS: readonly PaymentPermission[] = [
  'ver',
  'cargar_modulos',
  'marcar_listo',
  'marcar_pagado',
  'subir_comprobante',
];

const PAYMENT_ROLE_PERMISSIONS: Record<string, readonly PaymentPermission[]> = {
  asistente_financiero: ASISTENTE_FINANCIERO_PERMISSIONS,
  jefe_financiero: [
    ...ASISTENTE_FINANCIERO_PERMISSIONS,
    'aprobar_pago',
    'rechazar_pago',
    'configurar_umbral_mora',
  ],
};

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly isBrowser = isPlatformBrowser(inject(PLATFORM_ID));
  private readonly tokenKey = 'itq-conecta-access-token';
  readonly currentUser = signal<AuthUser | null>(null);

  login(credentials: LoginRequest): Observable<AuthUser> {
    return this.http
      .post<LoginResponse>('/api/v1/auth/login', credentials)
      .pipe(
        map((response) => {
          if (this.isBrowser) {
            sessionStorage.setItem(this.tokenKey, response.access_token);
          }
          this.currentUser.set(response.usuario);
          return response.usuario;
        }),
      );
  }

  restore(): Observable<AuthUser | null> {
    const token = this.accessToken();
    if (!token) {
      this.currentUser.set(null);
      return of(null);
    }
    if (this.currentUser()) {
      return of(this.currentUser());
    }
    return this.http.get<AuthUser>('/api/v1/auth/me').pipe(
      tap((user) => this.currentUser.set(user)),
      catchError((error: unknown) => {
        if (
          error instanceof HttpErrorResponse
          && (error.status === 401 || error.status === 403)
        ) {
          this.logout();
          return of(null);
        }
        return throwError(() => error);
      }),
    );
  }

  accessToken(): string | null {
    return this.isBrowser ? sessionStorage.getItem(this.tokenKey) : null;
  }

  hasPaymentPermission(permission: PaymentPermission): boolean {
    const roles = this.currentUser()?.roles ?? [];
    return roles.some(
      (role) =>
        role === 'administrador'
        || PAYMENT_ROLE_PERMISSIONS[role]?.includes(permission) === true,
    );
  }

  logout(): void {
    if (this.isBrowser) {
      sessionStorage.removeItem(this.tokenKey);
    }
    this.currentUser.set(null);
  }
}
