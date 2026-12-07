"""
Comprehensive tests for CourseEnrollmentService.

Tests organized by acceptance criteria.
"""

import pytest
from threading import Thread
from src.course_waitlist import (
    CourseEnrollmentService,
    Learner,
    OperationResult,
    EnrollmentStatus
)


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def learner_alice():
    l = Learner(id="alice", name="Alice Chen")
    l.completed_courses.add("CS101")
    return l


@pytest.fixture
def learner_bob():
    l = Learner(id="bob", name="Bob Johnson")
    l.completed_courses.add("CS101")
    return l


@pytest.fixture
def learner_charlie():
    l = Learner(id="charlie", name="Charlie Davis")
    l.completed_courses.add("CS101")
    return l


@pytest.fixture
def learner_diana():
    l = Learner(id="diana", name="Diana Smith")
    l.completed_courses.add("CS101")
    return l


@pytest.fixture
def learner_ineligible():
    return Learner(id="eve", name="Eve Wilson")


@pytest.fixture
def service():
    return CourseEnrollmentService(
        course_id="CS200",
        capacity=2,
        prerequisite_course_id="CS101"
    )


# ============================================================================
# ACCEPTANCE CRITERION 1: Enrollment succeeds with available capacity
# ============================================================================

class TestBasicEnrollment:
    """Test successful enrollment when capacity available."""
    
    def test_enroll_eligible_with_capacity(self, service, learner_alice):
        result = service.enroll(learner_alice)
        
        assert result.success is True
        assert result.status == "enrolled"
        assert service.get_enrollment_status("alice") == "enrolled"
    
    def test_enroll_multiple_within_capacity(self, service, learner_alice, learner_bob):
        result1 = service.enroll(learner_alice)
        result2 = service.enroll(learner_bob)
        
        assert result1.success and result2.success
        assert service.get_state()['enrolled_count'] == 2
        assert service.get_state()['available_capacity'] == 0
    
    def test_enroll_ineligible_goes_to_waitlist(self, service, learner_ineligible):
        result = service.enroll(learner_ineligible)
        
        assert result.success is True
        assert result.status == "waitlisted"
        assert service.get_enrollment_status("eve") == "waitlisted"
        assert result.result_code == OperationResult.INELIGIBLE_NO_PREREQUISITE


# ============================================================================
# ACCEPTANCE CRITERION 2: Duplicate enrollment rejected
# ============================================================================

class TestDuplicateEnrollment:
    """Test that duplicate requests don't create duplicates."""
    
    def test_duplicate_enrollment_rejected(self, service, learner_alice):
        result1 = service.enroll(learner_alice)
        result2 = service.enroll(learner_alice)
        
        assert result1.success is True
        assert result2.success is False
        assert result2.result_code == OperationResult.ALREADY_ENROLLED
        assert service.get_state()['enrolled_count'] == 1
    
    def test_duplicate_waitlist_rejected(self, service, learner_alice, learner_bob, learner_charlie):
        # Fill course
        service.enroll(learner_alice)
        service.enroll(learner_bob)
        
        # Put on waitlist
        result1 = service.enroll(learner_charlie)
        assert result1.success is True
        
        # Try again
        result2 = service.enroll(learner_charlie)
        assert result2.success is False
        assert result2.result_code == OperationResult.ALREADY_WAITLISTED


# ============================================================================
# ACCEPTANCE CRITERION 3: Drop and FIFO promotion
# ============================================================================

class TestDropAndPromotion:
    """Test dropping and FIFO promotion from waitlist."""
    
    def test_drop_opens_capacity(self, service, learner_alice, learner_bob):
        service.enroll(learner_alice)
        service.enroll(learner_bob)
        
        assert service.get_state()['available_capacity'] == 0
        
        result = service.drop("alice")
        
        assert result.success is True
        assert service.get_state()['available_capacity'] == 1
    
    def test_fifo_promotion(self, service, learner_alice, learner_bob, learner_charlie, learner_diana):
        # Fill course
        service.enroll(learner_alice)
        service.enroll(learner_bob)
        
        # Add to waitlist (in order)
        service.enroll(learner_charlie)
        service.enroll(learner_diana)
        
        assert service.get_waitlist_position("charlie") == 1
        assert service.get_waitlist_position("diana") == 2
        
        # Drop alice, should promote charlie
        result = service.drop("alice")
        
        assert result.success is True
        assert result.promoted_learner_id == "charlie"
        assert service.get_enrollment_status("charlie") == "enrolled"
        assert service.get_enrollment_status("diana") == "waitlisted"
    
    def test_drop_non_enrolled_fails(self, service):
        result = service.drop("unknown")
        
        assert result.success is False
        assert result.result_code == OperationResult.NOT_ENROLLED


# ============================================================================
# ACCEPTANCE CRITERION 4: Ineligible learner handling (skip-and-retain)
# ============================================================================

