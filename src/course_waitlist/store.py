"""
In-memory repository for course enrollment data.

Persistence layer: manages enrolled learners, waitlist, and learner records.
"""

from typing import Dict, Set, List, Optional, Tuple
from datetime import datetime
from threading import Lock
from .domain import Learner, EnrollmentEntry, EnrollmentStatus


class CourseStore:
    """
    In-memory repository for a single course offering.
    
    Thread-safe (uses lock for consistency).
    """
    
    def __init__(self, course_id: str, capacity: int, prerequisite_course_id: str):
        self.course_id = course_id
        self.capacity = capacity
        self.prerequisite_course_id = prerequisite_course_id
        
        self._enrolled_learners: Set[str] = set()  # O(1) lookup
        self._waitlist: List[Tuple[str, datetime]] = []  # FIFO order
        self._enrollment_records: Dict[str, EnrollmentEntry] = {}  # Tracking
        self._lock = Lock()
    
    def enroll_learner(self, learner_id: str) -> None:
        """Add learner to enrolled (must have capacity)."""
        with self._lock:
            self._enrolled_learners.add(learner_id)
            self._enrollment_records[learner_id] = EnrollmentEntry(
                learner_id=learner_id,
                enrolled_at=datetime.now(),
                status=EnrollmentStatus.ENROLLED
            )
    
    def add_to_waitlist(self, learner_id: str) -> None:
        """Add learner to waitlist."""
        with self._lock:
            self._waitlist.append((learner_id, datetime.now()))
            self._enrollment_records[learner_id] = EnrollmentEntry(
                learner_id=learner_id,
                enrolled_at=datetime.now(),
                status=EnrollmentStatus.WAITLISTED
            )
    
    def remove_enrolled(self, learner_id: str) -> bool:
        """Remove learner from enrolled. Returns True if removed."""
        with self._lock:
            if learner_id in self._enrolled_learners:
                self._enrolled_learners.discard(learner_id)
                if learner_id in self._enrollment_records:
                    del self._enrollment_records[learner_id]
                return True
            return False
    
    def remove_from_waitlist(self, learner_id: str) -> bool:
        """Remove learner from waitlist. Returns True if removed."""
        with self._lock:
            for i, (wl_id, _) in enumerate(self._waitlist):
                if wl_id == learner_id:
                    self._waitlist.pop(i)
                    if learner_id in self._enrollment_records:
                        del self._enrollment_records[learner_id]
                    return True
            return False
    
    def pop_waitlist_front(self) -> Optional[Tuple[str, datetime]]:
        """Remove and return first learner from waitlist."""
        with self._lock:
            if self._waitlist:
                return self._waitlist.pop(0)
            return None
    
    def push_waitlist_back(self, learner_id: str, added_at: datetime) -> None:
        """Add learner to end of waitlist."""
        with self._lock:
            self._waitlist.append((learner_id, added_at))
    
    def push_waitlist_front(self, learner_id: str, added_at: datetime) -> None:
        """Insert learner at front of waitlist (for FIFO skip-and-retain retention)."""
        with self._lock:
            self._waitlist.insert(0, (learner_id, added_at))
    
    def is_enrolled(self, learner_id: str) -> bool:
        """Check if learner is enrolled."""
        with self._lock:
            return learner_id in self._enrolled_learners
    
    def is_waitlisted(self, learner_id: str) -> bool:
        """Check if learner is waitlisted."""
        with self._lock:
            return any(wl_id == learner_id for wl_id, _ in self._waitlist)
    
    def get_enrolled_count(self) -> int:
        """Get number of enrolled learners."""
        with self._lock:
            return len(self._enrolled_learners)
    
    def get_waitlist_count(self) -> int:
        """Get number of waitlisted learners."""
        with self._lock:
            return len(self._waitlist)
    
    def get_waitlist_position(self, learner_id: str) -> Optional[int]:
        """Get position in waitlist (1-indexed), or None."""
        with self._lock:
            for i, (wl_id, _) in enumerate(self._waitlist):
                if wl_id == learner_id:
                    return i + 1
            return None
    
    def get_state_snapshot(self) -> dict:
        """Get immutable snapshot of current state."""
        with self._lock:
            return {
                'course_id': self.course_id,
                'capacity': self.capacity,
                'prerequisite_course_id': self.prerequisite_course_id,
                'enrolled_count': len(self._enrolled_learners),
                'available_capacity': self.capacity - len(self._enrolled_learners),
                'enrolled_learner_ids': list(self._enrolled_learners),
                'waitlist_count': len(self._waitlist),
                'waitlist': [(wl_id, pos + 1) for pos, (wl_id, _) in enumerate(self._waitlist)]
            }
    
    def has_capacity(self) -> bool:
        """Check if course has available capacity."""
        with self._lock:
            return len(self._enrolled_learners) < self.capacity
    
    def get_waitlist_copy(self) -> List[Tuple[str, datetime]]:
        """Get copy of waitlist (for processing)."""
        with self._lock:
            return list(self._waitlist)
    
    def clear_waitlist(self) -> None:
        """Clear all waitlist entries."""
        with self._lock:
            self._waitlist.clear()
