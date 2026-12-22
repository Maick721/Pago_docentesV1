export interface AuthUser {
  id_usuario: number;
  nombre_usuario: string;
  correo_institucional: string;
  estado: string;
  roles: string[];
}

export interface LoginRequest {
  nombre_usuario: string;
  contrasena: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  usuario: AuthUser;
}

export type PaymentPermission =
  | 'ver'
  | 'cargar_modulos'
  | 'marcar_listo'
  | 'aprobar_pago'
  | 'rechazar_pago'
  | 'subir_comprobante'
  | 'marcar_pagado'
  | 'configurar_umbral_mora';
