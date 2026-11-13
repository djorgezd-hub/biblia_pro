"""Pruebas del cálculo, caché y orden de los embeddings."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import numpy as np
import pytest

from ai.embeddings import (
    ErrorEmbeddings,
    ServicioEmbeddings,
    indices_mas_similares,
    normalizar_filas,
    similitud_coseno,
)
from core.database import Database
from data.importador import ImportadorBiblia

RUTA_EJEMPLO = Path(__file__).resolve().parents[1] / "data" / "biblia_ejemplo.txt"


@pytest.fixture(scope="module")
def entorno(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Path, Path]]:
    """Base temporal y carpeta de caché compartidas por las pruebas."""
    directorio = tmp_path_factory.mktemp("embeddings")
    ruta_base = directorio / "biblia.db"
    base = Database(ruta_base)
    try:
        ImportadorBiblia(base).importar_archivo(RUTA_EJEMPLO)
    finally:
        base.cerrar()
    yield ruta_base, directorio


@pytest.fixture(scope="module")
def servicio(entorno: tuple[Path, Path]) -> ServicioEmbeddings:
    """Servicio de embeddings con caché aislada en la carpeta temporal."""
    ruta_base, directorio = entorno
    return ServicioEmbeddings(
        ruta_base,
        ruta_embeddings=directorio / "embeddings.npy",
        ruta_metadatos=directorio / "embeddings.meta.json",
    )


def test_normalizar_filas_deja_vectores_unitarios() -> None:
    """Cada fila queda con norma L2 igual a uno."""
    matriz = np.array([[3.0, 4.0], [0.0, 0.0], [-1.0, 1.0]], dtype=np.float32)
    normalizada = normalizar_filas(matriz)
    normas = np.linalg.norm(normalizada, axis=1)
    assert np.allclose(normas[:1], 1.0)
    assert np.allclose(normas[1], 0.0)
    assert np.allclose(normas[2], 1.0)


def test_similitud_coseno_valores_conocidos() -> None:
    """La similitud coincide con el coseno esperado."""
    matriz = np.array(
        [[1.0, 0.0], [0.0, 1.0], [1.0, 1.0], [-1.0, 0.0]],
        dtype=np.float32,
    )
    vector = np.array([1.0, 0.0], dtype=np.float32)
    similitudes = similitud_coseno(matriz, vector)
    assert np.allclose(similitudes, [1.0, 0.0, 0.70710677, -1.0])


def test_orden_por_similitud_y_desempate_por_id() -> None:
    """El orden es descendente y los empates se resuelven por id."""
    similitudes = np.array([0.5, 0.5, 0.9, 0.1], dtype=np.float32)
    orden = indices_mas_similares(similitudes, [30, 10, 20, 40], 4)
    assert orden == [2, 1, 0, 3]


def test_limite_de_resultados_semanticos(
    servicio: ServicioEmbeddings,
) -> None:
    """La búsqueda devuelve como máximo 20 resultados ordenados."""
    try:
        resultados = servicio.buscar("consuelo cuando tengo miedo")
    except ErrorEmbeddings as exc:  # pragma: no cover - depende del entorno
        pytest.skip(f"Modelo de embeddings no disponible: {exc}")

    assert len(resultados) == 20
    puntuaciones = [resultado.puntuacion for resultado in resultados]
    assert puntuaciones == sorted(puntuaciones, reverse=True)
    assert all(-1.0 <= puntuacion <= 1.0 for puntuacion in puntuaciones)


def test_consuelo_miedo_encuentra_salmos_23_4(
    servicio: ServicioEmbeddings,
) -> None:
    """El nivel semántico encuentra Salmos 23:4 sin compartir palabras."""
    try:
        resultados = servicio.buscar("consuelo cuando tengo miedo", limite=20)
    except ErrorEmbeddings as exc:  # pragma: no cover - depende del entorno
        pytest.skip(f"Modelo de embeddings no disponible: {exc}")

    assert resultados
    assert resultados[0].referencia == "Salmos 23:4"
    assert resultados[0].puntuacion > 0.4
    assert resultados[0].origen == "significado"


def test_cache_se_reutiliza_sin_recalcular(
    servicio: ServicioEmbeddings, entorno: tuple[Path, Path]
) -> None:
    """Una segunda instancia carga la matriz guardada en lugar de calcularla."""
    matriz, filas = servicio.obtener_embeddings()
    assert matriz.shape == (len(filas), 384)
    assert matriz.dtype == np.float32

    estado = servicio.estado_cache()
    assert estado.valida, estado.motivo
    assert estado.cantidad == len(filas)

    ruta_base, directorio = entorno
    nuevo = ServicioEmbeddings(
        ruta_base,
        ruta_embeddings=directorio / "embeddings.npy",
        ruta_metadatos=directorio / "embeddings.meta.json",
    )

    def _no_calcular(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("No debería recalcular los embeddings")

    nuevo.calcular_embeddings = _no_calcular  # type: ignore[method-assign]
    matriz_nueva, filas_nuevas = nuevo.obtener_embeddings()
    assert np.array_equal(matriz, matriz_nueva)
    assert [int(fila["id"]) for fila in filas] == [
        int(fila["id"]) for fila in filas_nuevas
    ]