class TestIneligibleHandling:
    """Test skip-and-retain policy for ineligible learners."""
    
    def test_ineligible_skipped_on_promotion(self, service, learner_alice, learner_bob, 
                                             learner_charlie, learner_ineligible):
        # Fill course
        service.enroll(learner_alice)
        service.enroll(learner_bob)
        
        # Add eve (ineligible) and charlie (eligible) to waitlist
        service.enroll(learner_ineligible)
        service.enroll(learner_charlie)
        
        assert service.get_waitlist_position("eve") == 1
        assert service.get_waitlist_position("charlie") == 2
        
        # Drop alice, should skip eve and promote charlie
        result = service.drop("alice")
        
        assert result.promoted_learner_id == "charlie"
        assert service.get_enrollment_status("charlie") == "enrolled"
        
        # Eve should still be in waitlist (retained)
        assert service.get_enrollment_status("eve") == "waitlisted"
        assert service.get_waitlist_position("eve") == 1
    
    def test_ineligible_becomes_eligible_later(self, service, learner_alice, learner_bob, 
                                               learner_ineligible):
        # Fill course
        service.enroll(learner_alice)
        service.enroll(learner_bob)
        
        # Add ineligible learner
        service.enroll(learner_ineligible)
        
        # Drop alice
        result = service.drop("alice")
        
        # Eve not promoted (ineligible)
        assert result.promoted_learner_id is None
        assert service.get_enrollment_status("eve") == "waitlisted"
        assert service.get_state()['enrolled_count'] == 1  # bob only
        
        # Make eve eligible
        learner_ineligible.completed_courses.add("CS101")
        
        # Drop bob
        result = service.drop("bob")
        
        # Now eve should be promoted
        assert result.promoted_learner_id == "eve"
        assert service.get_enrollment_status("eve") == "enrolled"


# ============================================================================
# ACCEPTANCE CRITERION 5: Error handling
# ============================================================================

class TestErrorHandling:
    """Test error handling and state consistency."""
    
    def test_drop_twice_idempotent(self, service, learner_alice):
        service.enroll(learner_alice)
        
        result1 = service.drop("alice")
        assert result1.success is True
        
        result2 = service.drop("alice")
        assert result2.success is False
        assert result2.result_code == OperationResult.NOT_ENROLLED
    
    def test_concurrent_state_consistency(self, service, learner_alice, learner_bob, 
                                          learner_charlie, learner_diana):
        learners = [learner_alice, learner_bob, learner_charlie, learner_diana]
        
        def enroll_learner(learner):
            service.enroll(learner)
        
        threads = [Thread(target=enroll_learner, args=(l,)) for l in learners]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        # Total should be 4 (2 enrolled, 2 waitlisted)
        total = service.get_state()['enrolled_count'] + service.get_state()['waitlist_count']
        assert total == 4
        # Enrolled should not exceed capacity
        assert service.get_state()['enrolled_count'] <= 2


# ============================================================================
# ACCEPTANCE CRITERION 6: Edge cases and comprehensive coverage
# ============================================================================

class TestEdgeCases:
    """Test edge cases and boundary conditions."""
    
    def test_empty_course(self, service):
        state = service.get_state()
        assert state['enrolled_count'] == 0
        assert state['available_capacity'] == 2
        assert state['waitlist_count'] == 0
    
    def test_full_course_all_waitlisted(self, service, learner_alice, learner_bob, learner_charlie):
        service.enroll(learner_alice)
        service.enroll(learner_bob)
        result = service.enroll(learner_charlie)
        
        assert result.status == "waitlisted"
        assert service.get_state()['available_capacity'] == 0
        assert service.get_state()['waitlist_count'] == 1
    
    def test_waitlist_position_tracking(self, service, learner_alice, learner_bob, 
                                       learner_charlie, learner_diana):
        service.enroll(learner_alice)
        service.enroll(learner_bob)
        service.enroll(learner_charlie)
        service.enroll(learner_diana)
        
        assert service.get_waitlist_position("charlie") == 1
        assert service.get_waitlist_position("diana") == 2
    
    def test_get_enrollment_status_all_states(self, service, learner_alice, learner_bob, learner_charlie):
        service.enroll(learner_alice)
        service.enroll(learner_bob)
        service.enroll(learner_charlie)
        
        assert service.get_enrollment_status("alice") == "enrolled"
        assert service.get_enrollment_status("charlie") == "waitlisted"
        assert service.get_enrollment_status("unknown") == "not_enrolled"


# ============================================================================
# ACCEPTANCE CRITERION 7: Concurrency test
# ============================================================================

class TestConcurrency:
    """Test concurrent operations don't violate invariants."""
    
    def test_concurrent_enrollments_no_overflow(self, service, learner_alice, learner_bob, 
                                                learner_charlie, learner_diana):
        learners = [learner_alice, learner_bob, learner_charlie, learner_diana]
        
        def enroll_learner(learner):
            service.enroll(learner)
        
        threads = [Thread(target=enroll_learner, args=(l,)) for l in learners]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        # Invariants:
        total = service.get_state()['enrolled_count'] + service.get_state()['waitlist_count']
        assert total == 4  # All 4 should be tracked
        assert service.get_state()['enrolled_count'] <= 2  # Can't exceed capacity


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
