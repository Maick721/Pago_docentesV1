"""
app/modules/core/routers/core.py
Endpoints del módulo institucional Core.

  GET /api/v1/core/personas/buscar  — Búsqueda de persona por número de cédula.
  GET /api/v1/core/usuarios         — Listado paginado de usuarios del sistema.
  POST/PUT /api/v1/core/usuarios, /usuarios/{id}/cambiar-password, /usuarios/{id}/roles
  GET/POST/PUT/DELETE /api/v1/core/roles — Gestión de usuarios y roles (RF-CORE-02).
  GET /api/v1/core/buscar           — Búsqueda centralizada parcial (RF-CORE-03).
  /api/v1/core/notificaciones       — Notificaciones internas + correo (RF-CORE-06).
  /api/v1/core/reportes/...         — Reportes y exportación CSV/XLSX (RF-CORE-08).

Todos los endpoints exigen JWT y el permiso RBAC ("core", ver|crear|editar|eliminar),
salvo cambiar-password, notificaciones/mias y notificaciones/{id}/leida (solo el
propio usuario). Las exportaciones exigen ("core", "exportar"). Toda escritura se audita en
core.auditoria dentro de la misma transacción.
"""
import csv
import io
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from openpyxl import Workbook
from sqlalchemy import func, literal, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import (
    ROL_ADMINISTRADOR,
    Actor,
    get_actor,
    hash_password,
    require_permission,
    verify_password,
)
from app.core.tasks import enviar_correo
from app.middleware.audit_logging import auditar_escritura, registrar_denegado
from app.modules.core.models.core import (
    Persona,
    Rol,
    Usuario,
    UsuarioRol,
    Permiso,
    Modulo,
    Unidad,
    Estudiante,
    Empleado,
    CatalogoAcademico,
    AcademicProgram,
    AcademicPeriod,
    Campus,
    AcademicModality,
    AcademicParallel,
    Notificacion,
)
from app.modules.core.schemas.core import (
    BusquedaItem,
    BusquedaOut,
    NotificacionCreate,
    NotificacionOut,
    ReporteUsuarioItem,
    ReporteUsuariosOut,
    PersonaOut,
    UsuarioListOut,
    UsuarioOut,
    UsuarioCreate,
    UsuarioUpdate,
    UsuarioRolOut,
    CambiarPasswordIn,
    AsignarRolIn,
    RolOut,
    RolCreate,
    RolUpdate,
    PermisoOut,
    PermisoCreate,
    ModuloOut,
    ModuloCreate,
    UnidadOut,
    UnidadCreate,
    EstudianteOut,
    EstudianteCreate,
    EmpleadoOut,
    EmpleadoCreate,
    CatalogoAcademicoOut,
    CatalogoAcademicoCreate,
    AcademicProgramOut,
    AcademicProgramCreate,
    AcademicPeriodOut,
    AcademicPeriodCreate,
    CampusOut,
    CampusCreate,
    AcademicModalityOut,
    AcademicModalityCreate,
    AcademicParallelOut,
    AcademicParallelCreate,
)

from app.shared.estados import TRANSICIONES_USUARIO, transicionar

router = APIRouter(prefix="/core", tags=["Core Institucional"])
logger = logging.getLogger("itq_conecta.core")


# ─── GET /core/personas/buscar ───────────────────────────────────────────────
@router.get(
    "/personas/buscar",
    response_model=PersonaOut,
    summary="Buscar persona por cédula",
    description=(
        "Busca un registro en `core.personas` por número de cédula exacta. "
        "Requiere autenticación JWT activa."
    ),
)
async def buscar_persona_por_cedula(
    cedula: str = Query(
        ...,
        min_length=5,
        max_length=20,
        description="Número de cédula a buscar.",
        examples=["0912345678"],
    ),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),  # Proteger el endpoint
) -> PersonaOut:
    result = await db.execute(
        select(Persona).where(Persona.cedula == cedula.strip())
    )
    persona = result.scalar_one_or_none()

    if not persona:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No se encontró ninguna persona con cédula '{cedula}'.",
        )

    return PersonaOut.model_validate(persona)


# ─── GET /core/usuarios ──────────────────────────────────────────────────────
@router.get(
    "/usuarios",
    response_model=UsuarioListOut,
    summary="Listar usuarios del sistema",
    description=(
        "Retorna un listado paginado de todos los usuarios registrados en "
        "`core.usuarios` con sus roles activos. Requiere autenticación JWT."
    ),
)
async def listar_usuarios(
    skip: int = Query(default=0, ge=0, description="Número de registros a saltar (offset)."),
    limit: int = Query(default=50, ge=1, le=200, description="Número máximo de registros a retornar."),
    estado: str | None = Query(default=None, description="Filtrar por estado: activo, inactivo, etc."),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
) -> UsuarioListOut:
    # Query base con carga eager de roles
    query = select(Usuario).options(
        selectinload(Usuario.roles)
    )

    # Filtro opcional por estado
    if estado:
        query = query.where(Usuario.estado == estado)

    # Contar total
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    # Aplicar paginación
    query = query.offset(skip).limit(limit).order_by(Usuario.fecha_creacion.desc())
    result = await db.execute(query)
    usuarios = result.scalars().all()

    return UsuarioListOut(
        total=total,
        usuarios=[UsuarioOut.model_validate(u) for u in usuarios],
    )


# ─── Gestión de usuarios y roles (RF-CORE-02) ──────────────────────────────────

