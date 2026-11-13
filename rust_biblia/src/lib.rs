//! Módulo nativo de búsqueda vectorial para BibliaPro.
//!
//! Implementa exactamente la misma referencia que `ai/embeddings.py`:
//!
//! 1. Convertir los vectores a `f32`.
//! 2. Normalizar cada fila y la consulta con la norma L2.
//! 3. Calcular el producto punto (similitud coseno).
//! 4. Ordenar de mayor a menor similitud y desempatar por índice ascendente.
//!
//! El corpus actual es pequeño, así que el cálculo se hace de forma secuencial
//! y sin dependencias adicionales. Si en el futuro crece, se puede añadir
//! `rayon` sin cambiar la interfaz pública.

use std::cmp::Ordering;

use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

/// Normaliza un vector con la norma L2.
///
/// Un vector nulo se devuelve como ceros para evitar divisiones por cero,
/// igual que `normalizar_filas` en la implementación NumPy.
fn normalizar(vector: &[f32]) -> Vec<f32> {
    let norma = vector
        .iter()
        .map(|valor| valor * valor)
        .sum::<f32>()
        .sqrt();

    if norma > 0.0 {
        vector.iter().map(|valor| valor / norma).collect()
    } else {
        vec![0.0; vector.len()]
    }
}

/// Calcula el producto punto entre dos vectores de la misma dimensión.
fn producto_punto(a: &[f32], b: &[f32]) -> f32 {
    a.iter().zip(b).map(|(x, y)| x * y).sum()
}

/// Devuelve los `k` índices más similares a `consulta` y su similitud coseno.
///
/// Args:
///     matriz: Lista de vectores (filas) de la misma dimensión.
///     consulta: Vector de consulta.
///     k: Cantidad máxima de resultados. Si supera el número de filas, se
///         devuelven todas.
///
/// Returns:
///     Lista de pares `(indice, similitud)` ordenada de mayor a menor
///     similitud. Los empates se resuelven por índice ascendente.
///
/// Raises:
///     ValueError: Si una fila no tiene la misma dimensión que la consulta.
#[pyfunction]
fn top_k_similares(
    matriz: Vec<Vec<f32>>,
    consulta: Vec<f32>,
    k: usize,
) -> PyResult<Vec<(usize, f32)>> {
    let dimension = consulta.len();

    if let Some((indice, fila)) = matriz
        .iter()
        .enumerate()
        .find(|(_, fila)| fila.len() != dimension)
    {
        return Err(PyValueError::new_err(format!(
            "La fila {indice} de la matriz tiene dimensión {}, pero la consulta tiene dimensión {dimension}",
            fila.len()
        )));
    }

    if matriz.is_empty() || k == 0 {
        return Ok(Vec::new());
    }

    let consulta_normalizada = normalizar(&consulta);
    let mut puntuaciones: Vec<(usize, f32)> = matriz
        .iter()
        .enumerate()
        .map(|(indice, fila)| {
            let fila_normalizada = normalizar(fila);
            (
                indice,
                producto_punto(&fila_normalizada, &consulta_normalizada),
            )
        })
        .collect();

    // Orden descendente por similitud y, en empate, por índice ascendente.
    // La comparación directa trata -0.0 y 0.0 como iguales, igual que NumPy.
    puntuaciones.sort_by(|a, b| {
        if a.1 > b.1 {
            Ordering::Less
        } else if a.1 < b.1 {
            Ordering::Greater
        } else {
            a.0.cmp(&b.0)
        }
    });
    puntuaciones.truncate(k.min(puntuaciones.len()));
    Ok(puntuaciones)
}

/// Registra el módulo `biblia_rust`.
#[pymodule]
fn biblia_rust(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(top_k_similares, m)?)?;
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    Ok(())
}
