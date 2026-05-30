from django.contrib.auth.models import AbstractUser
from django.db import models
from django.conf import settings
from datetime import date


class User(AbstractUser):

    ROLE_CHOICES = (
        ('admin', 'Admin'),
        ('project_manager', 'Project Manager'),
        ('employee', 'Employee'),
    )

    EMPLOYEE_ROLE_CHOICES = (
        ('frontend', 'Frontend Developer'),
        ('backend', 'Backend Developer'),
        ('qa', 'QA Engineer'),
        ('ba', 'Business Analyst'),
        ('devops', 'DevOps Engineer'),
    )

    AVAILABILITY_CHOICES = (
        ('free', 'Free'),
        ('occupied', 'Occupied'),
        ('working', 'Working'),
    )

    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='employee')

    is_approved = models.BooleanField(
        default=False,
        help_text="Admin must approve PM/Employee registrations before they can log in."
    )

    employee_role = models.CharField(
        max_length=20,
        choices=EMPLOYEE_ROLE_CHOICES,
        blank=True,
        null=True
    )

    availability = models.CharField(
        max_length=10,
        choices=AVAILABILITY_CHOICES,
        default='free'
    )

    skills = models.TextField(blank=True, help_text="Comma separated skills")
    work_experience = models.TextField(blank=True)
    area_of_interest = models.TextField(blank=True)

    education = models.TextField(blank=True)
    certifications = models.TextField(blank=True)
    previous_projects = models.TextField(blank=True)
    bio = models.TextField(blank=True)

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"


class Project(models.Model):

    STATUS_CHOICES = (
        ('active', 'Active'),
        ('completed', 'Completed'),
    )

    METHODOLOGY_CHOICES = (
        ('none', 'Unassigned'),
        ('scrum', 'Scrum'),
        ('kanban', 'Kanban'),
        ('scrumban', 'Scrumban'),
    )

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)

    start_date = models.DateField()
    end_date = models.DateField()

    requirements = models.TextField()

    technology = models.CharField(
        max_length=200,
        help_text="e.g. Python, Django, React"
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='active'
    )

    methodology = models.CharField(
        max_length=20,
        choices=METHODOLOGY_CHOICES,
        default='none'
    )

    created_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='projects_created',
        limit_choices_to={'role': 'project_manager'}
    )

    team_members = models.ManyToManyField(
        User,
        related_name='projects_assigned',
        blank=True,
        limit_choices_to={'role': 'employee'}
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    manually_reopened = models.BooleanField(default=False)


    def save(self, *args, **kwargs):
        """
        Save project. Status is managed manually via views.
        """
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class Task(models.Model):

    STATUS_CHOICES = (
        ('backlog', 'Backlog'),
        ('todo', 'To Do'),
        ('in_progress', 'In Progress'),
        ('review', 'In Review'),
        ('completed', 'Completed'),
    )

    PRIORITY_CHOICES = (
        ('high', 'High'),
        ('medium', 'Medium'),
        ('low', 'Low'),
    )

    title = models.CharField(max_length=200)
    description = models.TextField()
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='medium')

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='tasks'
    )

    assigned_to = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tasks',
        limit_choices_to={'role': 'employee'}
    )

    created_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='tasks_created',
        limit_choices_to={'role': 'project_manager'}
    )

    deadline = models.DateField()

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='todo'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class UserStory(models.Model):

    PRIORITY_CHOICES = (
        ('high', 'High'),
        ('medium', 'Medium'),
        ('low', 'Low'),
    )

    STATUS_CHOICES = (
        ('backlog', 'Backlog'),
        ('in_sprint', 'In Sprint'),
        ('in_progress', 'In Progress'),
        ('done', 'Done'),
    )

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='user_stories'
    )

    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default='medium')
    story_points = models.PositiveIntegerField(default=1)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='backlog')

    created_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='user_stories_created'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class Sprint(models.Model):

    STATUS_CHOICES = (
        ('active', 'Active'),
        ('completed', 'Completed'),
    )

    name = models.CharField(max_length=200)
    goal = models.TextField(blank=True)

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='sprints'
    )

    start_date = models.DateField()
    end_date = models.DateField()

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')

    user_stories = models.ManyToManyField(
        UserStory,
        related_name='sprints',
        blank=True
    )

    created_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='sprints_created'
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.project.title})"

    @property
    def total_stories(self):
        return self.user_stories.count()

    @property
    def done_stories_count(self):
        return self.user_stories.filter(status='done').count()

    @property
    def progress_percent(self):
        total = self.total_stories
        if total == 0:
            return 0
        return int((self.done_stories_count / total) * 100)


class ChatMessage(models.Model):

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='messages'
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )

    message = models.TextField()

    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username}: {self.message}"


class LeaveRequest(models.Model):

    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    )

    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='leave_requests',
        limit_choices_to={'role': 'employee'}
    )

    date = models.DateField()

    reason = models.TextField(blank=True, default='')

    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default='pending'
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('employee', 'date')
        ordering = ['date']

    def __str__(self):
        return f"{self.employee.username} – {self.date} ({self.status})"


class DailyTaskReport(models.Model):

    STATUS_CHOICES = (
        ('not_attempted', 'Not Attempted'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
    )

    employee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='daily_reports',
        limit_choices_to={'role': 'employee'}
    )

    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='daily_reports'
    )

    date = models.DateField(default=date.today)

    done_today = models.TextField(blank=True, default='', help_text='What was accomplished today')
    pending = models.TextField(blank=True, default='', help_text='What is still pending')

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='not_attempted'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('employee', 'task', 'date')
        ordering = ['-date']

    def __str__(self):
        return f"{self.employee.username} – {self.task.title} – {self.date} ({self.status})"


class Meeting(models.Model):

    PLATFORM_CHOICES = (
        ('gmeet', 'Google Meet'),
        ('teams', 'Microsoft Teams'),
    )

    title = models.CharField(max_length=300)

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='project_meetings'
    )

    created_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='meetings_created'
    )

    platform = models.CharField(max_length=10, choices=PLATFORM_CHOICES, default='gmeet')

    meeting_link = models.URLField(max_length=500)

    scheduled_at = models.DateTimeField()

    notified_members = models.ManyToManyField(
        User,
        related_name='meetings_invited',
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['scheduled_at']

    def __str__(self):
        return f"{self.title} – {self.project.title} ({self.platform})"