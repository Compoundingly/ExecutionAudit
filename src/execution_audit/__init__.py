"""Check trading records against each other and show the evidence. Standard library only."""

__version__ = "0.1.0.dev5"

from .analysis import Input, analyze  # noqa: E402
from .errors import ImportStopped, Question  # noqa: E402

__all__ = ["ImportStopped", "Input", "Question", "analyze", "__version__"]