async def _usuario_con_roles(db: AsyncSession, usuario_id: int) -> Usuario:
    """Carga un usuario con sus asignaciones y roles (sin lazy-load en async)."""
    result = await db.execute(
        select(Usuario)
        .options(selectinload(Usuario.roles).selectinload(UsuarioRol.rol))
        .where(Usuario.id_usuario == usuario_id)
        .execution_options(populate_existing=True)
    )
    usuario = result.scalar_one_or_none()
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Usuario con id {usuario_id} no encontrado.",
        )
    return usuario


async def _validar_roles_activos(db: AsyncSession, ids_rol: list[int]) -> set[int]:
    """Devuelve el conjunto de ids; 400 si alguno no existe o está inactivo."""
    ids = set(ids_rol)
    if not ids:
        return ids
    result = await db.execute(
        select(Rol.id_rol).where(Rol.id_rol.in_(ids), Rol.estado == "activo")
    )
    encontrados = set(result.scalars().all())
    faltantes = ids - encontrados
    if faltantes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Roles inexistentes o inactivos: {sorted(faltantes)}.",
        )
    return ids


async def _validar_usuario_unico(
    db: AsyncSession, nombre_usuario: str | None, correo: str | None, excluir_id: int | None = None
) -> None:
    """409 si nombre de usuario o correo ya pertenecen a otra cuenta."""
    condiciones = []
    if nombre_usuario is not None:
        condiciones.append(Usuario.nombre_usuario == nombre_usuario)
    if correo is not None:
        condiciones.append(Usuario.correo_institucional == correo)
    if not condiciones:
        return
    query = select(Usuario.id_usuario).where(or_(*condiciones))
    if excluir_id is not None:
        query = query.where(Usuario.id_usuario != excluir_id)
    if (await db.execute(query.limit(1))).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El nombre de usuario o el correo institucional ya están registrados.",
        )


@router.post(
    "/usuarios",
    response_model=UsuarioOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear usuario",
    description="Crea una cuenta con contraseña cifrada (bcrypt) y roles opcionales. No expone el hash.",
)
async def crear_usuario(
    body: UsuarioCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
) -> UsuarioOut:
    await _validar_usuario_unico(db, body.nombre_usuario, body.correo_institucional)
    ids_rol = await _validar_roles_activos(db, body.roles)

    usuario = Usuario(
        id_persona=body.id_persona,
        nombre_usuario=body.nombre_usuario,
        correo_institucional=body.correo_institucional,
        estado=body.estado,
        contrasena_hash=hash_password(body.contrasena),
    )
    db.add(usuario)
    await auditar_escritura(db, actor, "core", "CREAR", usuario)
    for id_rol in sorted(ids_rol):
        asignacion = UsuarioRol(id_usuario=usuario.id_usuario, id_rol=id_rol)
        db.add(asignacion)
        await auditar_escritura(db, actor, "core", "ASIGNAR_ROL", asignacion)
    await db.commit()
    return UsuarioOut.model_validate(await _usuario_con_roles(db, usuario.id_usuario))


@router.put(
    "/usuarios/{usuario_id}",
    response_model=UsuarioOut,
    summary="Editar usuario",
    description=(
        "Edita datos, estado y (opcionalmente) el conjunto de roles activos. "
        "No permite cambiar la contraseña: usar /cambiar-password."
    ),
)
async def editar_usuario(
    usuario_id: int,
    body: UsuarioUpdate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "editar")),
) -> UsuarioOut:
    usuario = await _usuario_con_roles(db, usuario_id)
    datos = body.model_dump(exclude_unset=True)
    nuevos_roles = datos.pop("roles", None)

    await _validar_usuario_unico(
        db, datos.get("nombre_usuario"), datos.get("correo_institucional"), excluir_id=usuario_id
    )
    if "estado" in datos:
        datos["estado"] = transicionar("usuario", usuario.estado, datos["estado"], TRANSICIONES_USUARIO)
    for campo, valor in datos.items():
        setattr(usuario, campo, valor)
    await auditar_escritura(db, actor, "core", "EDITAR", usuario)

    if nuevos_roles is not None:
        deseados = await _validar_roles_activos(db, nuevos_roles)
        actuales = {a.id_rol: a for a in usuario.roles}
        for id_rol, asignacion in actuales.items():
            estado = "activo" if id_rol in deseados else "inactivo"
            if asignacion.estado != estado:
                asignacion.estado = estado
                accion = "ASIGNAR_ROL" if estado == "activo" else "QUITAR_ROL"
                await auditar_escritura(db, actor, "core", accion, asignacion)
        for id_rol in sorted(deseados - actuales.keys()):
            asignacion = UsuarioRol(id_usuario=usuario_id, id_rol=id_rol)
            db.add(asignacion)
            await auditar_escritura(db, actor, "core", "ASIGNAR_ROL", asignacion)

    await db.commit()
    return UsuarioOut.model_validate(await _usuario_con_roles(db, usuario_id))


@router.post(
    "/usuarios/{usuario_id}/cambiar-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Cambiar la contraseña propia",
    description="El usuario autenticado cambia su propia contraseña proporcionando la actual.",
)
async def cambiar_password(
    usuario_id: int,
    body: CambiarPasswordIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(get_actor),
) -> None:
    usuario = actor.usuario
    if usuario.id_usuario != usuario_id:
        await registrar_denegado(actor, modulo="core", recurso=request.url.path)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo puede cambiar su propia contraseña.",
        )
    if not verify_password(body.contrasena_actual, usuario.contrasena_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contraseña actual no es correcta.",
        )
    usuario.contrasena_hash = hash_password(body.contrasena_nueva)
    await auditar_escritura(db, actor, "core", "CAMBIAR_PASSWORD", usuario)
    await db.commit()


