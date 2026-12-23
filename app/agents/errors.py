"""Errors shared by the Claude and local-model (Ollama) paths."""


class LLMError(Exception):
    """An AI call failed; `str(exc)` is safe to show to the user."""
