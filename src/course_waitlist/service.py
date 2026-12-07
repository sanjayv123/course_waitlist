"""
Course enrollment service layer.

Orchestration layer: coordinates domain logic, validation, and persistence.
Provides enroll(), drop(), and state query operations.
"""

from typing import Dict, Optional
from threading import Lock
from .domain import (
    Learner,
    EnrollmentCommand,
    EnrollmentOutcome,
    DropCommand,
    DropOutcome,
    OperationResult,
    is_eligible,
    validate_enrollment,
    find_eligible_promotion_candidate
)
from .store import CourseStore


class CourseEnrollmentService:
    """
    Service for managing enrollment and waitlist for a single course offering.
    
    Responsibilities:
    - Validate enrollment requests
    - Coordinate domain logic and storage
    - Handle waitlist promotion
    - Provide consistent state snapshots
    """
    
    def __init__(self, course_id: str, capacity: int, prerequisite_course_id: str):
        """
        Initialize service for a course offering.
        
        Args:
            course_id: Unique course identifier
            capacity: Maximum enrolled learners
            prerequisite_course_id: Course that must be completed to enroll
        """
        self.store = CourseStore(course_id, capacity, prerequisite_course_id)
        self._learner_lookup: Dict[str, Learner] = {}  # For eligibility checks
        self._service_lock = Lock()  # For atomic operations
    
    def register_learner(self, learner: Learner) -> None:
        """Register a learner for eligibility lookups."""
        self._learner_lookup[learner.id] = learner
    
    def enroll(self, learner: Learner) -> EnrollmentOutcome:
        """
        Enroll a learner in the course.
        
        Returns:
            EnrollmentOutcome with success, status ('enrolled'/'waitlisted'), message
        """
        self.register_learner(learner)
        
        with self._service_lock:
            # Validate: check for duplicates
            enrolled_set = {l_id for l_id in self.store._enrolled_learners}
            waitlist_ids = [w_id for w_id, _ in self.store.get_waitlist_copy()]
            
            dup_check = validate_enrollment(learner.id, enrolled_set, waitlist_ids)
            if dup_check:
                return EnrollmentOutcome(
                    success=False,
                    result_code=dup_check,
                    message=f"Learner {learner.id} already {dup_check.value}",
                    learner_id=learner.id
                )
            
            # Check eligibility
            if not is_eligible(learner, self.store.prerequisite_course_id):
                # Ineligible: add to waitlist (skip-and-retain policy)
                self.store.add_to_waitlist(learner.id)
                return EnrollmentOutcome(
                    success=True,
                    result_code=OperationResult.INELIGIBLE_NO_PREREQUISITE,
                    message=f"Learner {learner.id} added to waitlist (prerequisite not met)",
                    status="waitlisted",
                    learner_id=learner.id
                )
            
            # Eligible: check capacity
            if self.store.has_capacity():
                self.store.enroll_learner(learner.id)
                return EnrollmentOutcome(
                    success=True,
                    result_code=OperationResult.SUCCESS,
                    message=f"Learner {learner.id} enrolled successfully",
                    status="enrolled",
                    learner_id=learner.id
                )
            else:
                # Course full: add to waitlist
                self.store.add_to_waitlist(learner.id)
                return EnrollmentOutcome(
                    success=True,
                    result_code=OperationResult.SUCCESS,
                    message=f"Learner {learner.id} added to waitlist (course full)",
                    status="waitlisted",
                    learner_id=learner.id
                )
    
    def drop(self, learner_id: str) -> DropOutcome:
        """
        Drop an enrolled learner and attempt promotion from waitlist.
        
        Returns:
            DropOutcome with success, promoted_learner_id, message
        """
        with self._service_lock:
            # Verify learner is enrolled
            if not self.store.is_enrolled(learner_id):
                return DropOutcome(
                    success=False,
                    result_code=OperationResult.NOT_ENROLLED,
                    message=f"Learner {learner_id} is not enrolled",
                    promoted_learner_id=None
                )
            
            # Remove from enrollment
            self.store.remove_enrolled(learner_id)
            
            # Try to promote from waitlist
            promoted_id = self._promote_from_waitlist()
            
            message = f"Learner {learner_id} dropped successfully"
            if promoted_id:
                message += f". Promoted {promoted_id} from waitlist"
            
            return DropOutcome(
                success=True,
                result_code=OperationResult.SUCCESS,
                message=message,
                promoted_learner_id=promoted_id
            )
    
    def _promote_from_waitlist(self) -> Optional[str]:
        """
        Internal: attempt to promote first eligible learner from waitlist.
        Uses skip-and-retain policy: ineligible learners kept at front of queue in original order.
        
        Returns:
            Promoted learner ID, or None if none eligible
        """
        ineligible_buffer = []
        
        while True:
            entry = self.store.pop_waitlist_front()
            if not entry:
                # Waitlist empty
                break
            
            learner_id, added_at = entry
            
            # Check if learner still exists in lookup
            if learner_id not in self._learner_lookup:
                continue
            
            learner = self._learner_lookup[learner_id]
            
            # Check eligibility
            if is_eligible(learner, self.store.prerequisite_course_id):
                # Promote this learner
                self.store.enroll_learner(learner_id)
                # Re-add ineligible buffer to FRONT of waitlist (reverse order to maintain FIFO)
                # Reverse iteration ensures they go back in the same order they came out
                for bid, badd_at in reversed(ineligible_buffer):
                    self.store.push_waitlist_front(bid, badd_at)
                return learner_id
            else:
                # Keep in buffer (retain policy)
                ineligible_buffer.append((learner_id, added_at))
        
        # No eligible candidate found, re-add all ineligible to FRONT of waitlist (reverse order)
        for bid, badd_at in reversed(ineligible_buffer):
            self.store.push_waitlist_front(bid, badd_at)
        
        return None
    
    def get_state(self) -> dict:
        """Get current state snapshot."""
        return self.store.get_state_snapshot()
    
    def get_enrollment_status(self, learner_id: str) -> str:
        """Get enrollment status: 'enrolled', 'waitlisted', or 'not_enrolled'."""
        if self.store.is_enrolled(learner_id):
            return "enrolled"
        elif self.store.is_waitlisted(learner_id):
            return "waitlisted"
        else:
            return "not_enrolled"
    
    def get_waitlist_position(self, learner_id: str) -> Optional[int]:
        """Get position in waitlist (1-indexed), or None if not waitlisted."""
        return self.store.get_waitlist_position(learner_id)