@router.post(
    "/usuarios/{usuario_id}/roles",
    response_model=UsuarioRolOut,
    status_code=status.HTTP_201_CREATED,
    summary="Asignar rol a usuario",
)
async def asignar_rol(
    usuario_id: int,
    body: AsignarRolIn,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
) -> UsuarioRolOut:
    usuario = await _usuario_con_roles(db, usuario_id)
    await _validar_roles_activos(db, [body.id_rol])
    asignacion = next((a for a in usuario.roles if a.id_rol == body.id_rol), None)
    if asignacion is not None and asignacion.estado == "activo":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El usuario ya tiene asignado ese rol.",
        )
    if asignacion is None:
        asignacion = UsuarioRol(id_usuario=usuario_id, id_rol=body.id_rol)
        db.add(asignacion)
    else:
        asignacion.estado = "activo"
    await auditar_escritura(db, actor, "core", "ASIGNAR_ROL", asignacion)
    await db.commit()
    await db.refresh(asignacion, attribute_names=["rol", "fecha_asignacion"])
    return UsuarioRolOut.model_validate(asignacion)


@router.delete(
    "/usuarios/{usuario_id}/roles/{rol_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Quitar rol a usuario (baja lógica)",
)
async def quitar_rol(
    usuario_id: int,
    rol_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "eliminar")),
) -> None:
    usuario = await _usuario_con_roles(db, usuario_id)
    asignacion = next(
        (a for a in usuario.roles if a.id_rol == rol_id and a.estado == "activo"), None
    )
    if asignacion is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El usuario no tiene asignado ese rol.",
        )
    asignacion.estado = "inactivo"
    await auditar_escritura(db, actor, "core", "QUITAR_ROL", asignacion)
    await db.commit()


# ─── Roles ─────────────────────────────────────────────────────────────────────

@router.get("/roles", response_model=list[RolOut], summary="Listar roles")
async def listar_roles(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    estado: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    query = select(Rol).order_by(Rol.id_rol)
    if estado:
        query = query.where(Rol.estado == estado)
    result = await db.execute(query.offset(skip).limit(limit))
    return result.scalars().all()


async def _validar_nombre_rol_unico(db: AsyncSession, nombre: str, excluir_id: int | None = None) -> None:
    query = select(Rol.id_rol).where(Rol.nombre == nombre)
    if excluir_id is not None:
        query = query.where(Rol.id_rol != excluir_id)
    if (await db.execute(query)).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un rol con el nombre '{nombre}'.",
        )


@router.post(
    "/roles",
    response_model=RolOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear rol",
)
async def crear_rol(
    body: RolCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
):
    await _validar_nombre_rol_unico(db, body.nombre)
    obj = Rol(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "core", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.get("/roles/{rol_id}", response_model=RolOut, summary="Obtener rol por ID")
async def obtener_rol(
    rol_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    return await _get_or_404(db, Rol, rol_id, "id_rol")


def _proteger_rol_administrador(rol: Rol, nombre: str | None, estado: str | None) -> None:
    """El rol administrador no se puede renombrar ni desactivar (evita perder el acceso total)."""
    if rol.nombre != ROL_ADMINISTRADOR:
        return
    if (nombre is not None and nombre != ROL_ADMINISTRADOR) or (
        estado is not None and estado != "activo"
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El rol 'administrador' no se puede renombrar ni desactivar.",
        )


@router.put("/roles/{rol_id}", response_model=RolOut, summary="Editar rol")
async def editar_rol(
    rol_id: int,
    body: RolUpdate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "editar")),
):
    obj = await _get_or_404(db, Rol, rol_id, "id_rol")
    datos = body.model_dump(exclude_unset=True)
    _proteger_rol_administrador(obj, datos.get("nombre"), datos.get("estado"))
    if "nombre" in datos:
        await _validar_nombre_rol_unico(db, datos["nombre"], excluir_id=rol_id)
    for k, v in datos.items():
        setattr(obj, k, v)
    await auditar_escritura(db, actor, "core", "EDITAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete(
    "/roles/{rol_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desactivar rol (baja lógica)",
)
async def desactivar_rol(
    rol_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "eliminar")),
):
    obj = await _get_or_404(db, Rol, rol_id, "id_rol")
    _proteger_rol_administrador(obj, None, "inactivo")
    obj.estado = "inactivo"
    await auditar_escritura(db, actor, "core", "ELIMINAR", obj)
    await db.commit()


# ─── Helper genérico ───────────────────────────────────────────────────────────

async def _get_or_404(db: AsyncSession, model, entity_id: int, pk_column: str):
    result = await db.execute(select(model).where(getattr(model, pk_column) == entity_id))
    obj = result.scalar_one_or_none()
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{model.__name__} con id {entity_id} no encontrado.",
        )
    return obj


# ─── Permisos ──────────────────────────────────────────────────────────────────

