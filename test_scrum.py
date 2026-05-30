import os
import django

# Setup Django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ai_dev_system.settings")
django.setup()

from pm.models import User, Project, UserStory, Sprint
from django.utils import timezone
from datetime import timedelta

print("--- Starting End to End Scrum Test ---")

# 1. Setup Data
pm, _ = User.objects.get_or_create(username='test_pm', defaults={'email': 'pm@test.com', 'role': 'project_manager'})
emp, _ = User.objects.get_or_create(username='test_emp', defaults={'email': 'emp@test.com', 'role': 'employee', 'employee_role': 'developer'})

project, _ = Project.objects.get_or_create(
    title='Test Scrum Project', 
    defaults={
        'description': 'A project for testing',
        'start_date': timezone.now().date(),
        'end_date': (timezone.now() + timedelta(days=30)).date(),
        'requirements': 'None',
        'technology': 'Python',
        'methodology': 'scrum',
        'created_by': pm,
        'status': 'active'
    }
)
project.team_members.add(emp)

print(f"Created/Found Project: {project.title}")

# 2. PM creates a backlog item
story = UserStory.objects.create(
    title="As a user, I want to login",
    description="Login page requirements",
    project=project,
    priority="high",
    story_points=3,
    status="backlog",
    created_by=pm
)
print(f"PM created Backlog Story: {story.title}")
assert UserStory.objects.filter(project=project, status="backlog").count() == 1

# 3. PM creates a Sprint
sprint = Sprint.objects.create(
    name="Sprint 1 - Authentication",
    goal="Finish login",
    project=project,
    start_date=timezone.now().date(),
    end_date=(timezone.now() + timedelta(days=14)).date(),
    status="active",
    created_by=pm
)
sprint.user_stories.add(story)
story.status = 'in_sprint'
story.save()

print(f"PM created Sprint: {sprint.name}")
assert Sprint.objects.filter(project=project, status="active").count() == 1
assert sprint.user_stories.count() == 1
assert UserStory.objects.get(id=story.id).status == "in_sprint"

# 4. Employee picks up a story
picked_story = sprint.user_stories.first()
picked_story.status = 'in_progress'
picked_story.save()

print(f"Employee picked up story: {picked_story.title}")
assert UserStory.objects.get(id=story.id).status == "in_progress"

# 5. Employee marks story as done
picked_story.status = 'done'
picked_story.save()

print(f"Employee marked story as done: {picked_story.title}")
assert UserStory.objects.get(id=story.id).status == "done"
assert Sprint.objects.get(id=sprint.id).progress_percent == 100

# 6. PM Completes Sprint
sprint.status = 'completed'
sprint.save()
print(f"PM completed Sprint: {sprint.name}")
assert Sprint.objects.get(id=sprint.id).status == "completed"

print("--- End to End Scrum Test Passed! ---")
