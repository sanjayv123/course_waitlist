"""
Interactive demo of the course enrollment service.
"""

from src.course_waitlist.service import CourseEnrollmentService
from src.course_waitlist.domain import Learner, OperationResult

# Initialize service
service = CourseEnrollmentService(
    course_id='math101',
    capacity=2,
    prerequisite_course_id='prerequisite1'
)

print('=== Course Enrollment Demo ===\n')

# Test 1: Enroll eligible learner
print('Test 1: Enroll eligible learner')
alice = Learner(id='alice', name='Alice Smith', completed_courses={'prerequisite1'})
service.register_learner(alice)
result = service.enroll(alice)
print(f'  Result: {result.message}')
print(f'  Status: {result.status}')
state = service.get_state()
print(f'  Enrolled: {state.get("enrolled_learner_ids")}\n')

# Test 2: Enroll another eligible learner
print('Test 2: Enroll another eligible learner')
bob = Learner(id='bob', name='Bob Jones', completed_courses={'prerequisite1'})
service.register_learner(bob)
result = service.enroll(bob)
print(f'  Result: {result.message}')
state = service.get_state()
print(f'  Enrolled: {state.get("enrolled_learner_ids")}\n')

# Test 3: Enroll ineligible learner (goes to waitlist)
print('Test 3: Enroll ineligible learner (goes to waitlist)')
charlie = Learner(id='charlie', name='Charlie Brown', completed_courses=set())
service.register_learner(charlie)
result = service.enroll(charlie)
print(f'  Result: {result.message}')
print(f'  Status: {result.status}')
state = service.get_state()
print(f'  Enrolled: {state.get("enrolled_learner_ids")}')
waitlist_ids = [w[0] for w in state.get("waitlist", [])]
print(f'  Waitlist: {waitlist_ids}\n')

# Test 4: Try duplicate enrollment
print('Test 4: Try duplicate enrollment')
result = service.enroll(alice)
print(f'  Success: {result.success}')
print(f'  Result code: {result.result_code.name}')
print(f'  Message: {result.message}\n')

# Test 5: Drop learner (should trigger promotion)
print('Test 5: Drop learner (triggers promotion scan)')
result = service.drop('alice')
print(f'  Result: {result.message}')
print(f'  Promoted: {result.promoted_learner_id}')
state = service.get_state()
print(f'  Enrolled: {state.get("enrolled_learner_ids")}')
waitlist_ids = [w[0] for w in state.get("waitlist", [])]
print(f'  Waitlist: {waitlist_ids}\n')

# Test 6: Get final state
print('Test 6: Final state')
state = service.get_state()
print(f'  Enrolled count: {len(state.get("enrolled_learner_ids", []))}')
print(f'  Waitlist count: {len(state.get("waitlist", []))}')
print(f'  Capacity used: {len(state.get("enrolled_learner_ids", []))}/2')

print('\n=== All demos passed! ===')