@router.get(
    "/permisos",
    response_model=list[PermisoOut],
    summary="Listar permisos",
)
async def listar_permisos(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    result = await db.execute(select(Permiso).offset(skip).limit(limit))
    return result.scalars().all()


@router.post(
    "/permisos",
    response_model=PermisoOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear permiso",
)
async def crear_permiso(
    body: PermisoCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
):
    obj = Permiso(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "core", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.put(
    "/permisos/{permiso_id}",
    response_model=PermisoOut,
    summary="Actualizar permiso",
)
async def actualizar_permiso(
    permiso_id: int,
    body: PermisoCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "editar")),
):
    obj = await _get_or_404(db, Permiso, permiso_id, "id_permiso")
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    await auditar_escritura(db, actor, "core", "EDITAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete(
    "/permisos/{permiso_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desactivar permiso",
)
async def desactivar_permiso(
    permiso_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "eliminar")),
):
    obj = await _get_or_404(db, Permiso, permiso_id, "id_permiso")
    obj.estado = False
    await auditar_escritura(db, actor, "core", "ELIMINAR", obj)
    await db.commit()


# ─── Modulos ───────────────────────────────────────────────────────────────────

@router.get(
    "/modulos",
    response_model=list[ModuloOut],
    summary="Listar módulos",
)
async def listar_modulos(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    result = await db.execute(select(Modulo).offset(skip).limit(limit))
    return result.scalars().all()


@router.post(
    "/modulos",
    response_model=ModuloOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear módulo",
)
async def crear_modulo(
    body: ModuloCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
):
    obj = Modulo(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "core", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.put(
    "/modulos/{modulo_id}",
    response_model=ModuloOut,
    summary="Actualizar módulo",
)
async def actualizar_modulo(
    modulo_id: int,
    body: ModuloCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "editar")),
):
    obj = await _get_or_404(db, Modulo, modulo_id, "id_modulo")
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    await auditar_escritura(db, actor, "core", "EDITAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete(
    "/modulos/{modulo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desactivar módulo",
)
async def desactivar_modulo(
    modulo_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "eliminar")),
):
    obj = await _get_or_404(db, Modulo, modulo_id, "id_modulo")
    obj.estado = False
    await auditar_escritura(db, actor, "core", "ELIMINAR", obj)
    await db.commit()


# ─── Unidades ──────────────────────────────────────────────────────────────────

@router.get(
    "/unidades",
    response_model=list[UnidadOut],
    summary="Listar unidades",
)
async def listar_unidades(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    result = await db.execute(select(Unidad).offset(skip).limit(limit))
    return result.scalars().all()


@router.post(
    "/unidades",
    response_model=UnidadOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear unidad",
)
async def crear_unidad(
    body: UnidadCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
):
    obj = Unidad(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "core", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.put(
    "/unidades/{unidad_id}",
    response_model=UnidadOut,
    summary="Actualizar unidad",
)
async def actualizar_unidad(
    unidad_id: int,
    body: UnidadCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "editar")),
):
    obj = await _get_or_404(db, Unidad, unidad_id, "id_unidad")
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    await auditar_escritura(db, actor, "core", "EDITAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete(
    "/unidades/{unidad_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desactivar unidad",
)
async def desactivar_unidad(
    unidad_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "eliminar")),
):
    obj = await _get_or_404(db, Unidad, unidad_id, "id_unidad")
    obj.estado = False
    await auditar_escritura(db, actor, "core", "ELIMINAR", obj)
    await db.commit()


# ─── Estudiantes ───────────────────────────────────────────────────────────────

@router.get(
    "/estudiantes",
    response_model=list[EstudianteOut],
    summary="Listar estudiantes",
)
async def listar_estudiantes(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    result = await db.execute(select(Estudiante).offset(skip).limit(limit))
    return result.scalars().all()


@router.post(
    "/estudiantes",
    response_model=EstudianteOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear estudiante",
)
async def crear_estudiante(
    body: EstudianteCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
):
    obj = Estudiante(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "core", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.put(
    "/estudiantes/{estudiante_id}",
    response_model=EstudianteOut,
    summary="Actualizar estudiante",
)
async def actualizar_estudiante(
    estudiante_id: int,
    body: EstudianteCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "editar")),
):
    obj = await _get_or_404(db, Estudiante, estudiante_id, "id_estudiante")
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    await auditar_escritura(db, actor, "core", "EDITAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete(
    "/estudiantes/{estudiante_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desactivar estudiante",
)
async def desactivar_estudiante(
    estudiante_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "eliminar")),
):
    obj = await _get_or_404(db, Estudiante, estudiante_id, "id_estudiante")
    obj.estado = False
    await auditar_escritura(db, actor, "core", "ELIMINAR", obj)
    await db.commit()


# ─── Empleados ─────────────────────────────────────────────────────────────────

@router.get(
    "/empleados",
    response_model=list[EmpleadoOut],
    summary="Listar empleados",
)
async def listar_empleados(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    result = await db.execute(select(Empleado).offset(skip).limit(limit))
    return result.scalars().all()


@router.post(
    "/empleados",
    response_model=EmpleadoOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear empleado",
)
async def crear_empleado(
    body: EmpleadoCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
):
    obj = Empleado(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "core", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.put(
    "/empleados/{empleado_id}",
    response_model=EmpleadoOut,
    summary="Actualizar empleado",
)
async def actualizar_empleado(
    empleado_id: int,
    body: EmpleadoCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "editar")),
):
    obj = await _get_or_404(db, Empleado, empleado_id, "id_empleado")
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    await auditar_escritura(db, actor, "core", "EDITAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete(
    "/empleados/{empleado_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desactivar empleado",
)
async def desactivar_empleado(
    empleado_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "eliminar")),
):
    obj = await _get_or_404(db, Empleado, empleado_id, "id_empleado")
    obj.estado = False
    await auditar_escritura(db, actor, "core", "ELIMINAR", obj)
    await db.commit()


# ─── Catalogos Academicos ──────────────────────────────────────────────────────

