import pytest

from rrhh_pipeline import pipeline
from rrhh_pipeline.backends import DuckDBBackend


@pytest.fixture
def backend():
    return DuckDBBackend()  # en memoria: cada test parte limpio


@pytest.fixture
def ejecutado(backend, tmp_path):
    """Un pipeline completo ya ejecutado sobre DuckDB."""
    summary = pipeline.run(backend, data_dir=tmp_path / "data")
    return backend, summary
