
-- ============================================================
-- 01_estructura.sql · FRITOS TECH
-- SOLO ESTRUCTURA: base de datos, tablas y vista.
--
-- EJECUTAR PRIMERO (y luego 02_datos.sql).
-- Se puede ejecutar varias veces sin borrar los datos.
-- ============================================================

CREATE DATABASE IF NOT EXISTS fritos_tech
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE fritos_tech;

SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;


-- ------------------------------------------------------------
-- 1. USUARIOS
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS usuario (
    id             INT UNSIGNED NOT NULL AUTO_INCREMENT,
    nombre         VARCHAR(120) NOT NULL,
    correo         VARCHAR(150) NULL,
    clave_hash     VARCHAR(255) NULL,
    firebase_uid   VARCHAR(128) NULL,
    telefono       VARCHAR(20) NULL,
    rol            ENUM('cliente','vendedor','domiciliario','administrador')
                   NOT NULL DEFAULT 'cliente',
    activo         TINYINT(1) NOT NULL DEFAULT 1,
    creado_en      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ultimo_acceso  DATETIME NULL,

    PRIMARY KEY (id),
    UNIQUE KEY uq_usuario_correo (correo),
    UNIQUE KEY uq_usuario_firebase_uid (firebase_uid),
    UNIQUE KEY uq_usuario_telefono (telefono)
) ENGINE=InnoDB;


-- Historial de inicios de sesión

CREATE TABLE IF NOT EXISTS historial_acceso (
    id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
    usuario_id INT UNSIGNED NOT NULL,
    ip         VARCHAR(45) NULL,
    fecha      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    KEY ix_acceso_usuario (usuario_id, fecha),

    CONSTRAINT fk_acceso_usuario
      FOREIGN KEY (usuario_id)
      REFERENCES usuario(id)
      ON DELETE CASCADE
) ENGINE=InnoDB;


-- ------------------------------------------------------------
-- 2. CATEGORÍAS Y PRODUCTOS
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS categoria (
    id     INT UNSIGNED NOT NULL AUTO_INCREMENT,
    nombre VARCHAR(60) NOT NULL,
    slug   VARCHAR(60) NOT NULL,
    imagen VARCHAR(100) NULL,

    PRIMARY KEY (id),
    UNIQUE KEY uq_categoria_slug (slug)
) ENGINE=InnoDB;


CREATE TABLE IF NOT EXISTS producto (
    id                   INT UNSIGNED NOT NULL AUTO_INCREMENT,
    vendedor_id          INT UNSIGNED NOT NULL,
    categoria_id         INT UNSIGNED NOT NULL,
    nombre               VARCHAR(120) NOT NULL,
    descripcion          VARCHAR(255) NULL,
    precio               INT UNSIGNED NOT NULL,
    imagen               VARCHAR(255) NULL,
    etiqueta             VARCHAR(40) NULL,
    destacado            TINYINT(1) NOT NULL DEFAULT 0,
    rating               DECIMAL(2,1) NOT NULL DEFAULT 0.0,
    resenas              INT UNSIGNED NOT NULL DEFAULT 0,
    ciudad               VARCHAR(80) NOT NULL DEFAULT 'Cartagena, Bolívar',
    activo               TINYINT(1) NOT NULL DEFAULT 1,
    disponible           TINYINT(1) NOT NULL DEFAULT 1,
    cantidad_disponible  INT UNSIGNED NOT NULL DEFAULT 0,
    oferta_activa        TINYINT(1) NOT NULL DEFAULT 0,
    descuento_porcentaje TINYINT UNSIGNED NOT NULL DEFAULT 0,
    creado_en            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    UNIQUE KEY uq_producto_vendedor_nombre (vendedor_id, nombre),
    KEY ix_producto_categoria (categoria_id),

    CONSTRAINT fk_producto_vendedor
      FOREIGN KEY (vendedor_id)
      REFERENCES usuario(id)
      ON DELETE CASCADE,

    CONSTRAINT fk_producto_categoria
      FOREIGN KEY (categoria_id)
      REFERENCES categoria(id)
) ENGINE=InnoDB;


-- ------------------------------------------------------------
-- 3. PUESTOS
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS puesto (
    vendedor_id      INT UNSIGNED NOT NULL,
    nombre           VARCHAR(120) NOT NULL,
    descripcion      VARCHAR(255) NULL,
    direccion        VARCHAR(160) NULL,
    barrio           VARCHAR(80) NULL,
    ciudad           VARCHAR(80) NOT NULL DEFAULT 'Cartagena, Bolívar',
    latitud          DECIMAL(9,6) NULL,
    longitud         DECIMAL(9,6) NULL,
    horario          VARCHAR(80) NULL,
    abierto          TINYINT(1) NOT NULL DEFAULT 1,
    acepta_domicilio TINYINT(1) NOT NULL DEFAULT 1,
    costo_domicilio  INT UNSIGNED NOT NULL DEFAULT 3000,

    PRIMARY KEY (vendedor_id),

    CONSTRAINT fk_puesto_vendedor
      FOREIGN KEY (vendedor_id)
      REFERENCES usuario(id)
      ON DELETE CASCADE
) ENGINE=InnoDB;