@router.get(
    "/catalogos-academicos",
    response_model=list[CatalogoAcademicoOut],
    summary="Listar catálogos académicos",
)
async def listar_catalogos_academicos(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    result = await db.execute(select(CatalogoAcademico).offset(skip).limit(limit))
    return result.scalars().all()


@router.post(
    "/catalogos-academicos",
    response_model=CatalogoAcademicoOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear catálogo académico",
)
async def crear_catalogo_academico(
    body: CatalogoAcademicoCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
):
    obj = CatalogoAcademico(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "core", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.put(
    "/catalogos-academicos/{catalogo_id}",
    response_model=CatalogoAcademicoOut,
    summary="Actualizar catálogo académico",
)
async def actualizar_catalogo_academico(
    catalogo_id: int,
    body: CatalogoAcademicoCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "editar")),
):
    obj = await _get_or_404(db, CatalogoAcademico, catalogo_id, "id_catalogo")
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    await auditar_escritura(db, actor, "core", "EDITAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete(
    "/catalogos-academicos/{catalogo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desactivar catálogo académico",
)
async def desactivar_catalogo_academico(
    catalogo_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "eliminar")),
):
    obj = await _get_or_404(db, CatalogoAcademico, catalogo_id, "id_catalogo")
    obj.estado = False
    await auditar_escritura(db, actor, "core", "ELIMINAR", obj)
    await db.commit()


# ─── Academic Programs ─────────────────────────────────────────────────────────

@router.get(
    "/academic-programs",
    response_model=list[AcademicProgramOut],
    summary="Listar programas académicos",
)
async def listar_academic_programs(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    result = await db.execute(select(AcademicProgram).offset(skip).limit(limit))
    return result.scalars().all()


@router.post(
    "/academic-programs",
    response_model=AcademicProgramOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear programa académico",
)
async def crear_academic_program(
    body: AcademicProgramCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
):
    obj = AcademicProgram(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "core", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.get(
    "/academic-programs/{program_id}",
    response_model=AcademicProgramOut,
    summary="Obtener programa académico por ID",
)
async def obtener_academic_program(
    program_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    return await _get_or_404(db, AcademicProgram, program_id, "id_program")


@router.put(
    "/academic-programs/{program_id}",
    response_model=AcademicProgramOut,
    summary="Actualizar programa académico",
)
async def actualizar_academic_program(
    program_id: int,
    body: AcademicProgramCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "editar")),
):
    obj = await _get_or_404(db, AcademicProgram, program_id, "id_program")
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    await auditar_escritura(db, actor, "core", "EDITAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete(
    "/academic-programs/{program_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desactivar programa académico",
)
async def desactivar_academic_program(
    program_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "eliminar")),
):
    obj = await _get_or_404(db, AcademicProgram, program_id, "id_program")
    obj.estado = False
    await auditar_escritura(db, actor, "core", "ELIMINAR", obj)
    await db.commit()


# ─── Academic Periods ──────────────────────────────────────────────────────────

@router.get(
    "/academic-periods",
    response_model=list[AcademicPeriodOut],
    summary="Listar periodos académicos",
)
async def listar_academic_periods(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    result = await db.execute(select(AcademicPeriod).offset(skip).limit(limit))
    return result.scalars().all()


@router.post(
    "/academic-periods",
    response_model=AcademicPeriodOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear periodo académico",
)
async def crear_academic_period(
    body: AcademicPeriodCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
):
    obj = AcademicPeriod(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "core", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.get(
    "/academic-periods/{period_id}",
    response_model=AcademicPeriodOut,
    summary="Obtener periodo académico por ID",
)
async def obtener_academic_period(
    period_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    return await _get_or_404(db, AcademicPeriod, period_id, "id_period")


@router.put(
    "/academic-periods/{period_id}",
    response_model=AcademicPeriodOut,
    summary="Actualizar periodo académico",
)
async def actualizar_academic_period(
    period_id: int,
    body: AcademicPeriodCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "editar")),
):
    obj = await _get_or_404(db, AcademicPeriod, period_id, "id_period")
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    await auditar_escritura(db, actor, "core", "EDITAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete(
    "/academic-periods/{period_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desactivar periodo académico",
)
async def desactivar_academic_period(
    period_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "eliminar")),
):
    obj = await _get_or_404(db, AcademicPeriod, period_id, "id_period")
    obj.estado = False
    await auditar_escritura(db, actor, "core", "ELIMINAR", obj)
    await db.commit()


# ─── Campus ────────────────────────────────────────────────────────────────────

@router.get(
    "/campus",
    response_model=list[CampusOut],
    summary="Listar campus",
)
async def listar_campus(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    result = await db.execute(select(Campus).offset(skip).limit(limit))
    return result.scalars().all()


@router.post(
    "/campus",
    response_model=CampusOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear campus",
)
async def crear_campus(
    body: CampusCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
):
    obj = Campus(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "core", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.get(
    "/campus/{campus_id}",
    response_model=CampusOut,
    summary="Obtener campus por ID",
)
async def obtener_campus(
    campus_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    return await _get_or_404(db, Campus, campus_id, "id_campus")


@router.put(
    "/campus/{campus_id}",
    response_model=CampusOut,
    summary="Actualizar campus",
)
async def actualizar_campus(
    campus_id: int,
    body: CampusCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "editar")),
):
    obj = await _get_or_404(db, Campus, campus_id, "id_campus")
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    await auditar_escritura(db, actor, "core", "EDITAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete(
    "/campus/{campus_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desactivar campus",
)
async def desactivar_campus(
    campus_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "eliminar")),
):
    obj = await _get_or_404(db, Campus, campus_id, "id_campus")
    obj.estado = False
    await auditar_escritura(db, actor, "core", "ELIMINAR", obj)
    await db.commit()


