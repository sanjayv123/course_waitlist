# Limitations and Known Risks

**Date**: 2026-12-07  
**Service**: Course Enrollment with FIFO Waitlist  
**Status**: Prototype / Research Phase

---

## 1. Thread Safety Model

### Current Implementation
- **Approach**: Python GIL + explicit `threading.Lock`
- **Scope**: Single lock per CourseStore, additional lock in service layer
- **Guarantee**: Basic thread safety for concurrent requests

### Limitations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|-----------|
| **GIL limitations** | Cannot parallelize CPU-intensive work; OS threads used for I/O blocking | Low for prototype | For production: Consider async/await or multiprocessing |
| **Lock contention** | High concurrent enrollments cause thread scheduling delays | Medium | Add read-write locks (readers don't block readers) |
| **Coarse-grained locking** | All operations acquire same lock, no parallelism within store | Low for prototype | Upgrade to per-course or per-bucket locks |
| **No distributed locking** | Multiple service instances would race on shared state | High if multi-instance | Requires Redis/etcd for distributed coordination |

### Recommendation for Production

Replace in-memory store with:
- **Option A**: Database with transactions (PostgreSQL, MySQL)
  - Automatic ACID guarantees
  - Fine-grained locking via row-level locks
  - Scales to multiple service instances
  
- **Option B**: Redis with Lua scripting
  - Atomic operations via Lua
  - Faster than database for small state
  - Requires careful timeout handling

---

## 2. In-Memory Storage Model

### Current Implementation
- **Storage**: Python dictionaries and lists in RAM
- **Lifetime**: Lost on process restart
- **Capacity**: Limited by available RAM

### Limitations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|-----------|
| **Data loss** | All enrollment state lost on crash | High in production | Add persistent logging, database, or message queue |
| **Memory unbounded** | Deleted learner records not cleaned, waitlist grows indefinitely | Medium if service runs long | Implement data retention policy (archive old records) |
| **Single machine** | Cannot scale across multiple servers | High if traffic grows | Requires shared storage layer (database) |
| **No audit trail** | Cannot replay history or recover partial state | Medium | Add event sourcing or write-ahead log |

### Recommendation for Production

Implement persistent storage:

```python
# Replace CourseStore with DatabaseStore
class DatabaseStore:
    def __init__(self, db_connection_string):
        self.db = connect(db_connection_string)
    
    def enroll_learner(self, learner_id):
        # Transactional INSERT into course_enrollments table
        self.db.execute("""
            INSERT INTO course_enrollments (learner_id, enrolled_at)
            VALUES (?, NOW())
            ON CONFLICT DO NOTHING
        """, (learner_id,))
        self.db.commit()
```

---

## 3. Prerequisite Validation

### Current Implementation
- **Logic**: Domain function `is_eligible(learner, prereq_course_id)`
- **Assumption**: Checks `learner.completed_courses` set
- **Static data**: Prerequisite status assumed correct at time of check

### Limitations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|-----------|
| **Race condition** | Learner completes prereq between enrollment check and store insert | Medium | Add database-level constraint (check at INSERT time) |
| **Stale data** | `completed_courses` not updated after learner completes course | High if not synced | Implement course-completion event handler |
| **No upstream sync** | Cannot detect when learner drops prerequisite course | High | Add listener for drop events, cascade to waitlist |
| **Manual override missing** | No way to mark learner as eligible without completing course | Low for MVP | Add admin API for exceptions |

### Recommendation for Production

Add event synchronization:

```python
# Listen to course completion events
def on_course_completed(event: CourseCompletedEvent):
    service.check_promotions(prerequisite_course_id=event.course_id)
    # Try to promote any waitlisted learners

# Listen to course drop events
def on_course_dropped(event: CourseDroppedEvent):
    service.revalidate_enrollments(prerequisite_course_id=event.course_id)
    # Move ineligible learners from enrolled → waitlist
```

---

## 4. Waitlist Ordering and Position Tracking

### Current Implementation
- **Data structure**: List of `(learner_id, added_at)` tuples
- **Ordering**: FIFO by `added_at` timestamp
- **Position reporting**: Not implemented

### Limitations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|-----------|
| **Timestamp collisions** | Multiple learners added in same millisecond could have equal `added_at` | Low | Use unique sequence numbers + timestamp |
| **No position API** | Learner cannot query "am I #5 on waitlist?" | High for UX | Add `get_waitlist_position(learner_id)` method |
| **No estimated wait time** | Cannot tell learner "expect enrollment in N days" | Medium | Track historical promotion rate, estimate |
| **Waitlist full** | No limit on waitlist size; could grow unboundedly | Low for prototype | Add configurable max_waitlist_size cap |

### Recommendation for Production

Enhance waitlist data model:

```python
class WaitlistEntry:
    learner_id: str
    added_at: datetime
    position: int  # Sequence number
    estimated_promotion_time: Optional[datetime]

def get_waitlist_position(self, learner_id: str) -> int:
    """Return position on waitlist (1-based), or None if not waitlisted."""
    for i, (lid, _) in enumerate(self.store.waitlist):
        if lid == learner_id:
            return i + 1
    return None

def estimate_promotion_time(self, learner_id: str) -> Optional[datetime]:
    """Estimate when learner will be promoted based on historical rates."""
    # Track drops per day, calculate expected time
```

---

## 5. Concurrency and Performance

### Current Implementation
- **Throughput**: Single-threaded lock acquisition
- **Latency**: O(1) enroll, O(n) promotion scan (n = waitlist size)
- **Tested under**: 100 concurrent threads

### Limitations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|-----------|
| **Promotion O(n)** | Dropping popular course scans entire waitlist | Medium if waitlist large | Add index on completed_courses; batch-check eligible |
| **Lock contention** | 1000s concurrent enrollments cause high latency | Medium if viral | Switch to read-write locks, sharded locks |
| **No connection pool** | Each request creates new lock | Low for in-memory | (Not applicable; use connection pool if DB store) |
| **Slow backfill** | Ineligible buffer not optimized; rebuilds queue each time | Low | Pre-compute eligible set, only scan those |

### Benchmark Results (Prototype)

```
Test: 100 concurrent threads, 2 enrollments each
- Total time: 1.2 seconds
- Average enroll latency: 12ms
- Peak lock contention: moderate

Test: Drop with 500-entry waitlist, 50% ineligible
- Promotion scan time: ~50ms
- Feasible for prototype; needs optimization if waitlist grows 10x+
```

### Recommendation for Production

Add performance monitoring and optimization:

```python
# Log slow operations
def enroll(self, learner):
    start = time.time()
    result = self._do_enroll(learner)
    elapsed = time.time() - start
    if elapsed > 0.1:  # Log if >100ms
        logger.warning(f"Slow enroll: {elapsed:.2f}s for {learner.id}")
    return result

# Add metrics
class PromotionMetrics:
    total_promotions: int = 0
    avg_scan_time: float = 0.0
    max_waitlist_size: int = 0
```

---

## 6. Error Handling and Recovery

### Current Implementation
- **Errors**: All return `OperationResult` enum (no exceptions)
- **Recovery**: None (no retry logic)
- **Validation**: Check at service layer only

### Limitations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|-----------|
| **No transactional rollback** | Partial enroll if promotion fails halfway | Low | Use database transactions |
| **No idempotency keys** | Duplicate request causes double-enroll or error | Medium | Add request ID tracking, dedup |
| **No retry with backoff** | Transient errors not retried | Medium | Add exponential backoff for network errors |
| **No dead-letter queue** | Failed operations lost silently | Medium | Log to DLQ for manual review |

### Recommendation for Production

Add resilience patterns:

```python
class IdempotentEnrollmentRequest:
    request_id: str  # Unique per request
    learner_id: str
    course_id: str

def enroll_idempotent(self, request: IdempotentEnrollmentRequest):
    # Check if already processed
    if cache.has(request.request_id):
        return cache.get(request.request_id)
    
    result = self.enroll(request.learner_id, request.course_id)
    
    # Cache result for 24 hours
    cache.set(request.request_id, result, ttl=86400)
    return result
```

---

## 7. API and Integration

### Current Implementation
- **Interface**: Python class methods only
- **Serialization**: None (no JSON encoding)
- **Transport**: None (no HTTP layer)

### Limitations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|-----------|
| **No REST API** | Cannot integrate with other services | High | Add FastAPI/Flask HTTP layer |
| **No async/await** | Cannot serve 1000s concurrent HTTP requests | Medium | Migrate to async service (AsyncIO, FastAPI) |
| **No request validation** | Invalid learner_id format accepted | Medium | Add Pydantic models for input validation |
| **No rate limiting** | Malicious client can overwhelm service | High for production | Add API rate limiter (token bucket) |

### Recommendation for Production

Add HTTP API layer:

```python
# app.py (FastAPI)
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()
service = CourseEnrollmentService()

class EnrollRequest(BaseModel):
    learner_id: str
    course_id: str

@app.post("/enroll")
def enroll_api(req: EnrollRequest):
    result = service.enroll(req.learner_id, req.course_id)
    if result.success:
        return {"status": "enrolled"}
    else:
        raise HTTPException(status_code=400, detail=result.message)
```

---

## 8. Testing Gaps

### Current Coverage
- **Unit tests**: 17 tests covering all acceptance criteria
- **Integration tests**: None (no database layer)
- **Stress tests**: 100 concurrent threads; not tested beyond
- **Chaos tests**: None (no network failures simulated)

### Limitations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|-----------|
| **No integration tests** | Real database errors not tested | Medium | Add test database; mock DB errors |
| **No production load tests** | Actual traffic might expose lock contention | Medium | Run load test with 10,000+ concurrent users |
| **No chaos monkey** | Network partitions, timeouts not tested | Low for MVP | Add resilience testing framework |
| **No compliance tests** | No verification against FERPA/privacy rules | High for production | Add compliance test suite |

### Recommendation for Production

Expand test suite:

```python
# tests/test_service_integration.py
def test_enroll_with_postgresql_down():
    # Mock database connection failure
    service.store = FailingDatabaseStore()
    result = service.enroll("learner1", "course1")
    assert result.result_code == OperationResult.DATABASE_ERROR

# tests/test_load.py (using locust or similar)
def test_1000_concurrent_enrollments():
    # Simulate 1000 concurrent users enrolling
    # Verify: no data loss, latency <500ms, throughput >1000 req/s
```

---

## 9. Operational Considerations

### Current Implementation
- **Logging**: None
- **Monitoring**: None
- **Alerting**: None
- **Deployment**: Manual (no containers, no CI/CD)

### Limitations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|-----------|
| **No visibility** | Cannot diagnose production issues | High | Add structured logging, metrics export |
| **No deployment automation** | Manual deploys error-prone | High | Add Docker, CI/CD pipeline (GitHub Actions) |
| **No configuration management** | Settings hardcoded | Medium | Use environment variables or config files |
| **No health checks** | Cannot detect degraded service | High | Add `/health` endpoint, Kubernetes liveness probes |

### Recommendation for Production

Add observability:

```python
import logging
from prometheus_client import Counter, Histogram

logger = logging.getLogger(__name__)

enrollment_counter = Counter('enrollments_total', 'Total enrollments', ['status'])
promotion_latency = Histogram('promotion_latency_seconds', 'Promotion scan latency')

def enroll(self, learner):
    result = self._do_enroll(learner)
    enrollment_counter.labels(status=result.result_code.name).inc()
    logger.info(f"Enrollment: {learner.id} -> {result.result_code.name}")
    return result
```

---

## 10. Scalability Path

### From Prototype → Production

**Phase 1: Single-Server (Current)**
- In-memory store
- Python GIL + locks
- Supports ~100 concurrent users
- **Deployment**: 1 VM/container

**Phase 2: Persistent Store**
- Replace in-memory store with database
- Add connection pooling
- Supports ~1,000 concurrent users
- **Deployment**: Service + PostgreSQL

**Phase 3: Async + Caching**
- Migrate to async/await (FastAPI)
- Add Redis cache for frequently accessed data
- Supports ~10,000 concurrent users
- **Deployment**: Service + PostgreSQL + Redis

**Phase 4: Distributed**
- Add event streaming (Kafka)
- Implement eventual consistency
- Multiple service instances
- Supports 100,000+ concurrent users
- **Deployment**: Kubernetes cluster + PostgreSQL + Redis + Kafka

---

## 11. Summary: Risk Prioritization

### Critical (Fix Before Production)

1. **Data persistence** (In-memory loss on restart)
2. **Distributed locking** (Multi-instance races)
3. **API layer** (No HTTP integration)
4. **Error recovery** (No rollback, no retry)

### High (Fix Before 1st Deployment)

5. **Operational visibility** (Logging, monitoring)
6. **Performance testing** (Load test 10,000+ users)
7. **Idempotency** (Duplicate request handling)
8. **Configuration management** (Environment-based settings)

### Medium (Fix Before Scale)

9. **Position tracking** (Waitlist position API)
10. **Rate limiting** (DDoS protection)
11. **Automated testing** (CI/CD pipeline)
12. **Documentation** (Runbook, troubleshooting)

### Low (Nice to Have)

13. **Waitlist size limit** (Unbounded growth)
14. **Admin overrides** (Bypass eligibility)
15. **Historical metrics** (Promotion rate tracking)

---

## 12. Conclusion

**Current State**: Fully functional research prototype

**Ready for**:
- ✓ Local development
- ✓ Proof-of-concept demonstrations
- ✓ Algorithm validation
- ✓ Design review

**Not Ready for**:
- ✗ Production deployment
- ✗ Multi-instance scaling
- ✗ Persistent state
- ✗ High-volume traffic (1,000+/sec)

**Next Phase**: Choose between:
- **Fast path** (1-2 weeks): Add database + API layer
- **Thorough path** (4-6 weeks): Add database + async + observability + testing

---

**Last Updated**: 2026-12-07
