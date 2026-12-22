"""
app/modules/core/models/core.py
Modelos SQLAlchemy 2.0 para el esquema 'core':
  - Persona, Usuario, Rol, UsuarioRol, Auditoria, Notificacion
  - Permiso, RolPermiso, Modulo, Unidad, Estudiante, Empleado, CatalogoAcademico
  - AcademicProgram, AcademicPeriod, Campus, AcademicModality, AcademicParallel
"""
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Persona(Base):
    """
    core.personas — Registro maestro de personas físicas del ITQ.
    """
    __tablename__ = "personas"
    __table_args__ = {"schema": "core"}

    id_persona: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    cedula: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    nombres: Mapped[str] = mapped_column(String(150), nullable=False)
    apellidos: Mapped[str] = mapped_column(String(150), nullable=False)
    correo: Mapped[str | None] = mapped_column(String(255), nullable=True)
    telefono: Mapped[str | None] = mapped_column(String(20), nullable=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="activo")

    # Relaciones inversas
    usuario: Mapped["Usuario | None"] = relationship(back_populates="persona", uselist=False)
    estudiante: Mapped["Estudiante | None"] = relationship(back_populates="persona", uselist=False)
    empleado: Mapped["Empleado | None"] = relationship(back_populates="persona", uselist=False)

    def __repr__(self) -> str:
        return f"<Persona(id={self.id_persona}, cedula={self.cedula}, nombre={self.nombres} {self.apellidos})>"


class Usuario(Base):
    """
    core.usuarios — Cuentas de acceso al sistema ITQ Conecta.
    """
    __tablename__ = "usuarios"
    __table_args__ = {"schema": "core"}

    id_usuario: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    id_persona: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("core.personas.id_persona", ondelete="SET NULL"), nullable=True
    )
    nombre_usuario: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    correo_institucional: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    contrasena_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="activo")
    fecha_creacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # Relaciones
    persona: Mapped[Persona | None] = relationship(back_populates="usuario")
    roles: Mapped[list["UsuarioRol"]] = relationship(back_populates="usuario", lazy="selectin")
    auditorias: Mapped[list["Auditoria"]] = relationship(back_populates="usuario")

    def __repr__(self) -> str:
        return f"<Usuario(id={self.id_usuario}, usuario={self.nombre_usuario}, estado={self.estado})>"


class Rol(Base):
    """
    core.roles — Catálogo de roles del sistema.
    """
    __tablename__ = "roles"
    __table_args__ = {"schema": "core"}

    id_rol: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="activo")

    # Relación inversa
    asignaciones: Mapped[list["UsuarioRol"]] = relationship(back_populates="rol")

    def __repr__(self) -> str:
        return f"<Rol(id={self.id_rol}, nombre={self.nombre})>"


class UsuarioRol(Base):
    """
    core.usuario_rol — Asignación M:N de roles a usuarios.
    """
    __tablename__ = "usuario_rol"
    __table_args__ = {"schema": "core"}

    id_usuario_rol: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    id_usuario: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("core.usuarios.id_usuario", ondelete="CASCADE"), nullable=False
    )
    id_rol: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("core.roles.id_rol", ondelete="CASCADE"), nullable=False
    )
    fecha_asignacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="activo")

    # Relaciones
    usuario: Mapped[Usuario] = relationship(back_populates="roles")
    # selectin: las respuestas serializan el rol anidado y en async no hay lazy-load.
    rol: Mapped[Rol] = relationship(back_populates="asignaciones", lazy="selectin")

    def __repr__(self) -> str:
        return f"<UsuarioRol(usuario={self.id_usuario}, rol={self.id_rol})>"