# ─── Academic Modalities ───────────────────────────────────────────────────────

@router.get(
    "/academic-modalities",
    response_model=list[AcademicModalityOut],
    summary="Listar modalidades académicas",
)
async def listar_academic_modalities(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    result = await db.execute(select(AcademicModality).offset(skip).limit(limit))
    return result.scalars().all()


@router.post(
    "/academic-modalities",
    response_model=AcademicModalityOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear modalidad académica",
)
async def crear_academic_modality(
    body: AcademicModalityCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
):
    obj = AcademicModality(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "core", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.get(
    "/academic-modalities/{modality_id}",
    response_model=AcademicModalityOut,
    summary="Obtener modalidad académica por ID",
)
async def obtener_academic_modality(
    modality_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    return await _get_or_404(db, AcademicModality, modality_id, "id_modality")


@router.put(
    "/academic-modalities/{modality_id}",
    response_model=AcademicModalityOut,
    summary="Actualizar modalidad académica",
)
async def actualizar_academic_modality(
    modality_id: int,
    body: AcademicModalityCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "editar")),
):
    obj = await _get_or_404(db, AcademicModality, modality_id, "id_modality")
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    await auditar_escritura(db, actor, "core", "EDITAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete(
    "/academic-modalities/{modality_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desactivar modalidad académica",
)
async def desactivar_academic_modality(
    modality_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "eliminar")),
):
    obj = await _get_or_404(db, AcademicModality, modality_id, "id_modality")
    obj.estado = False
    await auditar_escritura(db, actor, "core", "ELIMINAR", obj)
    await db.commit()


# ─── Academic Parallels ────────────────────────────────────────────────────────

@router.get(
    "/academic-parallels",
    response_model=list[AcademicParallelOut],
    summary="Listar paralelos académicos",
)
async def listar_academic_parallels(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    result = await db.execute(select(AcademicParallel).offset(skip).limit(limit))
    return result.scalars().all()


@router.post(
    "/academic-parallels",
    response_model=AcademicParallelOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear paralelo académico",
)
async def crear_academic_parallel(
    body: AcademicParallelCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
):
    obj = AcademicParallel(**body.model_dump())
    db.add(obj)
    await auditar_escritura(db, actor, "core", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.get(
    "/academic-parallels/{parallel_id}",
    response_model=AcademicParallelOut,
    summary="Obtener paralelo académico por ID",
)
async def obtener_academic_parallel(
    parallel_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    return await _get_or_404(db, AcademicParallel, parallel_id, "id_parallel")


@router.put(
    "/academic-parallels/{parallel_id}",
    response_model=AcademicParallelOut,
    summary="Actualizar paralelo académico",
)
async def actualizar_academic_parallel(
    parallel_id: int,
    body: AcademicParallelCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "editar")),
):
    obj = await _get_or_404(db, AcademicParallel, parallel_id, "id_parallel")
    for k, v in body.model_dump().items():
        setattr(obj, k, v)
    await auditar_escritura(db, actor, "core", "EDITAR", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete(
    "/academic-parallels/{parallel_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desactivar paralelo académico",
)
async def desactivar_academic_parallel(
    parallel_id: int,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "eliminar")),
):
    obj = await _get_or_404(db, AcademicParallel, parallel_id, "id_parallel")
    obj.estado = False
    await auditar_escritura(db, actor, "core", "ELIMINAR", obj)
    await db.commit()


# ─── Detalle por ID (GET individuales) ─────────────────────────────────────────

