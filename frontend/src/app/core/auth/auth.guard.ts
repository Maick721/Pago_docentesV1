import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { map } from 'rxjs';

import { AuthService } from './auth.service';

export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);

  return auth.restore().pipe(
    map((user) => user ? true : router.createUrlTree(['/login'])),
  );
};

export const paymentAccessGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);

  return auth.hasPaymentPermission('ver')
    ? true
    : router.createUrlTree(['/sin-acceso']);
};
