# Course Enrollment Service: Design Specification

## 1. Architecture Overview

### Layered Design

This implementation uses a **clean, layered architecture** for separation of concerns:

```
┌─────────────────────────────────────────┐
│          CLI / Client Layer             │  cli.py
├─────────────────────────────────────────┤
│      Service / Orchestration Layer      │  service.py
│  (Validation, coordination, locking)    │
├─────────────────────────────────────────┤
│      Domain Logic Layer                 │  domain.py
│  (Pure types, no side effects)          │
├─────────────────────────────────────────┤
│      Persistence / Store Layer          │  store.py
│  (In-memory repository, thread-safe)    │
└─────────────────────────────────────────┘
```

### Module Responsibilities

| Module | Responsibility | Key Classes |
|--------|-----------------|-------------|
| **domain.py** | Pure domain types and logic | Learner, EnrollmentOutcome, OperationResult |
| **store.py** | In-memory persistence, thread safety | CourseStore |
| **service.py** | Orchestration, validation, promotion | CourseEnrollmentService |
| **cli.py** | Command-line interface adapter | CourseEnrollmentCLI |

---

## 2. Data Model

### Core Entities

```python
Learner
├─ id: str                           # Unique identifier
├─ name: str                         # Display name
└─ completed_courses: Set[str]       # Completed prerequisite courses

CourseOffering (via CourseStore)
├─ course_id: str                    # Unique course identifier
├─ capacity: int                     # Maximum enrolled learners
├─ prerequisite_course_id: str       # Required prerequisite
├─ enrolled_learners: Set[str]       # Enrolled learner IDs
├─ waitlist: List[(str, datetime)]   # (learner_id, added_at) tuples
└─ enrollment_records: Dict          # Tracking enrollments
```

### Result Types

```python
EnrollmentOutcome
├─ success: bool
├─ result_code: OperationResult      # Enum: SUCCESS, ALREADY_ENROLLED, etc.
├─ message: str                      # Human-readable message
├─ status: Optional[str]             # 'enrolled' or 'waitlisted'
└─ learner_id: Optional[str]

DropOutcome
├─ success: bool
├─ result_code: OperationResult
├─ message: str
└─ promoted_learner_id: Optional[str]
```

---

## 3. Enrollment and Capacity Invariants

### Invariant 1: Single Enrollment
- A learner appears exactly once across {enrolled, waitlist}
- Duplicate requests rejected with clear error
- No duplicate records created

### Invariant 2: Capacity Constraint
- `len(enrolled_learners) ≤ capacity` at all times
- Eligible learners enroll immediately if capacity available
- Full course → eligible learner joins waitlist
- Ineligible learner → joins waitlist (regardless of capacity)

### Invariant 3: Eligibility Requirement
- Learner eligible if: `prerequisite_course_id in learner.completed_courses`
- Ineligible learners added to waitlist but NOT enrolled
- Ineligible learner CAN be promoted if becomes eligible later

---

## 4. Waitlist Promotion Algorithm

### Skip-and-Retain Policy

When a learner drops and seat opens:

```
1. Scan waitlist from front (FIFO)
2. For each candidate:
   - If eligible (prerequisite complete):
     → Promote immediately
   - If ineligible:
     → Keep in waitlist (move to back)
3. Repeat until eligible found or waitlist empty
4. If no eligible: no promotion occurs
```

### Why Skip-and-Retain?

- **Fairness**: Eligible learners promoted in FIFO order
- **Opportunity**: Ineligible learners can be promoted later if they complete prerequisite
- **Consistency**: Same learner never re-processed in same drop operation

### Example

```
Before: Waitlist = [Charlie (eligible), Diana (eligible), Eve (ineligible)]
Drop Alice (capacity opens):
  → Check Charlie: eligible → PROMOTE
  → Eve retained in waitlist (skipped but kept)
After: Enrolled = [..., Charlie], Waitlist = [Diana, Eve]

Later: Eve completes CS101 (becomes eligible)
Drop Diana (capacity opens):
  → Check Eve: now eligible → PROMOTE
After: Enrolled = [..., Eve], Waitlist = []
```

