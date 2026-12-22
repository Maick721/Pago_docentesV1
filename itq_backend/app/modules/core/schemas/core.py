"""
app/modules/core/schemas/core.py
DTOs Pydantic v2 para el módulo Core: Personas, Usuarios, Roles, catálogos académicos y más.
"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ─── Persona ─────────────────────────────────────────────────────────────────

class PersonaBase(BaseModel):
    cedula: str = Field(..., min_length=5, max_length=20, description="Número de cédula.")
    nombres: str = Field(..., min_length=1, max_length=150)
    apellidos: str = Field(..., min_length=1, max_length=150)
    correo: str | None = Field(None, max_length=255)
    telefono: str | None = Field(None, max_length=20)
    estado: str = Field(default="activo", max_length=20)


class PersonaCreate(PersonaBase):
    """DTO para crear una nueva persona."""
    pass


class PersonaOut(PersonaBase):
    """DTO de respuesta con datos de una persona."""
    id_persona: int

    model_config = {"from_attributes": True}


# ─── Rol ─────────────────────────────────────────────────────────────────────

class RolCreate(BaseModel):
    """DTO para crear un rol."""
    nombre: str = Field(..., min_length=3, max_length=100)
    descripcion: str | None = Field(None, max_length=5000)
    estado: str = Field(default="activo", max_length=20)


class RolUpdate(BaseModel):
    """DTO para editar un rol (campos opcionales)."""
    model_config = ConfigDict(extra="forbid")

    nombre: str | None = Field(None, min_length=3, max_length=100)
    descripcion: str | None = Field(None, max_length=5000)
    estado: str | None = Field(None, max_length=20)


class RolOut(BaseModel):
    """DTO de respuesta con datos de un rol."""
    id_rol: int
    nombre: str
    descripcion: str | None = None
    estado: str

    model_config = {"from_attributes": True}


# ─── Usuario ─────────────────────────────────────────────────────────────────

class UsuarioBase(BaseModel):
    nombre_usuario: str = Field(..., min_length=3, max_length=100)
    correo_institucional: str = Field(..., max_length=255)
    estado: str = Field(default="activo", max_length=20)


class UsuarioCreate(UsuarioBase):
    """DTO para crear un nuevo usuario."""
    id_persona: int | None = None
    contrasena: str = Field(..., min_length=8, description="Contraseña en texto plano.")
    roles: list[int] = Field(default_factory=list, description="IDs de roles a asignar.")


class UsuarioUpdate(BaseModel):
    """
    DTO para editar un usuario. La contraseña NO se cambia por aquí
    (extra="forbid" rechaza el campo con 422); usar /cambiar-password.
    Si se envía `roles`, reemplaza el conjunto de roles activos del usuario.
    """
    model_config = ConfigDict(extra="forbid")

    nombre_usuario: str | None = Field(None, min_length=3, max_length=100)
    correo_institucional: str | None = Field(None, max_length=255)
    estado: str | None = Field(None, max_length=20)
    id_persona: int | None = None
    roles: list[int] | None = None


class CambiarPasswordIn(BaseModel):
    """DTO para que un usuario cambie su propia contraseña."""
    contrasena_actual: str = Field(..., min_length=1)
    contrasena_nueva: str = Field(..., min_length=8)


class AsignarRolIn(BaseModel):
    """DTO para asignar un rol a un usuario."""
    id_rol: int


class UsuarioRolOut(BaseModel):
    """DTO de asignación usuario-rol con el rol anidado."""
    id_usuario_rol: int
    id_usuario: int
    id_rol: int
    fecha_asignacion: datetime
    estado: str
    rol: RolOut

    model_config = {"from_attributes": True}


class UsuarioOut(UsuarioBase):
    """DTO de respuesta con datos de un usuario (sin hash de contraseña)."""
    id_usuario: int
    id_persona: int | None = None
    fecha_creacion: datetime
    roles: list[UsuarioRolOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class UsuarioListOut(BaseModel):
    """DTO para listado paginado de usuarios."""
    total: int
    usuarios: list[UsuarioOut]


# ─── Permiso ───────────────────────────────────────────────────────────────────

class PermisoBase(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=100)
    descripcion: str | None = Field(None, max_length=5000)
    modulo: str | None = Field(None, max_length=100, description="Módulo RBAC, p. ej. 'core'.")
    accion: str | None = Field(None, max_length=100)
    estado: bool = Field(default=True)


class PermisoCreate(PermisoBase):
    """DTO para crear un nuevo permiso."""
    pass


class PermisoOut(PermisoBase):
    """DTO de respuesta de un permiso."""
    id_permiso: int

    model_config = {"from_attributes": True}


# ─── Modulo ────────────────────────────────────────────────────────────────────

class ModuloBase(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=100)
    descripcion: str | None = Field(None, max_length=5000)
    estado: bool = Field(default=True)


class ModuloCreate(ModuloBase):
    """DTO para crear un nuevo módulo."""
    pass


class ModuloOut(ModuloBase):
    """DTO de respuesta de un módulo."""
    id_modulo: int

    model_config = {"from_attributes": True}


# ─── Unidad ────────────────────────────────────────────────────────────────────

class UnidadBase(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=150)
    descripcion: str | None = Field(None, max_length=5000)
    estado: bool = Field(default=True)


class UnidadCreate(UnidadBase):
    """DTO para crear una nueva unidad."""
    pass


class UnidadOut(UnidadBase):
    """DTO de respuesta de una unidad."""
    id_unidad: int

    model_config = {"from_attributes": True}


# ─── Estudiante ────────────────────────────────────────────────────────────────

class EstudianteBase(BaseModel):
    id_persona: int | None = None
    codigo_estudiante: str | None = Field(None, max_length=50)
    estado: bool = Field(default=True)


class EstudianteCreate(EstudianteBase):
    """DTO para crear un nuevo estudiante."""
    pass


class EstudianteOut(EstudianteBase):
    """DTO de respuesta de un estudiante."""
    id_estudiante: int

    model_config = {"from_attributes": True}


# ─── Empleado ──────────────────────────────────────────────────────────────────

class EmpleadoBase(BaseModel):
    id_persona: int | None = None
    id_unidad: int | None = None
    codigo_empleado: str | None = Field(None, max_length=50)
    cargo: str | None = Field(None, max_length=100)
    fecha_ingreso: datetime | None = None
    estado: bool = Field(default=True)


class EmpleadoCreate(EmpleadoBase):
    """DTO para crear un nuevo empleado."""
    pass


class EmpleadoOut(EmpleadoBase):
    """DTO de respuesta de un empleado."""
    id_empleado: int

    model_config = {"from_attributes": True}


# ─── Catalogo Academico ────────────────────────────────────────────────────────

class CatalogoAcademicoBase(BaseModel):
    tipo: str | None = Field(None, max_length=100)
    codigo: str | None = Field(None, max_length=50)
    nombre: str | None = Field(None, max_length=150)
    descripcion: str | None = Field(None, max_length=5000)
    estado: bool = Field(default=True)


class CatalogoAcademicoCreate(CatalogoAcademicoBase):
    """DTO para crear un nuevo catálogo académico."""
    pass


class CatalogoAcademicoOut(CatalogoAcademicoBase):
    """DTO de respuesta de un catálogo académico."""
    id_catalogo: int

    model_config = {"from_attributes": True}


# ─── Academic Program ──────────────────────────────────────────────────────────

class AcademicProgramBase(BaseModel):
    codigo: str = Field(..., min_length=1, max_length=50, description="Código del programa académico.")
    nombre: str = Field(..., min_length=1, max_length=200)
    descripcion: str | None = Field(None, max_length=5000)
    estado: bool = Field(default=True)


class AcademicProgramCreate(AcademicProgramBase):
    """DTO para crear un programa académico."""
    pass


class AcademicProgramOut(AcademicProgramBase):
    """DTO de respuesta de un programa académico."""
    id_program: int

    model_config = {"from_attributes": True}


# ─── Academic Period ───────────────────────────────────────────────────────────

class AcademicPeriodBase(BaseModel):
    codigo: str = Field(..., min_length=1, max_length=50, description="Código del periodo académico.")
    nombre: str = Field(..., min_length=1, max_length=100)
    fecha_inicio: datetime | None = None
    fecha_fin: datetime | None = None
    estado: bool = Field(default=True)


class AcademicPeriodCreate(AcademicPeriodBase):
    """DTO para crear un periodo académico."""
    pass


class AcademicPeriodOut(AcademicPeriodBase):
    """DTO de respuesta de un periodo académico."""
    id_period: int

    model_config = {"from_attributes": True}


# ─── Campus ────────────────────────────────────────────────────────────────────

class CampusBase(BaseModel):
    codigo: str = Field(..., min_length=1, max_length=50, description="Código del campus.")
    nombre: str = Field(..., min_length=1, max_length=200)
    direccion: str | None = Field(None, max_length=5000)
    estado: bool = Field(default=True)


class CampusCreate(CampusBase):
    """DTO para crear un campus."""
    pass


class CampusOut(CampusBase):
    """DTO de respuesta de un campus."""
    id_campus: int

    model_config = {"from_attributes": True}


# ─── Academic Modality ─────────────────────────────────────────────────────────

class AcademicModalityBase(BaseModel):
    codigo: str = Field(..., min_length=1, max_length=50, description="Código de la modalidad académica.")
    nombre: str = Field(..., min_length=1, max_length=150)
    descripcion: str | None = Field(None, max_length=5000)
    estado: bool = Field(default=True)


class AcademicModalityCreate(AcademicModalityBase):
    """DTO para crear una modalidad académica."""
    pass


class AcademicModalityOut(AcademicModalityBase):
    """DTO de respuesta de una modalidad académica."""
    id_modality: int

    model_config = {"from_attributes": True}


# ─── Academic Parallel ─────────────────────────────────────────────────────────

class AcademicParallelBase(BaseModel):
    codigo: str = Field(..., min_length=1, max_length=50, description="Código del paralelo académico.")
    nombre: str = Field(..., min_length=1, max_length=100)
    descripcion: str | None = Field(None, max_length=5000)
    estado: bool = Field(default=True)


class AcademicParallelCreate(AcademicParallelBase):
    """DTO para crear un paralelo académico."""
    pass


class AcademicParallelOut(AcademicParallelBase):
    """DTO de respuesta de un paralelo académico."""
    id_parallel: int

    model_config = {"from_attributes": True}


# ─── Búsqueda centralizada (RF-CORE-03) ────────────────────────────────────────

class BusquedaItem(BaseModel):
    tipo: str = Field(..., description="'persona' o 'usuario'.")
    id: int
    titulo: str
    detalle: str | None = None


class BusquedaOut(BaseModel):
    total: int
    skip: int
    limit: int
    items: list[BusquedaItem]


# ─── Notificaciones (RF-CORE-06) ───────────────────────────────────────────────

class NotificacionCreate(BaseModel):
    id_destinatario: int
    tipo: str = Field(..., min_length=1, max_length=50)
    mensaje: str = Field(..., min_length=1)
    enviar_correo: bool = Field(
        default=False, description="Si es true, encola un correo al correo institucional del destinatario."
    )


class NotificacionOut(BaseModel):
    id_notificacion: int
    id_destinatario: int
    tipo: str
    mensaje: str
    leida: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ─── Reportes (RF-CORE-08) ─────────────────────────────────────────────────────

class ReporteUsuarioItem(BaseModel):
    id_usuario: int
    nombre_usuario: str
    correo_institucional: str
    estado: str
    fecha_creacion: datetime | None = None

    model_config = {"from_attributes": True}


class ReporteUsuariosOut(BaseModel):
    total: int
    usuarios: list[ReporteUsuarioItem]
