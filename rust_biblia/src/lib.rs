//! Módulo opcional de búsqueda vectorial para BibliaPro.
//!
//! La implementación con PyO3 y maturin se desarrollará en la fase 10.

use pyo3::prelude::*;

/// Registra el módulo `biblia_rust`.
#[pymodule]
fn biblia_rust(_py: Python<'_>, _m: &Bound<'_, PyModule>) -> PyResult<()> {
    Ok(())
}