---

## 5. Service API

### CourseEnrollmentService

```python
def __init__(course_id, capacity, prerequisite_course_id)
    # Create service for a course offering

def register_learner(learner: Learner)
    # Register learner for eligibility lookups

def enroll(learner: Learner) -> EnrollmentOutcome
    # Enroll or waitlist a learner
    # Returns: success, status, message

def drop(learner_id: str) -> DropOutcome
    # Drop enrolled learner, attempt promotion
    # Returns: success, promoted_learner_id, message

def get_state() -> dict
    # Immutable snapshot: enrolled_count, waitlist, etc.

def get_enrollment_status(learner_id: str) -> str
    # Returns: 'enrolled', 'waitlisted', 'not_enrolled'

def get_waitlist_position(learner_id: str) -> Optional[int]
    # Returns: 1-indexed position or None
```

### Result Objects (All Outcomes Immutable)

**EnrollmentOutcome**: success, result_code, message, status, learner_id  
**DropOutcome**: success, result_code, message, promoted_learner_id

No exceptions thrown (expected errors returned as result codes).

---

## 6. Thread Safety

### Locking Strategy

```python
# Service level
_service_lock (Lock)      # Serializes enroll/drop operations (atomic)

# Store level
_lock (Lock) per method   # Protects individual store operations
```

**Atomicity**: Each enroll/drop operation is atomic (held in service_lock).  
**Consistency**: Waitlist state maintained correctly even with concurrent requests.

---

## 7. Store Layer (Persistence)

### CourseStore

In-memory thread-safe repository:

```python
# Public methods
enroll_learner(learner_id)        # Add to enrolled
add_to_waitlist(learner_id)       # Add to waitlist
remove_enrolled(learner_id)       # Remove from enrolled
pop_waitlist_front()              # Remove first from waitlist
push_waitlist_back(learner_id)    # Re-add to end of waitlist
is_enrolled(learner_id)
is_waitlisted(learner_id)
get_state_snapshot()              # Immutable state view
```

**Thread-Safe**: All operations use internal lock.  
**Data Structures**:
- Enrolled: Set (O(1) lookup)
- Waitlist: List (O(n) promotion, maintains FIFO)
- Records: Dict (tracking)

---

## 8. Domain Logic (Pure Functions)

No I/O, no side effects, easy to unit test:

```python
is_eligible(learner, prerequisite_course_id) -> bool
    # Check if learner meets prerequisite

validate_enrollment(learner_id, enrolled_set, waitlist_ids) -> Optional[OperationResult]
    # Check for duplicates

find_eligible_promotion_candidate(waitlist, learner_lookup, prerequisite) -> Optional[int]
    # Find index of first eligible learner (doesn't modify)
```

---

## 9. Key Assumptions

### Assumptions

1. **Single Course Offering**: Service manages one offering only
2. **Single Prerequisite**: One prior course required; no complex rules
3. **Prerequisite Immutable**: Once completed, cannot be un-completed
4. **Learner Completion**: External system maintains `learner.completed_courses`
5. **In-Memory State**: No persistence to database (can extend)
6. **Skip-and-Retain**: Ineligible learners retained in waitlist

### Non-Assumptions

- Multiple offerings (extend via CourseService wrapper)
- Complex prerequisite logic (extend domain logic)
- Notifications (add via event bus)
- API endpoints (add via Flask/FastAPI)
- Concurrency guarantees beyond locking (upgradeable)

---

## 10. Tradeoffs

| Decision | Chosen | Rationale | Alternative |
|----------|--------|-----------|--------------|
| **Locking** | Pessimistic (Lock) | Simple, correct, no race conditions | Optimistic (compare-and-swap) |
| **Persistence** | None (in-memory) | Scope: prototype; can add later | SQLite, PostgreSQL |
| **Result Type** | Dict-based | Serializable to JSON easily | Exception-based |
| **Eligibility** | Single course prerequisite | Simpler; covers most cases | Graph-based prerequisites |
| **Waitlist** | List (O(n) promotion) | FIFO simplicity; fast for small n | Priority queue (complex) |

