-- 005: estructura operativa del módulo Pagos a Docentes.
-- Idempotente: crea el esquema y tablas necesarias sin reemplazar datos existentes.

CREATE SCHEMA IF NOT EXISTS pagos_docentes;

CREATE TABLE IF NOT EXISTS pagos_docentes.docentes (
    id_docente BIGSERIAL PRIMARY KEY,
    id_empleado BIGINT NOT NULL REFERENCES core.empleados(id_empleado),
    correo_notificacion VARCHAR(150),
    fecha_registro TIMESTAMP NOT NULL DEFAULT now(),
    estado BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT docentes_id_empleado_key UNIQUE (id_empleado)
);

CREATE TABLE IF NOT EXISTS pagos_docentes.periodos (
    id_periodo BIGSERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL,
    fecha_inicio DATE,
    fecha_fin DATE,
    estado BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT periodos_nombre_key UNIQUE (nombre)
);

CREATE TABLE IF NOT EXISTS pagos_docentes.modulos (
    id_modulo BIGSERIAL PRIMARY KEY,
    id_docente BIGINT NOT NULL REFERENCES pagos_docentes.docentes(id_docente),
    id_periodo BIGINT NOT NULL REFERENCES pagos_docentes.periodos(id_periodo),
    id_carrera BIGINT NOT NULL REFERENCES core.catalogos_academicos(id_catalogo),
    codigo_eva VARCHAR(50),
    nombre_modulo VARCHAR(200) NOT NULL,
    paralelo VARCHAR(50),
    numero_modulo SMALLINT,
    fecha_inicio DATE NOT NULL,
    fecha_fin DATE NOT NULL,
    listo_para_pago BOOLEAN NOT NULL DEFAULT FALSE,
    fecha_listo_pago TIMESTAMP,
    modelo VARCHAR(20) NOT NULL DEFAULT 'CARRERA',
    contrato VARCHAR(80),
    datos_modelo JSONB,
    estado VARCHAR(30) NOT NULL DEFAULT 'EN_CURSO',
    id_usuario_registro BIGINT REFERENCES core.usuarios(id_usuario),
    fecha_registro TIMESTAMP NOT NULL DEFAULT now(),
    CONSTRAINT modulos_estado_check CHECK (estado IN ('EN_CURSO', 'LISTO_PAGO', 'APROBADO', 'PAGADO', 'ANULADO')),
    CONSTRAINT ck_modulo_fechas CHECK (fecha_fin >= fecha_inicio),
    CONSTRAINT ck_modulos_modelo CHECK (modelo IN ('CARRERA', 'VALIDACION'))
);