@router.get(
    "/personas/{persona_id}",
    response_model=PersonaOut,
    summary="Obtener persona por ID",
)
async def obtener_persona(
    persona_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    obj = await _get_or_404(db, Persona, persona_id, "id_persona")
    return obj


@router.get(
    "/usuarios/{usuario_id}",
    response_model=UsuarioOut,
    summary="Obtener usuario por ID",
)
async def obtener_usuario(
    usuario_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    result = await db.execute(
        select(Usuario)
        .options(selectinload(Usuario.roles).selectinload(UsuarioRol.rol))
        .where(Usuario.id_usuario == usuario_id)
    )
    obj = result.scalar_one_or_none()
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Usuario con id {usuario_id} no encontrado.",
        )
    return obj


@router.get(
    "/permisos/{permiso_id}",
    response_model=PermisoOut,
    summary="Obtener permiso por ID",
)
async def obtener_permiso(
    permiso_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    return await _get_or_404(db, Permiso, permiso_id, "id_permiso")


@router.get(
    "/modulos/{modulo_id}",
    response_model=ModuloOut,
    summary="Obtener módulo por ID",
)
async def obtener_modulo(
    modulo_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    return await _get_or_404(db, Modulo, modulo_id, "id_modulo")


@router.get(
    "/unidades/{unidad_id}",
    response_model=UnidadOut,
    summary="Obtener unidad por ID",
)
async def obtener_unidad(
    unidad_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    return await _get_or_404(db, Unidad, unidad_id, "id_unidad")


@router.get(
    "/estudiantes/{estudiante_id}",
    response_model=EstudianteOut,
    summary="Obtener estudiante por ID",
)
async def obtener_estudiante(
    estudiante_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    return await _get_or_404(db, Estudiante, estudiante_id, "id_estudiante")


@router.get(
    "/empleados/{empleado_id}",
    response_model=EmpleadoOut,
    summary="Obtener empleado por ID",
)
async def obtener_empleado(
    empleado_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    return await _get_or_404(db, Empleado, empleado_id, "id_empleado")


@router.get(
    "/catalogos-academicos/{catalogo_id}",
    response_model=CatalogoAcademicoOut,
    summary="Obtener catálogo académico por ID",
)
async def obtener_catalogo_academico(
    catalogo_id: int,
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    return await _get_or_404(db, CatalogoAcademico, catalogo_id, "id_catalogo")




# ─── Búsqueda centralizada (RF-CORE-03) ────────────────────────────────────────

def _patron_ilike(q: str) -> str:
    """'%q%' escapando los comodines de LIKE presentes en el texto del usuario."""
    escapado = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escapado}%"


@router.get(
    "/buscar",
    response_model=BusquedaOut,
    summary="Búsqueda centralizada de personas y usuarios",
    description=(
        "Búsqueda parcial (ILIKE) en personas (cédula, nombres, apellidos, correo) "
        "y usuarios (nombre_usuario, correo_institucional). Paginada, máximo 50 por página."
    ),
)
async def buscar(
    q: str = Query(..., min_length=2, max_length=100, description="Texto a buscar (parcial)."),
    tipo: str = Query(default="todos", pattern="^(todos|personas|usuarios)$"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
) -> BusquedaOut:
    patron = _patron_ilike(q.strip())
    consultas = []
    if tipo in ("todos", "personas"):
        consultas.append(
            select(
                literal("persona").label("tipo"),
                Persona.id_persona.label("id"),
                (Persona.nombres + " " + Persona.apellidos).label("titulo"),
                Persona.cedula.label("detalle"),
            ).where(
                or_(*(
                    col.ilike(patron, escape="\\")
                    for col in (Persona.cedula, Persona.nombres, Persona.apellidos, Persona.correo)
                ))
            )
        )
    if tipo in ("todos", "usuarios"):
        consultas.append(
            select(
                literal("usuario").label("tipo"),
                Usuario.id_usuario.label("id"),
                Usuario.nombre_usuario.label("titulo"),
                Usuario.correo_institucional.label("detalle"),
            ).where(
                or_(
                    Usuario.nombre_usuario.ilike(patron, escape="\\"),
                    Usuario.correo_institucional.ilike(patron, escape="\\"),
                )
            )
        )
    resultados = (union_all(*consultas) if len(consultas) > 1 else consultas[0]).subquery()
    total = await db.scalar(select(func.count()).select_from(resultados))
    filas = await db.execute(
        select(resultados)
        .order_by(resultados.c.tipo, resultados.c.titulo, resultados.c.id)
        .offset(skip)
        .limit(limit)
    )
    return BusquedaOut(
        total=total or 0,
        skip=skip,
        limit=limit,
        items=[BusquedaItem(**fila._mapping) for fila in filas],
    )


# ─── Notificaciones (RF-CORE-06) ───────────────────────────────────────────────

@router.get(
    "/notificaciones",
    response_model=list[NotificacionOut],
    summary="Listar notificaciones (administración)",
)
async def listar_notificaciones(
    id_destinatario: int | None = Query(default=None),
    leida: bool | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
):
    query = select(Notificacion).order_by(Notificacion.id_notificacion.desc())
    if id_destinatario is not None:
        query = query.where(Notificacion.id_destinatario == id_destinatario)
    if leida is not None:
        query = query.where(Notificacion.leida.is_(leida))
    return (await db.execute(query.offset(skip).limit(limit))).scalars().all()


@router.get(
    "/notificaciones/mias",
    response_model=list[NotificacionOut],
    summary="Mi bandeja de notificaciones",
    description="Notificaciones del usuario autenticado. Solo requiere JWT.",
)
async def mis_notificaciones(
    leida: bool | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(get_actor),
):
    query = (
        select(Notificacion)
        .where(Notificacion.id_destinatario == actor.usuario.id_usuario)
        .order_by(Notificacion.id_notificacion.desc())
    )
    if leida is not None:
        query = query.where(Notificacion.leida.is_(leida))
    return (await db.execute(query.offset(skip).limit(limit))).scalars().all()


@router.post(
    "/notificaciones",
    response_model=NotificacionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear notificación",
    description=(
        "Persiste la notificación. Con enviar_correo=true encola (Celery) un correo al "
        "correo institucional del destinatario; si el broker no responde, la notificación "
        "queda guardada igual y el error se registra en log."
    ),
)
async def crear_notificacion(
    body: NotificacionCreate,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "crear")),
):
    destinatario = await _get_or_404(db, Usuario, body.id_destinatario, "id_usuario")
    obj = Notificacion(
        id_destinatario=body.id_destinatario, tipo=body.tipo, mensaje=body.mensaje
    )
    db.add(obj)
    await auditar_escritura(db, actor, "core", "CREAR", obj)
    await db.commit()
    await db.refresh(obj)

    if body.enviar_correo:
        try:
            # retry=False: si el broker no está disponible, no bloquear la petición.
            enviar_correo.apply_async(
                args=[destinatario.correo_institucional, f"ITQ Conecta: {body.tipo}", body.mensaje],
                retry=False,
            )
        except Exception:  # noqa: BLE001 — la notificación ya está persistida
            logger.exception("No se pudo encolar el correo de la notificación %s", obj.id_notificacion)
    return obj


@router.put(
    "/notificaciones/{notificacion_id}/leida",
    response_model=NotificacionOut,
    summary="Marcar notificación como leída",
    description="Solo el destinatario puede marcar su notificación.",
)
async def marcar_notificacion_leida(
    notificacion_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(get_actor),
):
    obj = await _get_or_404(db, Notificacion, notificacion_id, "id_notificacion")
    if obj.id_destinatario != actor.usuario.id_usuario:
        await registrar_denegado(actor, modulo="core", recurso=request.url.path)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el destinatario puede marcar la notificación.",
        )
    obj.leida = True
    await auditar_escritura(db, actor, "core", "MARCAR_LEIDA", obj)
    await db.commit()
    await db.refresh(obj)
    return obj


# ─── Reportes / exportaciones (RF-CORE-08) ─────────────────────────────────────

@router.get(
    "/reportes/usuarios",
    response_model=ReporteUsuariosOut,
    summary="Reporte de usuarios",
)
async def reporte_usuarios(
    db: AsyncSession = Depends(get_db),
    _: Actor = Depends(require_permission("core", "ver")),
) -> ReporteUsuariosOut:
    usuarios = (await db.execute(select(Usuario).order_by(Usuario.id_usuario))).scalars().all()
    return ReporteUsuariosOut(
        total=len(usuarios),
        usuarios=[ReporteUsuarioItem.model_validate(u) for u in usuarios],
    )


COLUMNAS_USUARIOS = ["id_usuario", "nombre_usuario", "correo_institucional", "estado", "fecha_creacion", "roles"]
COLUMNAS_PERSONAS = ["id_persona", "cedula", "nombres", "apellidos", "correo", "telefono", "estado"]
FORMATO_EXPORTACION = Query(default="csv", pattern="^(csv|xlsx)$")


def _archivo_exportado(nombre: str, columnas: list[str], filas: list[list], formato: str) -> Response:
    """Genera la respuesta CSV (UTF-8 con BOM, para Excel) o XLSX como adjunto."""
    marca = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filas = [["" if v is None else (v.isoformat() if isinstance(v, datetime) else v) for v in f] for f in filas]
    if formato == "csv":
        buffer = io.StringIO()
        escritor = csv.writer(buffer)
        escritor.writerow(columnas)
        escritor.writerows(filas)
        contenido = ("﻿" + buffer.getvalue()).encode("utf-8")
        media_type = "text/csv; charset=utf-8"
    else:
        libro = Workbook(write_only=True)
        hoja = libro.create_sheet(nombre)
        hoja.append(columnas)
        for fila in filas:
            hoja.append(fila)
        buffer_bin = io.BytesIO()
        libro.save(buffer_bin)
        contenido = buffer_bin.getvalue()
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(
        content=contenido,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{nombre}_{marca}.{formato}"'},
    )


@router.get(
    "/reportes/usuarios/exportar",
    summary="Exportar usuarios (CSV/XLSX)",
    description="Requiere el permiso core:exportar. Cada exportación queda en core.auditoria (EXPORTAR).",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {}}}},
)
async def exportar_usuarios(
    formato: str = FORMATO_EXPORTACION,
    estado: str | None = Query(default=None),
    id_rol: int | None = Query(default=None, description="Solo usuarios con este rol activo."),
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "exportar")),
) -> Response:
    query = (
        select(Usuario)
        .options(selectinload(Usuario.roles).selectinload(UsuarioRol.rol))
        .order_by(Usuario.id_usuario)
    )
    if estado:
        query = query.where(Usuario.estado == estado)
    if id_rol is not None:
        query = query.where(
            Usuario.roles.any((UsuarioRol.id_rol == id_rol) & (UsuarioRol.estado == "activo"))
        )
    usuarios = (await db.execute(query)).scalars().all()
    filas = [
        [
            u.id_usuario, u.nombre_usuario, u.correo_institucional, u.estado, u.fecha_creacion,
            ", ".join(sorted(a.rol.nombre for a in u.roles if a.estado == "activo")),
        ]
        for u in usuarios
    ]
    await auditar_escritura(db, actor, "core", "EXPORTAR", tabla_afectada="core.usuarios")
    await db.commit()
    return _archivo_exportado("usuarios", COLUMNAS_USUARIOS, filas, formato)


