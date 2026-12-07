"""
Domain types for course enrollment and waitlist management.

Pure logic layer: no side effects, no I/O, no persistence.
Defines core value objects and result types.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Set, List
from datetime import datetime


class EnrollmentStatus(Enum):
    """Status of learner in a course."""
    ENROLLED = "enrolled"
    WAITLISTED = "waitlisted"
    NOT_FOUND = "not_found"


class OperationResult(Enum):
    """Result of an enrollment/drop operation."""
    SUCCESS = "success"
    ALREADY_ENROLLED = "already_enrolled"
    ALREADY_WAITLISTED = "already_waitlisted"
    NOT_ENROLLED = "not_enrolled"
    INELIGIBLE_NO_PREREQUISITE = "ineligible_no_prerequisite"


@dataclass
class Learner:
    """Represents a learner in the system."""
    id: str
    name: str
    completed_courses: Set[str] = field(default_factory=set)
    
    def has_completed_course(self, course_id: str) -> bool:
        """Check if learner completed a course."""
        return course_id in self.completed_courses


@dataclass
class EnrollmentEntry:
    """Record of a learner's enrollment status."""
    learner_id: str
    enrolled_at: datetime
    status: EnrollmentStatus


@dataclass
class WaitlistEntry:
    """Record of a learner on the waitlist."""
    learner_id: str
    added_at: datetime
    position: int


@dataclass
class OfferingState:
    """Immutable snapshot of course offering state."""
    course_id: str
    capacity: int
    prerequisite_course_id: str
    enrolled_learner_ids: List[str]  # Ordered by enrollment time
    waitlist: List[tuple]  # List of (learner_id, added_at)
    
    @property
    def enrolled_count(self) -> int:
        return len(self.enrolled_learner_ids)
    
    @property
    def available_capacity(self) -> int:
        return self.capacity - self.enrolled_count
    
    @property
    def waitlist_count(self) -> int:
        return len(self.waitlist)


@dataclass
class EnrollmentCommand:
    """Request to enroll a learner."""
    learner_id: str
    learner: Learner
    course_id: str


@dataclass
class EnrollmentOutcome:
    """Result of an enrollment operation."""
    success: bool
    result_code: OperationResult
    message: str
    status: Optional[str] = None  # 'enrolled' or 'waitlisted'
    learner_id: Optional[str] = None


@dataclass
class DropCommand:
    """Request to drop an enrolled learner."""
    learner_id: str
    course_id: str


@dataclass
class DropOutcome:
    """Result of a drop operation."""
    success: bool
    result_code: OperationResult
    message: str
    promoted_learner_id: Optional[str] = None


# Domain logic functions (pure, no side effects)

def is_eligible(learner: Learner, prerequisite_course_id: str) -> bool:
    """Pure logic: check if learner meets prerequisite."""
    return learner.has_completed_course(prerequisite_course_id)


def validate_enrollment(
    learner_id: str,
    enrolled_set: Set[str],
    waitlist_ids: List[str]
) -> Optional[OperationResult]:
    """
    Pure validation: check for duplicate enrollment.
    
    Returns error code if duplicate found, None if valid.
    """
    if learner_id in enrolled_set:
        return OperationResult.ALREADY_ENROLLED
    if learner_id in waitlist_ids:
        return OperationResult.ALREADY_WAITLISTED
    return None


def find_eligible_promotion_candidate(
    waitlist: List[tuple],
    learner_lookup: dict,
    prerequisite_course_id: str
) -> Optional[int]:
    """
    Pure logic: find index of first eligible learner in waitlist.
    
    Returns index in waitlist or None if none eligible.
    Does not modify waitlist.
    """
    for i, (learner_id, _) in enumerate(waitlist):
        if learner_id in learner_lookup:
            learner = learner_lookup[learner_id]
            if is_eligible(learner, prerequisite_course_id):
                return i
    return None
