"""Inference backends: mock, Ollama, cloud."""

from local_slm_router.backends.base import InferenceBackend, get_backend

__all__ = ["InferenceBackend", "get_backend"]