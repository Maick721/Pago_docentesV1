import { Routes } from '@angular/router';

import { authGuard, paymentAccessGuard } from './core/auth/auth.guard';

export const routes: Routes = [
  {
    path: 'login',
    loadComponent: () =>
      import('./core/auth/login.page').then((module) => module.LoginPage),
  },
  {
    path: 'sin-acceso',
    loadComponent: () =>
      import('./core/auth/access-denied.page').then(
        (module) => module.AccessDeniedPage,
      ),
  },
  {
    path: '',
    loadComponent: () =>
      import('./modules/pago_docentes/pago-docentes.page').then(
        (module) => module.PagoDocentesPage,
      ),
    canActivate: [authGuard, paymentAccessGuard],
  },
  { path: '**', redirectTo: '' },
];
