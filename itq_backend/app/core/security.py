"""
app/core/security.py
Utilidades de seguridad: hashing de contraseñas, generación y validación de JWT,
dependencia FastAPI para obtener el usuario autenticado actual y control de
acceso basado en roles/permisos (RBAC) con `require_permission`.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db

# ─── Contexto de hashing ─────────────────────────────────────────────────────
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ─── Esquema Bearer para Swagger UI ──────────────────────────────────────────
# auto_error=False: sin token respondemos 401 (no el 403 por defecto de HTTPBearer).
bearer_scheme = HTTPBearer(auto_error=False)

# Rol que pasa cualquier chequeo de permisos sin consultar core.permisos.
ROL_ADMINISTRADOR = "administrador"


# ─── Contraseñas ─────────────────────────────────────────────────────────────
def hash_password(plain_password: str) -> str:
    """Genera el hash bcrypt de una contraseña en texto plano."""
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifica que una contraseña en texto plano coincida con su hash."""
    return pwd_context.verify(plain_password, hashed_password)


# ─── JWT ─────────────────────────────────────────────────────────────────────
def create_access_token(
    subject: str | Any,
    extra_claims: dict | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    """
    Genera un JWT firmado con HS256.

    Args:
        subject:      Identificador único del usuario (ej. id_usuario como str).
        extra_claims: Claims adicionales opcionales (rol, nombre, etc.).
        expires_delta: Duración personalizada; si es None, usa la config.

    Returns:
        Token JWT como string.
    """
    if expires_delta is None:
        expires_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    expire = datetime.now(timezone.utc) + expires_delta

    payload: dict[str, Any] = {
        "sub": str(subject),
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    if extra_claims:
        payload.update(extra_claims)

    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """
    Decodifica y valida un JWT.

    Raises:
        HTTPException 401 si el token es inválido o ha expirado.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No se pudo validar el token de acceso.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        sub: str | None = payload.get("sub")
        if sub is None or not str(sub).isdigit():
            raise credentials_exception
        return payload
    except JWTError:
        raise credentials_exception


# ─── Dependencia: usuario actual ─────────────────────────────────────────────
async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
):
    """
    Dependencia FastAPI que extrae y valida el Bearer token del encabezado
    Authorization, luego carga el usuario desde la base de datos.

    Returns:
        Instancia del modelo Usuario si el token es válido y el usuario está activo.

    Raises:
        HTTPException 401 si el token es inválido o el usuario no existe.
        HTTPException 403 si el usuario está inactivo.
    """
    # Importación local para evitar circular imports
    from app.modules.core.models.core import Usuario

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Falta el token de acceso.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    user_id: str = payload.get("sub")

    result = await db.execute(
        select(Usuario).where(Usuario.id_usuario == int(user_id))
    )
    usuario = result.scalar_one_or_none()

    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario no encontrado.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if usuario.estado != "activo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La cuenta de usuario está inactiva.",
        )

    return usuario


# ─── RBAC ────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Actor:
    """Quién ejecuta la petición y desde dónde; lo consume la auditoría."""
    usuario: Any  # app.modules.core.models.core.Usuario
    ip: str | None


def ip_cliente(request: Request) -> str | None:
    """IP del cliente que origina la petición."""
    return request.client.host if request.client else None


async def get_actor(
    request: Request,
    usuario=Depends(get_current_user),
) -> Actor:
    """Dependencia: usuario autenticado + IP, sin chequeo de permisos."""
    return Actor(usuario=usuario, ip=ip_cliente(request))


async def tiene_permiso(db: AsyncSession, id_usuario: int, modulo: str, accion: str) -> bool:
    """
    True si el usuario tiene, por algún rol activo, el permiso activo (modulo, accion)
    o si tiene el rol activo `administrador` (acceso total).
    Ruta: core.usuario_rol → core.roles → core.rol_permiso → core.permisos.
    """
    from app.modules.core.models.core import Permiso, Rol, RolPermiso, UsuarioRol

    roles_activos = (
        select(UsuarioRol.id_rol)
        .join(Rol, Rol.id_rol == UsuarioRol.id_rol)
        .where(
            UsuarioRol.id_usuario == id_usuario,
            UsuarioRol.estado == "activo",
            Rol.estado == "activo",
        )
    )
    es_admin = exists(
        roles_activos.where(Rol.nombre == ROL_ADMINISTRADOR)
    )
    permiso_por_rol = exists(
        select(RolPermiso.id_rol_permiso)
        .join(Permiso, Permiso.id_permiso == RolPermiso.id_permiso)
        .where(
            RolPermiso.id_rol.in_(roles_activos),
            RolPermiso.estado == "activo",
            Permiso.estado.is_(True),
            Permiso.modulo == modulo,
            Permiso.accion == accion,
        )
    )
    return bool(await db.scalar(select(es_admin | permiso_por_rol)))


def require_permission(modulo: str, accion: str):
    """
    Fábrica de dependencias RBAC. Uso: `actor: Actor = Depends(require_permission("core", "ver"))`.

    - 401 si el token falta, es inválido o expiró (vía get_current_user).
    - 403 si el usuario no tiene el permiso; el intento se audita como DENEGADO
      en una transacción propia para que no se pierda con el rollback del request.
    """
    async def _dependencia(
        request: Request,
        actor: Actor = Depends(get_actor),
        db: AsyncSession = Depends(get_db),
    ) -> Actor:
        if await tiene_permiso(db, actor.usuario.id_usuario, modulo, accion):
            return actor
        from app.middleware.audit_logging import registrar_denegado

        await registrar_denegado(actor, modulo=modulo, recurso=request.url.path)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"No tiene permiso '{accion}' en el módulo '{modulo}'.",
        )

    # Marca usada por los tests para verificar que cada endpoint está protegido.
    _dependencia.rbac = (modulo, accion)  # type: ignore[attr-defined]
    return _dependencia
