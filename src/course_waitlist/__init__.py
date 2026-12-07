"""
Course Enrollment Service with FIFO Waitlist.

Modular architecture:
- domain.py: Pure types and value objects
- store.py: In-memory persistence layer
- service.py: Orchestration and business logic
- cli.py: Command-line interface
"""

from .domain import (
    Learner,
    EnrollmentStatus,
    EnrollmentOutcome,
    DropOutcome,
    OperationResult
)
from .service import CourseEnrollmentService
from .store import CourseStore
from .cli import CourseEnrollmentCLI

__all__ = [
    "Learner",
    "EnrollmentStatus",
    "EnrollmentOutcome",
    "DropOutcome",
    "OperationResult",
    "CourseEnrollmentService",
    "CourseStore",
    "CourseEnrollmentCLI",
]