-- ------------------------------------------------------------
-- 4. PEDIDOS
-- ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS pedido (
    id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
    cliente_id  INT UNSIGNED NOT NULL,
    tipo_entrega ENUM('recoger','domicilio') NOT NULL DEFAULT 'recoger',
    direccion   VARCHAR(200) NULL,
    notas       VARCHAR(255) NULL,
    total       INT UNSIGNED NOT NULL,
    estado      ENUM('pendiente','preparando','listo','entregado','cancelado')
                NOT NULL DEFAULT 'pendiente',
    creado_en   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    KEY ix_pedido_cliente (cliente_id, creado_en),
    KEY ix_pedido_estado (estado),

    CONSTRAINT fk_pedido_cliente
      FOREIGN KEY (cliente_id)
      REFERENCES usuario(id)
) ENGINE=InnoDB;


-- Se conserva el nombre y precio del producto al realizar la compra.

CREATE TABLE IF NOT EXISTS pedido_item (
    id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
    pedido_id       INT UNSIGNED NOT NULL,
    producto_id     INT UNSIGNED NULL,
    nombre          VARCHAR(120) NOT NULL,
    precio_unitario INT UNSIGNED NOT NULL,
    cantidad        INT UNSIGNED NOT NULL,

    PRIMARY KEY (id),
    KEY ix_item_pedido (pedido_id),

    CONSTRAINT fk_item_pedido
      FOREIGN KEY (pedido_id)
      REFERENCES pedido(id)
      ON DELETE CASCADE,

    CONSTRAINT fk_item_producto
      FOREIGN KEY (producto_id)
      REFERENCES producto(id)
      ON DELETE SET NULL
) ENGINE=InnoDB;


-- ------------------------------------------------------------
-- 5. MIGRACIONES PARA BASES DE DATOS ANTERIORES
-- ------------------------------------------------------------

-- Agregar disponible si todavía no existe.

SET @sql := IF(
    (
      SELECT COUNT(*)
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'producto'
        AND COLUMN_NAME = 'disponible'
    ) = 0,
    'ALTER TABLE producto ADD COLUMN disponible TINYINT(1) NOT NULL DEFAULT 1 AFTER activo',
    'SELECT 1'
);

PREPARE s FROM @sql;
EXECUTE s;
DEALLOCATE PREPARE s;


-- Agregar cantidad_disponible si todavía no existe.

SET @sql := IF(
    (
      SELECT COUNT(*)
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'producto'
        AND COLUMN_NAME = 'cantidad_disponible'
    ) = 0,
    'ALTER TABLE producto ADD COLUMN cantidad_disponible INT UNSIGNED NOT NULL DEFAULT 0 AFTER disponible',
    'SELECT 1'
);

PREPARE s FROM @sql;
EXECUTE s;
DEALLOCATE PREPARE s;


-- Agregar oferta_activa si todavía no existe.

SET @sql := IF(
    (
      SELECT COUNT(*)
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'producto'
        AND COLUMN_NAME = 'oferta_activa'
    ) = 0,
    'ALTER TABLE producto ADD COLUMN oferta_activa TINYINT(1) NOT NULL DEFAULT 0 AFTER cantidad_disponible',
    'SELECT 1'
);

PREPARE s FROM @sql;
EXECUTE s;
DEALLOCATE PREPARE s;


-- Agregar descuento_porcentaje si todavía no existe.

SET @sql := IF(
    (
      SELECT COUNT(*)
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'producto'
        AND COLUMN_NAME = 'descuento_porcentaje'
    ) = 0,
    'ALTER TABLE producto ADD COLUMN descuento_porcentaje TINYINT UNSIGNED NOT NULL DEFAULT 0 AFTER oferta_activa',
    'SELECT 1'
);

PREPARE s FROM @sql;
EXECUTE s;
DEALLOCATE PREPARE s;


-- Agregar latitud si todavía no existe.

SET @sql := IF(
    (
      SELECT COUNT(*)
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'puesto'
        AND COLUMN_NAME = 'latitud'
    ) = 0,
    'ALTER TABLE puesto ADD COLUMN latitud DECIMAL(9,6) NULL AFTER ciudad',
    'SELECT 1'
);

PREPARE s FROM @sql;
EXECUTE s;
DEALLOCATE PREPARE s;


-- Agregar longitud si todavía no existe.

SET @sql := IF(
    (
      SELECT COUNT(*)
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'puesto'
        AND COLUMN_NAME = 'longitud'
    ) = 0,
    'ALTER TABLE puesto ADD COLUMN longitud DECIMAL(9,6) NULL AFTER latitud',
    'SELECT 1'
);

