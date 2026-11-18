"""Capa de acceso a datos de BibliaPro.

Contiene la clase :class:`Database`, que administra la conexión SQLite, crea el
esquema y expone consultas de lectura y escritura. La búsqueda de texto usa
FTS5 con una tabla de contenido externo sincronizada mediante disparadores.
"""

from __future__ import annotations

import logging
import re
import sqlite3
from pathlib import Path
from typing import Any, Iterable, Sequence

from config import LIMITE_RESULTADOS_BUSQUEDA, RUTA_BASE_DATOS

logger = logging.getLogger(__name__)

ESQUEMA: str = """
CREATE TABLE IF NOT EXISTS libros (
    id INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE,
    abreviatura TEXT NOT NULL UNIQUE,
    testamento TEXT NOT NULL CHECK (testamento IN ('Antiguo', 'Nuevo')),
    orden INTEGER NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS versiculos (
    id INTEGER PRIMARY KEY,
    libro_id INTEGER NOT NULL,
    capitulo INTEGER NOT NULL CHECK (capitulo > 0),
    numero INTEGER NOT NULL CHECK (numero > 0),
    texto TEXT NOT NULL,
    FOREIGN KEY (libro_id) REFERENCES libros(id) ON DELETE CASCADE,
    UNIQUE (libro_id, capitulo, numero)
);

CREATE INDEX IF NOT EXISTS idx_versiculos_libro_capitulo_numero
    ON versiculos (libro_id, capitulo, numero);

CREATE VIRTUAL TABLE IF NOT EXISTS versiculos_fts USING fts5(
    texto,
    content='versiculos',
    content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TRIGGER IF NOT EXISTS versiculos_ai AFTER INSERT ON versiculos BEGIN
    INSERT INTO versiculos_fts (rowid, texto) VALUES (new.id, new.texto);
END;

CREATE TRIGGER IF NOT EXISTS versiculos_ad AFTER DELETE ON versiculos BEGIN
    INSERT INTO versiculos_fts (versiculos_fts, rowid, texto)
    VALUES ('delete', old.id, old.texto);
END;

CREATE TRIGGER IF NOT EXISTS versiculos_au AFTER UPDATE ON versiculos BEGIN
    INSERT INTO versiculos_fts (versiculos_fts, rowid, texto)
    VALUES ('delete', old.id, old.texto);
    INSERT INTO versiculos_fts (rowid, texto) VALUES (new.id, new.texto);
END;

CREATE TABLE IF NOT EXISTS notas (
    id INTEGER PRIMARY KEY,
    versiculo_id INTEGER NOT NULL,
    contenido TEXT NOT NULL,
    fecha_creacion TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    fecha_modificacion TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (versiculo_id) REFERENCES versiculos(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_notas_versiculo ON notas (versiculo_id);

CREATE TABLE IF NOT EXISTS marcadores (
    id INTEGER PRIMARY KEY,
    versiculo_id INTEGER NOT NULL,
    color TEXT NOT NULL DEFAULT '#D4AF37',
    fecha TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (versiculo_id) REFERENCES versiculos(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_marcadores_versiculo ON marcadores (versiculo_id);

CREATE TABLE IF NOT EXISTS historial_lectura (
    id INTEGER PRIMARY KEY,
    libro_id INTEGER NOT NULL,
    capitulo INTEGER NOT NULL CHECK (capitulo > 0),
    fecha TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (libro_id) REFERENCES libros(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_historial_libro_capitulo
    ON historial_lectura (libro_id, capitulo);

CREATE TABLE IF NOT EXISTS versiculo_diario (
    fecha TEXT PRIMARY KEY,
    versiculo_id INTEGER NOT NULL,
    FOREIGN KEY (versiculo_id) REFERENCES versiculos(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_versiculo_diario_versiculo
    ON versiculo_diario (versiculo_id);

CREATE TABLE IF NOT EXISTS cache_asistente (
    clave TEXT PRIMARY KEY,
    tipo TEXT NOT NULL,
    referencia TEXT NOT NULL DEFAULT '',
    contenido TEXT NOT NULL,
    fecha TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""


class ErrorBaseDatos(Exception):
    """Error controlado de la capa de datos."""


class Database:
    """Administra una base de datos SQLite para BibliaPro.

    La base se inicializa automáticamente al crear la instancia. Se puede usar
    como administrador de contexto para cerrar la conexión al terminar::

        with Database("biblia.db") as base:
            base.obtener_libros()
    """

    def __init__(
        self,
        ruta: str | Path = RUTA_BASE_DATOS,
        *,
        inicializar: bool = True,
    ) -> None:
        """Abre la base de datos y asegura la existencia del esquema.

        Args:
            ruta: Ruta del archivo SQLite o ``":memory:"`` para una base en
                memoria. Por defecto usa la ruta definida en ``config.py``.
            inicializar: Si es ``True``, crea el esquema cuando falte. Las
                conexiones de solo lectura en segundo plano pueden usar
                ``False`` para evitar escrituras de esquema.
        """
        self.ruta: str = str(ruta)
        if self.ruta != ":memory:":
            Path(self.ruta).expanduser().parent.mkdir(parents=True, exist_ok=True)

        try:
            self._conexion: sqlite3.Connection = sqlite3.connect(
                self.ruta, timeout=10.0
            )
            self._conexion.row_factory = sqlite3.Row
            self._conexion.execute("PRAGMA foreign_keys = ON")
            self._conexion.execute("PRAGMA journal_mode = WAL")
            if inicializar:
                self.inicializar_esquema()
        except sqlite3.Error as exc:
            logger.exception("No se pudo abrir la base de datos en %s", self.ruta)
            raise ErrorBaseDatos(
                f"No se pudo abrir la base de datos: {self.ruta}"
            ) from exc

    @property
    def conexion(self) -> sqlite3.Connection:
        """Devuelve la conexión SQLite subyacente."""
        return self._conexion

    def inicializar_esquema(self) -> None:
        """Crea tablas, índices, tabla FTS5 y disparadores si no existen."""
        try:
            self._conexion.executescript(ESQUEMA)
            self._conexion.commit()
        except sqlite3.Error as exc:
            logger.exception("No se pudo inicializar el esquema de la base de datos")
            raise ErrorBaseDatos("No se pudo inicializar el esquema") from exc

    def ejecutar(
        self, sql: str, parametros: Sequence[Any] = ()
    ) -> sqlite3.Cursor:
        """Ejecuta una sentencia y confirma los cambios.

        Args:
            sql: Sentencia SQL con marcadores de posición.
            parametros: Valores que se enlazan a la sentencia.

        Returns:
            El cursor resultante de la ejecución.
        """
        try:
            with self._conexion:
                return self._conexion.execute(sql, parametros)
        except sqlite3.Error as exc:
            logger.exception("Error al ejecutar SQL: %s", sql)
            raise ErrorBaseDatos("Error al ejecutar una sentencia SQL") from exc

    def ejecutar_muchos(
        self, sql: str, parametros: Iterable[Sequence[Any]]
    ) -> sqlite3.Cursor:
        """Ejecuta una sentencia para varios conjuntos de valores en una transacción."""
        try:
            with self._conexion:
                return self._conexion.executemany(sql, parametros)
        except sqlite3.Error as exc:
            logger.exception("Error al ejecutar SQL en lote: %s", sql)
            raise ErrorBaseDatos("Error al ejecutar una sentencia SQL en lote") from exc

    def consultar(
        self, sql: str, parametros: Sequence[Any] = ()
    ) -> list[sqlite3.Row]:
        """Ejecuta una consulta y devuelve todas las filas."""
        try:
            return self._conexion.execute(sql, parametros).fetchall()
        except sqlite3.Error as exc:
            logger.exception("Error al consultar SQL: %s", sql)
            raise ErrorBaseDatos("Error al ejecutar una consulta SQL") from exc

    def consultar_uno(
        self, sql: str, parametros: Sequence[Any] = ()
    ) -> sqlite3.Row | None:
        """Ejecuta una consulta y devuelve la primera fila, o ``None``."""
        try:
            return self._conexion.execute(sql, parametros).fetchone()
        except sqlite3.Error as exc:
            logger.exception("Error al consultar SQL: %s", sql)
            raise ErrorBaseDatos("Error al ejecutar una consulta SQL") from exc

    def obtener_libros(self) -> list[sqlite3.Row]:
        """Devuelve todos los libros ordenados por su posición canónica."""
        return self.consultar(
            "SELECT id, nombre, abreviatura, testamento, orden "
            "FROM libros ORDER BY orden"
        )

    def contar_versiculos(self) -> int:
        """Devuelve la cantidad total de versículos almacenados."""
        fila = self.consultar_uno("SELECT COUNT(*) AS total FROM versiculos")
        return int(fila["total"]) if fila is not None else 0

    def obtener_ultima_lectura(self) -> sqlite3.Row | None:
        """Devuelve la última lectura registrada en el historial.

        Returns:
            Una fila con ``libro_id``, ``capitulo``, ``libro`` y ``fecha``, o
            ``None`` si todavía no hay historial.
        """
        return self.consultar_uno(
            """
            SELECT h.id, h.libro_id, h.capitulo, h.fecha,
                   l.nombre AS libro, l.abreviatura
            FROM historial_lectura AS h
            JOIN libros AS l ON l.id = h.libro_id
            ORDER BY h.fecha DESC, h.id DESC
            LIMIT 1
            """
        )

    def registrar_lectura(self, libro_id: int, capitulo: int) -> None:
        """Guarda un capítulo en el historial de lectura."""
        self.ejecutar(
            "INSERT INTO historial_lectura (libro_id, capitulo) VALUES (?, ?)",
            (libro_id, capitulo),
        )

    def registrar_versiculo_diario(self, fecha: str, versiculo_id: int) -> None:
        """Guarda o reemplaza el versículo asignado a una fecha.

        Args:
            fecha: Fecha en formato ISO ``YYYY-MM-DD``.
            versiculo_id: Identificador del versículo en la tabla ``versiculos``.
        """
        self.ejecutar(
            """
            INSERT INTO versiculo_diario (fecha, versiculo_id)
            VALUES (?, ?)
            ON CONFLICT (fecha) DO UPDATE SET versiculo_id = excluded.versiculo_id
            """,
            (fecha, versiculo_id),
        )

    def obtener_versiculo_diario(self, fecha: str) -> sqlite3.Row | None:
        """Devuelve el registro diario de una fecha con datos del versículo.

        Args:
            fecha: Fecha en formato ISO ``YYYY-MM-DD``.

        Returns:
            Una fila con ``fecha``, ``versiculo_id``, ``libro_id``, ``libro``,
            ``capitulo``, ``numero`` y ``texto``, o ``None`` si no existe.
        """
        return self.consultar_uno(
            """
            SELECT d.fecha, d.versiculo_id, v.libro_id, v.capitulo, v.numero,
                   v.texto, l.nombre AS libro, l.abreviatura
            FROM versiculo_diario AS d
            JOIN versiculos AS v ON v.id = d.versiculo_id
            JOIN libros AS l ON l.id = v.libro_id
            WHERE d.fecha = ?
            """,
            (fecha,),
        )

    def crear_marcador(self, versiculo_id: int, color: str = "#D4AF37") -> int:
        """Crea un marcador para un versículo.

        Args:
            versiculo_id: Identificador del versículo que se desea marcar.
            color: Color asociado al marcador.

        Returns:
            El identificador del marcador creado.
        """
        cursor = self.ejecutar(
            "INSERT INTO marcadores (versiculo_id, color) VALUES (?, ?)",
            (versiculo_id, color),
        )
        return int(cursor.lastrowid)

    def obtener_versiculo(
        self, libro: str | int, capitulo: int, numero: int
    ) -> sqlite3.Row | None:
        """Busca un versículo por libro, capítulo y número.

        Args:
            libro: Nombre, abreviatura o identificador del libro.
            capitulo: Número de capítulo.
            numero: Número de versículo.

        Returns:
            La fila del versículo con datos del libro, o ``None`` si no existe.
        """
        if isinstance(libro, int):
            condicion = "l.id = ?"
            valor: str | int = libro
        else:
            condicion = "(l.nombre = ? COLLATE NOCASE OR l.abreviatura = ? COLLATE NOCASE)"
            valor = libro.strip()

        if isinstance(libro, int):
            parametros: tuple[Any, ...] = (valor, capitulo, numero)
        else:
            parametros = (valor, valor, capitulo, numero)

        return self.consultar_uno(
            f"""
            SELECT v.id, v.libro_id, v.capitulo, v.numero, v.texto,
                   l.nombre AS libro, l.abreviatura
            FROM versiculos AS v
            JOIN libros AS l ON l.id = v.libro_id
            WHERE {condicion}
              AND v.capitulo = ? AND v.numero = ?
            """,
            parametros,
        )

    def obtener_capitulo(self, libro: str | int, capitulo: int) -> list[sqlite3.Row]:
        """Devuelve todos los versículos de un capítulo en orden."""
        if isinstance(libro, int):
            condicion = "l.id = ?"
            parametros: tuple[Any, ...] = (libro, capitulo)
        else:
            condicion = "(l.nombre = ? COLLATE NOCASE OR l.abreviatura = ? COLLATE NOCASE)"
            valor = libro.strip()
            parametros = (valor, valor, capitulo)

        return self.consultar(
            f"""
            SELECT v.id, v.libro_id, v.capitulo, v.numero, v.texto,
                   l.nombre AS libro, l.abreviatura
            FROM versiculos AS v
            JOIN libros AS l ON l.id = v.libro_id
            WHERE {condicion} AND v.capitulo = ?
            ORDER BY v.numero
            """,
            parametros,
        )

    def obtener_marcadores_capitulo(
        self, libro: str | int, capitulo: int
    ) -> dict[int, str]:
        """Devuelve los marcadores de un capítulo como ``{versiculo_id: color}``."""
        if isinstance(libro, int):
            condicion = "v.libro_id = ?"
            parametros: tuple[Any, ...] = (libro, capitulo)
        else:
            condicion = "(l.nombre = ? COLLATE NOCASE OR l.abreviatura = ? COLLATE NOCASE)"
            valor = libro.strip()
            parametros = (valor, valor, capitulo)

        filas = self.consultar(
            f"""
            SELECT m.versiculo_id, m.color
            FROM marcadores AS m
            JOIN versiculos AS v ON v.id = m.versiculo_id
            JOIN libros AS l ON l.id = v.libro_id
            WHERE {condicion} AND v.capitulo = ?
            """,
            parametros,
        )
        return {
            int(fila["versiculo_id"]): str(fila["color"]) for fila in filas
        }

    def buscar(
        self,
        consulta: str,
        limite: int = LIMITE_RESULTADOS_BUSQUEDA,
        frase: bool = False,
    ) -> list[sqlite3.Row]:
        """Busca versículos mediante FTS5.

        Args:
            consulta: Palabra, palabras o frase que se desea buscar.
            limite: Cantidad máxima de resultados.
            frase: Si es ``True``, exige que las palabras aparezcan juntas y en
                el mismo orden. Si es ``False``, todas las palabras deben estar
                presentes, sin importar su posición.

        Returns:
            Lista de versículos ordenados por relevancia y orden canónico.
        """
        termino = self._preparar_consulta(consulta, frase)
        if termino is None:
            return []

        limite_seguro = max(1, min(int(limite), 1000))
        return self.consultar(
            """
            SELECT v.id, v.libro_id, v.capitulo, v.numero, v.texto,
                   l.nombre AS libro, l.abreviatura,
                   bm25(versiculos_fts) AS relevancia
            FROM versiculos_fts
            JOIN versiculos AS v ON v.id = versiculos_fts.rowid
            JOIN libros AS l ON l.id = v.libro_id
            WHERE versiculos_fts MATCH ?
            ORDER BY bm25(versiculos_fts), l.orden, v.capitulo, v.numero
            LIMIT ?
            """,
            (termino, limite_seguro),
        )

    @staticmethod
    def _preparar_consulta(consulta: str, frase: bool) -> str | None:
        """Convierte texto libre en una consulta FTS5 segura."""
        limpio = " ".join(consulta.split())
        if not limpio:
            return None

        if frase:
            escapado = limpio.replace('"', '""')
            return f'"{escapado}"'

        palabras = re.findall(r"\w+", limpio, flags=re.UNICODE)
        if not palabras:
            return None
        return " AND ".join(f'"{palabra}"' for palabra in palabras)

    def cerrar(self) -> None:
        """Cierra la conexión con la base de datos."""
        try:
            self._conexion.close()
        except sqlite3.Error:
            logger.exception("Error al cerrar la base de datos")

    def __enter__(self) -> "Database":
        """Permite usar la base de datos dentro de un bloque ``with``."""
        return self

    def __exit__(
        self,
        _tipo_exc: object,
        _valor_exc: object,
        _traza: object,
    ) -> None:
        """Cierra la conexión al salir del bloque ``with``."""
        self.cerrar()