@router.get(
    "/reportes/personas/exportar",
    summary="Exportar personas (CSV/XLSX)",
    description="Requiere el permiso core:exportar. Cada exportación queda en core.auditoria (EXPORTAR).",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {}}}},
)
async def exportar_personas(
    formato: str = FORMATO_EXPORTACION,
    estado: str | None = Query(default=None),
    q: str | None = Query(default=None, min_length=2, max_length=100, description="Filtro parcial por cédula, nombres o apellidos."),
    db: AsyncSession = Depends(get_db),
    actor: Actor = Depends(require_permission("core", "exportar")),
) -> Response:
    query = select(Persona).order_by(Persona.id_persona)
    if estado:
        query = query.where(Persona.estado == estado)
    if q:
        patron = _patron_ilike(q.strip())
        query = query.where(or_(*(
            c.ilike(patron, escape="\\") for c in (Persona.cedula, Persona.nombres, Persona.apellidos)
        )))
    personas = (await db.execute(query)).scalars().all()
    filas = [[getattr(p, c) for c in COLUMNAS_PERSONAS] for p in personas]
    await auditar_escritura(db, actor, "core", "EXPORTAR", tabla_afectada="core.personas")
    await db.commit()
    return _archivo_exportado("personas", COLUMNAS_PERSONAS, filas, formato)