class Auditoria(Base):
    """
    core.auditoria — Log de auditoría transversal del sistema.
    """
    __tablename__ = "auditoria"
    __table_args__ = {"schema": "core"}

    id_auditoria: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    id_usuario: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("core.usuarios.id_usuario", ondelete="SET NULL"), nullable=True
    )
    modulo: Mapped[str] = mapped_column(String(100), nullable=False)
    accion: Mapped[str] = mapped_column(String(200), nullable=False)
    tabla_afectada: Mapped[str | None] = mapped_column(String(150), nullable=True)
    id_registro: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    fecha_hora: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    direccion_ip: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Relación
    usuario: Mapped[Usuario | None] = relationship(back_populates="auditorias")

    def __repr__(self) -> str:
        return f"<Auditoria(id={self.id_auditoria}, accion={self.accion}, usuario={self.id_usuario})>"


# ─── Permisos ──────────────────────────────────────────────────────────────────

class Permiso(Base):
    """
    core.permisos — Catálogo de permisos del sistema.
    """
    __tablename__ = "permisos"
    __table_args__ = {"schema": "core"}

    id_permiso: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    modulo: Mapped[str | None] = mapped_column(String(100), nullable=True)
    accion: Mapped[str | None] = mapped_column(String(100), nullable=True)
    estado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def __repr__(self) -> str:
        return f"<Permiso(id={self.id_permiso}, modulo={self.modulo}, accion={self.accion})>"


class RolPermiso(Base):
    """
    core.rol_permiso — Asignación M:N de permisos a roles (RBAC).
    """
    __tablename__ = "rol_permiso"
    __table_args__ = {"schema": "core"}

    id_rol_permiso: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    id_rol: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("core.roles.id_rol", ondelete="CASCADE"), nullable=False
    )
    id_permiso: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("core.permisos.id_permiso", ondelete="CASCADE"), nullable=False
    )
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="activo")

    def __repr__(self) -> str:
        return f"<RolPermiso(rol={self.id_rol}, permiso={self.id_permiso})>"


# ─── Modulos ───────────────────────────────────────────────────────────────────

class Modulo(Base):
    """
    core.modulos — Módulos del sistema institucional.
    """
    __tablename__ = "modulos"
    __table_args__ = {"schema": "core"}

    id_modulo: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    estado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def __repr__(self) -> str:
        return f"<Modulo(id={self.id_modulo}, nombre={self.nombre})>"


# ─── Unidades ──────────────────────────────────────────────────────────────────

class Unidad(Base):
    """
    core.unidades — Departamentos o unidades institucionales.
    """
    __tablename__ = "unidades"
    __table_args__ = {"schema": "core"}

    id_unidad: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    estado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Relación inversa
    empleados: Mapped[list["Empleado"]] = relationship(back_populates="unidad")

    def __repr__(self) -> str:
        return f"<Unidad(id={self.id_unidad}, nombre={self.nombre})>"


# ─── Estudiantes ───────────────────────────────────────────────────────────────

class Estudiante(Base):
    """
    core.estudiantes — Registro de estudiantes vinculados a una persona.
    """
    __tablename__ = "estudiantes"
    __table_args__ = {"schema": "core"}

    id_estudiante: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    id_persona: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("core.personas.id_persona", ondelete="SET NULL"), nullable=True
    )
    codigo_estudiante: Mapped[str | None] = mapped_column(String(50), nullable=True)
    estado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Relación
    persona: Mapped["Persona | None"] = relationship(back_populates="estudiante", uselist=False)

    def __repr__(self) -> str:
        return f"<Estudiante(id={self.id_estudiante}, codigo={self.codigo_estudiante})>"


# ─── Empleados ─────────────────────────────────────────────────────────────────

class Empleado(Base):
    """
    core.empleados — Registro de empleados vinculados a persona y unidad.
    """
    __tablename__ = "empleados"
    __table_args__ = {"schema": "core"}

    id_empleado: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    id_persona: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("core.personas.id_persona", ondelete="SET NULL"), nullable=True
    )
    id_unidad: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("core.unidades.id_unidad", ondelete="SET NULL"), nullable=True
    )
    codigo_empleado: Mapped[str | None] = mapped_column(String(50), nullable=True)
    cargo: Mapped[str | None] = mapped_column(String(100), nullable=True)
    fecha_ingreso: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    estado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Relaciones
    persona: Mapped["Persona | None"] = relationship(back_populates="empleado", uselist=False)
    unidad: Mapped["Unidad | None"] = relationship(back_populates="empleados")

    def __repr__(self) -> str:
        return f"<Empleado(id={self.id_empleado}, cargo={self.cargo})>"


