"""Local LLM AutoTuner: explainable llama.cpp configuration selection from measurements."""

__version__ = "0.1.0"


class AutotunerError(Exception):
    """A problem the user can act on. The CLI prints it without a traceback."""
