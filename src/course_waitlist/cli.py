"""
Command-line interface for course enrollment service.

Thin adapter layer: presents service operations as CLI commands.
"""

from typing import Optional
from .service import CourseEnrollmentService
from .domain import Learner


class CourseEnrollmentCLI:
    """Simple CLI for demonstrating course enrollment operations."""
    
    def __init__(self, service: CourseEnrollmentService):
        self.service = service
        self.learners = {}  # Cache of learner objects
    
    def add_learner(self, learner_id: str, name: str, completed_courses: list = None) -> None:
        """Add a learner to the system."""
        learner = Learner(
            id=learner_id,
            name=name,
            completed_courses=set(completed_courses or [])
        )
        self.learners[learner_id] = learner
        self.service.register_learner(learner)
    
    def enroll_command(self, learner_id: str) -> str:
        """Enroll a learner (CLI interface)."""
        if learner_id not in self.learners:
            return f"ERROR: Learner {learner_id} not found"
        
        result = self.service.enroll(self.learners[learner_id])
        return f"[{'OK' if result.success else 'FAIL'}] {result.message}"
    
    def drop_command(self, learner_id: str) -> str:
        """Drop an enrolled learner (CLI interface)."""
        result = self.service.drop(learner_id)
        return f"[{'OK' if result.success else 'FAIL'}] {result.message}"
    
    def status_command(self, learner_id: str) -> str:
        """Get enrollment status (CLI interface)."""
        status = self.service.get_enrollment_status(learner_id)
        pos = self.service.get_waitlist_position(learner_id)
        
        if status == "waitlisted":
            return f"{learner_id}: {status} (position {pos})"
        else:
            return f"{learner_id}: {status}"
    
    def stats_command(self) -> str:
        """Display course statistics (CLI interface)."""
        state = self.service.get_state()
        lines = [
            f"Course: {state['course_id']}",
            f"Capacity: {state['enrolled_count']}/{state['capacity']}",
            f"Available: {state['available_capacity']}",
            f"Waitlist: {state['waitlist_count']}",
        ]
        
        if state['enrolled_learner_ids']:
            lines.append(f"Enrolled: {', '.join(state['enrolled_learner_ids'])}")
        
        if state['waitlist']:
            waitlist_str = ", ".join(f"{wl_id}(pos {pos})" for wl_id, pos in state['waitlist'])
            lines.append(f"Waitlist: {waitlist_str}")
        
        return "\n".join(lines)


def run_interactive_demo() -> None:
    """Run an interactive demonstration of the enrollment service."""
    # Setup
    service = CourseEnrollmentService(
        course_id="CS200",
        capacity=2,
        prerequisite_course_id="CS101"
    )
    cli = CourseEnrollmentCLI(service)
    
    # Add learners
    print("\n=== Setup: Adding Learners ===")
    cli.add_learner("alice", "Alice Chen", ["CS101"])
    cli.add_learner("bob", "Bob Johnson", ["CS101"])
    cli.add_learner("charlie", "Charlie Davis", ["CS101"])
    cli.add_learner("diana", "Diana Smith", ["CS101"])
    cli.add_learner("eve", "Eve Wilson", [])  # No prerequisite
    print("[OK] 5 learners registered")
    
    # Enrollment phase
    print("\n=== Enrollment Phase ===")
    print(cli.enroll_command("alice"))
    print(cli.enroll_command("bob"))
    print(cli.enroll_command("charlie"))
    print(cli.enroll_command("diana"))
    print(cli.enroll_command("eve"))
    
    print("\n" + cli.stats_command())
    
    # Drop and promotion
    print("\n=== Drop and Promotion ===")
    print(cli.drop_command("alice"))
    
    print("\n" + cli.stats_command())
    
    # Make Eve eligible
    print("\n=== Eve Completes CS101 ===")
    cli.learners["eve"].completed_courses.add("CS101")
    print("[OK] Eve now eligible")
    
    print("\n=== Another Drop ===")
    print(cli.drop_command("bob"))
    
    print("\n" + cli.stats_command())
    
    # Error handling
    print("\n=== Error Handling ===")
    print(cli.enroll_command("eve"))  # Duplicate
    print(cli.drop_command("alice"))  # Already dropped
    
    print("\n=== Demo Complete ===\n")


if __name__ == "__main__":
    run_interactive_demo()