PREPARE s FROM @sql;
EXECUTE s;
DEALLOCATE PREPARE s;


-- ------------------------------------------------------------
-- 5.1. CORRECCIÓN DE DISPONIBILIDAD DEL INVENTARIO
-- ------------------------------------------------------------

-- 0 unidades = agotado.
-- Más de 0 unidades = disponible.
-- No modifica las cantidades existentes.

SET SQL_SAFE_UPDATES = 0;

UPDATE producto
SET disponible = CASE
    WHEN cantidad_disponible > 0 THEN 1
    ELSE 0
END;

SET SQL_SAFE_UPDATES = 1;


-- ------------------------------------------------------------
-- 5.2. MIGRACIONES DE USUARIO PARA FIREBASE
-- ------------------------------------------------------------

-- Permitir cuentas sin correo.

ALTER TABLE usuario
    MODIFY COLUMN correo VARCHAR(150) NULL;


-- Permitir cuentas sin contraseña tradicional.

ALTER TABLE usuario
    MODIFY COLUMN clave_hash VARCHAR(255) NULL;


-- Agregar firebase_uid si todavía no existe.

SET @sql := IF(
    (
      SELECT COUNT(*)
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'usuario'
        AND COLUMN_NAME = 'firebase_uid'
    ) = 0,
    'ALTER TABLE usuario ADD COLUMN firebase_uid VARCHAR(128) NULL AFTER clave_hash',
    'SELECT 1'
);

PREPARE s FROM @sql;
EXECUTE s;
DEALLOCATE PREPARE s;


-- Agregar telefono si todavía no existe.

SET @sql := IF(
    (
      SELECT COUNT(*)
      FROM information_schema.COLUMNS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'usuario'
        AND COLUMN_NAME = 'telefono'
    ) = 0,
    'ALTER TABLE usuario ADD COLUMN telefono VARCHAR(20) NULL AFTER firebase_uid',
    'SELECT 1'
);

PREPARE s FROM @sql;
EXECUTE s;
DEALLOCATE PREPARE s;


-- Crear índice único para Firebase UID si todavía no existe.

SET @sql := IF(
    (
      SELECT COUNT(*)
      FROM information_schema.STATISTICS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'usuario'
        AND INDEX_NAME = 'uq_usuario_firebase_uid'
    ) = 0,
    'ALTER TABLE usuario ADD UNIQUE KEY uq_usuario_firebase_uid (firebase_uid)',
    'SELECT 1'
);

PREPARE s FROM @sql;
EXECUTE s;
DEALLOCATE PREPARE s;


-- Crear índice único para teléfono si todavía no existe.

SET @sql := IF(
    (
      SELECT COUNT(*)
      FROM information_schema.STATISTICS
      WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = 'usuario'
        AND INDEX_NAME = 'uq_usuario_telefono'
    ) = 0,
    'ALTER TABLE usuario ADD UNIQUE KEY uq_usuario_telefono (telefono)',
    'SELECT 1'
);

PREPARE s FROM @sql;
EXECUTE s;
DEALLOCATE PREPARE s;


-- ------------------------------------------------------------
-- 6. VISTA: PRODUCTOS VISIBLES PARA LOS CLIENTES
-- ------------------------------------------------------------

CREATE OR REPLACE VIEW v_productos_activos AS
SELECT
    p.id,
    p.nombre,
    p.vendedor_id,
    u.nombre AS vendedor,
    p.rating,
    p.resenas,
    p.ciudad,
    p.precio,
    p.etiqueta,
    p.destacado,
    c.slug AS categoria,
    c.nombre AS categoria_nombre,
    p.descripcion,
    '' AS emoji,
    COALESCE(p.imagen, '') AS img
FROM producto p
JOIN usuario u
    ON u.id = p.vendedor_id
JOIN categoria c
    ON c.id = p.categoria_id
WHERE p.activo = 1
  AND u.activo = 1;


-- ------------------------------------------------------------
-- 7. COMPROBACIÓN FINAL
-- ------------------------------------------------------------

-- Ejecutar esta consulta para verificar las tablas y la vista:
-- SHOW FULL TABLES;

-- Para verificar la disponibilidad de los productos:
-- SELECT id, nombre, cantidad_disponible, disponible
-- FROM producto
-- ORDER BY id;


-- Recuperación de contraseña
CREATE TABLE IF NOT EXISTS recuperacion_contrasena (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    correo VARCHAR(150) NOT NULL,
    token_hash CHAR(64) NOT NULL,
    expira_en DATETIME NOT NULL,
    usado_en DATETIME NULL,
    creado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    UNIQUE KEY uq_token_hash (token_hash),
    INDEX idx_recuperacion_correo (correo),
    INDEX idx_recuperacion_expira (expira_en)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;