# ─── Catalogos Academicos ──────────────────────────────────────────────────────

class CatalogoAcademico(Base):
    """
    core.catalogos_academicos — Catálogos académicos del sistema.
    """
    __tablename__ = "catalogos_academicos"
    __table_args__ = {"schema": "core"}

    id_catalogo: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tipo: Mapped[str | None] = mapped_column(String(100), nullable=True)
    codigo: Mapped[str | None] = mapped_column(String(50), nullable=True)
    nombre: Mapped[str | None] = mapped_column(String(150), nullable=True)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    estado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def __repr__(self) -> str:
        return f"<CatalogoAcademico(id={self.id_catalogo}, nombre={self.nombre})>"


# ─── Academic Program ──────────────────────────────────────────────────────────

class AcademicProgram(Base):
    """
    core.academic_programs — Programas académicos del ITQ.
    """
    __tablename__ = "academic_programs"
    __table_args__ = {"schema": "core"}

    id_program: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    nombre: Mapped[str] = mapped_column(String(200), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    estado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def __repr__(self) -> str:
        return f"<AcademicProgram(id={self.id_program}, codigo={self.codigo}, nombre={self.nombre})>"


# ─── Academic Period ───────────────────────────────────────────────────────────

class AcademicPeriod(Base):
    """
    core.academic_periods — Periodos académicos (ej. 2026-1, 2026-2).
    """
    __tablename__ = "academic_periods"
    __table_args__ = {"schema": "core"}

    id_period: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    fecha_inicio: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fecha_fin: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    estado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def __repr__(self) -> str:
        return f"<AcademicPeriod(id={self.id_period}, codigo={self.codigo}, nombre={self.nombre})>"


# ─── Campus ────────────────────────────────────────────────────────────────────

class Campus(Base):
    """
    core.campus — Sedes o campus del ITQ.
    """
    __tablename__ = "campus"
    __table_args__ = {"schema": "core"}

    id_campus: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    nombre: Mapped[str] = mapped_column(String(200), nullable=False)
    direccion: Mapped[str | None] = mapped_column(Text, nullable=True)
    estado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def __repr__(self) -> str:
        return f"<Campus(id={self.id_campus}, codigo={self.codigo}, nombre={self.nombre})>"


# ─── Academic Modality ─────────────────────────────────────────────────────────

class AcademicModality(Base):
    """
    core.academic_modalities — Modalidades académicas (ej. presencial, semipresencial, virtual).
    """
    __tablename__ = "academic_modalities"
    __table_args__ = {"schema": "core"}

    id_modality: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    estado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def __repr__(self) -> str:
        return f"<AcademicModality(id={self.id_modality}, codigo={self.codigo}, nombre={self.nombre})>"


# ─── Academic Parallel ─────────────────────────────────────────────────────────

class AcademicParallel(Base):
    """
    core.academic_parallels — Paralelos académicos (ej. A, B, C; 1, 2, 3).
    """
    __tablename__ = "academic_parallels"
    __table_args__ = {"schema": "core"}

    id_parallel: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    codigo: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    descripcion: Mapped[str | None] = mapped_column(Text, nullable=True)
    estado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def __repr__(self) -> str:
        return f"<AcademicParallel(id={self.id_parallel}, codigo={self.codigo}, nombre={self.nombre})>"


class Notificacion(Base):
    """
    core.notificaciones — Notificaciones internas por usuario (RF-CORE-06).
    """
    __tablename__ = "notificaciones"
    __table_args__ = {"schema": "core"}

    id_notificacion: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    id_destinatario: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("core.usuarios.id_usuario", ondelete="CASCADE"), nullable=False
    )
    tipo: Mapped[str] = mapped_column(String(50), nullable=False)
    mensaje: Mapped[str] = mapped_column(Text, nullable=False)
    leida: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<Notificacion(id={self.id_notificacion}, destinatario={self.id_destinatario})>"