---

## 11. Limitations and Follow-Up Risks

### Known Limitations

1. **No Persistence**: State lost on shutdown
2. **No Concurrency Guarantees**: Relies on Python GIL + locks (not production-safe for high load)
3. **Single Prerequisite**: No complex prerequisite rules
4. **No Audit Trail**: No history of enrollments/drops
5. **Manual Prerequisite Sync**: External system must maintain learner.completed_courses
6. **No Notifications**: No email/alert on promotion

### Follow-Up Risks

| Risk | Mitigation |
|------|-----------|
| **State corruption under load** | Test with concurrent loads; add explicit locking verification |
| **Data loss on restart** | Implement serialization (JSON snapshot) or database persistence |
| **Prerequisite data drift** | Add validation/sync mechanism; audit completed_courses |
| **Unfair promotion order** | Add invariant checker to verify FIFO order maintained |
| **Stale eligibility checks** | Cache prerequisite lookup or add invalidation |

### Validation Checklist

- ✓ No learner appears in both enrolled and waitlist
- ✓ Enrolled count never exceeds capacity
- ✓ Waitlist order preserved (FIFO)
- ✓ Ineligible learners retained on skip
- ✓ Duplicate enrollments rejected
- ✓ Invalid drops fail safely

---

## 12. Future Extensions

### Phase 1: Persistence
```python
def save(filename):
    # Serialize to JSON snapshot
    
def load(cls, filename):
    # Deserialize from JSON
```

### Phase 2: Multiple Offerings
```python
class CourseService:
    def __init__(self):
        self.offerings = {}  # course_id -> CourseEnrollmentService
    
    def create_offering(self, course_id, capacity, prerequisite):
        # Create and register new offering
```

### Phase 3: Concurrency Improvements
```python
# Add read-write lock (RWLock) for state queries
# Add event-driven promotion via callback
# Add metrics/observability
```

### Phase 4: REST API
```python
from flask import Flask

app = Flask(__name__)

@app.route('/courses/<course_id>/enroll', methods=['POST'])
def enroll(course_id):
    # Parse request, call service, return JSON
```

---

## 13. Testing Strategy

### Test Organization

| Test Class | Focus |
|-----------|-------|
| **TestBasicEnrollment** | Enrollment with capacity, eligibility checks |
| **TestDuplicateEnrollment** | Duplicate prevention |
| **TestDropAndPromotion** | Drop operation, FIFO promotion |
| **TestIneligibleHandling** | Skip-and-retain policy |
| **TestErrorHandling** | Error cases, state consistency |
| **TestEdgeCases** | Boundary conditions, status queries |
| **TestConcurrency** | Concurrent operations, invariant violations |

### Coverage

**17 tests** covering:
- ✓ All 7 acceptance criteria
- ✓ All error paths
- ✓ Edge cases (empty, full, positions)
- ✓ Concurrency (thread safety)

---

## 14. Example Workflow

```python
# Create service
service = CourseEnrollmentService(
    course_id="CS200",
    capacity=2,
    prerequisite_course_id="CS101"
)

# Create learners
alice = Learner(id="alice", name="Alice")
alice.completed_courses.add("CS101")  # Has prerequisite

eve = Learner(id="eve", name="Eve")   # No prerequisite

service.register_learner(alice)
service.register_learner(eve)

# Workflow
result = service.enroll(alice)         # → enrolled
result = service.enroll(eve)           # → waitlisted (ineligible)
result = service.drop("alice")         # → eve not promoted (still ineligible)
eve.completed_courses.add("CS101")     # Eve completes prerequisite
result = service.drop("bob")           # → eve promoted (now eligible)
```

---

**Design Complete** ✓  
All invariants documented, tradeoffs explained, limitations identified.