CREATE TABLE IF NOT EXISTS pagos_docentes.pagos (
    id_pago BIGSERIAL PRIMARY KEY,
    id_modulo BIGINT NOT NULL REFERENCES pagos_docentes.modulos(id_modulo),
    monto NUMERIC(12,2),
    fecha_pago DATE,
    estado VARCHAR(20) NOT NULL DEFAULT 'POR_PAGAR',
    observacion TEXT,
    numero_factura VARCHAR(50),
    numero_comprobante VARCHAR(100),
    id_usuario BIGINT REFERENCES core.usuarios(id_usuario),
    CONSTRAINT pagos_id_modulo_key UNIQUE (id_modulo),
    CONSTRAINT pagos_estado_check CHECK (estado IN ('POR_PAGAR', 'PAGADO')),
    CONSTRAINT ck_pagado_con_fecha CHECK (estado <> 'PAGADO' OR fecha_pago IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS pagos_docentes.configuracion_umbral (
    id_configuracion BIGSERIAL PRIMARY KEY,
    valor INTEGER NOT NULL,
    unidad VARCHAR(10) NOT NULL,
    correo_notificacion VARCHAR(150),
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    id_usuario BIGINT REFERENCES core.usuarios(id_usuario),
    fecha_registro TIMESTAMP NOT NULL DEFAULT now(),
    CONSTRAINT configuracion_umbral_valor_check CHECK (valor > 0),
    CONSTRAINT configuracion_umbral_unidad_check CHECK (unidad IN ('DIAS', 'MESES'))
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_umbral_activo
    ON pagos_docentes.configuracion_umbral(activo)
    WHERE activo;

INSERT INTO pagos_docentes.configuracion_umbral (valor, unidad, activo)
SELECT 30, 'DIAS', TRUE
WHERE NOT EXISTS (
    SELECT 1 FROM pagos_docentes.configuracion_umbral WHERE activo
);

CREATE TABLE IF NOT EXISTS pagos_docentes.correos_procesados (
    id_correo BIGSERIAL PRIMARY KEY,
    message_id VARCHAR(255) NOT NULL,
    remitente VARCHAR(255),
    asunto VARCHAR(300),
    fecha_recepcion TIMESTAMP,
    fecha_procesamiento TIMESTAMP NOT NULL DEFAULT now(),
    estado VARCHAR(20) NOT NULL DEFAULT 'PENDIENTE',
    detalle_error TEXT,
    id_modulo BIGINT REFERENCES pagos_docentes.modulos(id_modulo),
    id_usuario_revision BIGINT REFERENCES core.usuarios(id_usuario),
    fecha_revision TIMESTAMP,
    CONSTRAINT correos_procesados_message_id_key UNIQUE (message_id),
    CONSTRAINT correos_procesados_estado_check CHECK (estado IN ('PENDIENTE', 'PROCESADO', 'FALLIDO', 'REVISADO_MANUAL'))
);

CREATE TABLE IF NOT EXISTS pagos_docentes.aprobaciones (
    id_aprobacion BIGSERIAL PRIMARY KEY,
    id_modulo BIGINT NOT NULL REFERENCES pagos_docentes.modulos(id_modulo),
    fecha_aprobacion TIMESTAMP NOT NULL,
    origen VARCHAR(20) NOT NULL DEFAULT 'MANUAL',
    id_correo BIGINT REFERENCES pagos_docentes.correos_procesados(id_correo),
    estado VARCHAR(20) NOT NULL DEFAULT 'VIGENTE',
    observacion TEXT,
    id_usuario BIGINT REFERENCES core.usuarios(id_usuario),
    CONSTRAINT aprobaciones_id_modulo_key UNIQUE (id_modulo),
    CONSTRAINT aprobaciones_estado_check CHECK (estado IN ('VIGENTE', 'ANULADA')),
    CONSTRAINT aprobaciones_origen_check CHECK (origen IN ('CORREO', 'MANUAL'))
);

CREATE TABLE IF NOT EXISTS pagos_docentes.historial (
    id_historial BIGSERIAL PRIMARY KEY,
    id_modulo BIGINT NOT NULL REFERENCES pagos_docentes.modulos(id_modulo),
    estado_anterior VARCHAR(50),
    estado_nuevo VARCHAR(50) NOT NULL,
    fecha TIMESTAMP NOT NULL DEFAULT now(),
    observacion TEXT,
    id_usuario BIGINT REFERENCES core.usuarios(id_usuario)
);

CREATE INDEX IF NOT EXISTS ix_historial_modulo ON pagos_docentes.historial(id_modulo, fecha);

CREATE TABLE IF NOT EXISTS pagos_docentes.alertas (
    id_alerta BIGSERIAL PRIMARY KEY,
    id_modulo BIGINT NOT NULL REFERENCES pagos_docentes.modulos(id_modulo),
    id_configuracion BIGINT REFERENCES pagos_docentes.configuracion_umbral(id_configuracion),
    fecha_alerta TIMESTAMP NOT NULL DEFAULT now(),
    tipo VARCHAR(30) NOT NULL DEFAULT 'PAGO_ATRASADO',
    mensaje TEXT,
    dias_atraso INTEGER,
    correo_enviado BOOLEAN NOT NULL DEFAULT FALSE,
    fecha_envio_correo TIMESTAMP,
    estado VARCHAR(20) NOT NULL DEFAULT 'ACTIVA',
    fecha_resolucion TIMESTAMP,
    CONSTRAINT alertas_tipo_check CHECK (tipo = 'PAGO_ATRASADO'),
    CONSTRAINT alertas_estado_check CHECK (estado IN ('ACTIVA', 'RESUELTA'))
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_alerta_activa
    ON pagos_docentes.alertas(id_modulo)
    WHERE estado = 'ACTIVA';
