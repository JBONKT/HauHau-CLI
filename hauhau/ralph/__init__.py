"""Ralph: review, error class, session learning, and the decision log.

The model still chooses tools. This package decides whether a result is good
enough, how a failure is classified, and what the session should try next time.
"""

from .errors import CLASSES, classify
from .review import MAX_ATTEMPTS, MAX_RETRIES, Verdict, judge
from .rules import RALPH_RULES
from .session import RalphSession

__all__ = [
    "CLASSES",
    "MAX_ATTEMPTS",
    "MAX_RETRIES",
    "RALPH_RULES",
    "RalphSession",
    "Verdict",
    "classify",
    "judge",
]
