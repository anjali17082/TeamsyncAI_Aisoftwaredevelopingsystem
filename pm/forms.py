from django import forms
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from .models import User, Project, Task, DailyTaskReport, UserStory, Sprint


# ---------- Create User Form (Registration / Add User) ----------
class CustomUserCreationForm(UserCreationForm):

    class Meta(UserCreationForm.Meta):
        model = User
        fields = (
            'username',
            'email',
            'role',
            'employee_role',
            'skills',
            'work_experience',
            'area_of_interest',
            'education',
            'certifications',
            'previous_projects',
            'bio',
        )


# ---------- Update User Form (Admin Edit User) ----------
class CustomUserChangeForm(UserChangeForm):

    password = None

    class Meta:
        model = User
        fields = (
            'username',
            'email',
            'role',
            'employee_role',
            'availability',
            'skills',
            'work_experience',
            'area_of_interest',
            'education',
            'certifications',
            'previous_projects',
            'bio',
        )


# ---------- Employee Profile Update Form ----------
class EmployeeProfileForm(forms.ModelForm):

    class Meta:
        model = User
        fields = (
            'employee_role',
            'availability',
            'skills',
            'work_experience',
            'area_of_interest',
            'education',
            'certifications',
            'previous_projects',
            'bio',
        )

        widgets = {
            'employee_role': forms.Select(attrs={'class': 'form-control'}),
            'availability': forms.Select(attrs={'class': 'form-control'}),
            'skills': forms.Textarea(attrs={'class': 'form-control'}),
            'work_experience': forms.TextInput(attrs={'class': 'form-control'}),
            'area_of_interest': forms.TextInput(attrs={'class': 'form-control'}),
            'education': forms.TextInput(attrs={'class': 'form-control'}),
            'certifications': forms.Textarea(attrs={'class': 'form-control'}),
            'previous_projects': forms.Textarea(attrs={'class': 'form-control'}),
            'bio': forms.Textarea(attrs={'class': 'form-control'}),
        }


# ---------- Project Form ----------
class ProjectForm(forms.ModelForm):

    class Meta:
        model = Project
        fields = (
            'title',
            'description',
            'start_date',
            'end_date',
            'requirements',
            'technology',
        )

        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control'}),
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'requirements': forms.Textarea(attrs={'class': 'form-control'}),
            'technology': forms.TextInput(attrs={'class': 'form-control'}),
        }


# ---------- Task Form ----------
class TaskForm(forms.ModelForm):

    class Meta:
        model = Task
        fields = (
            'title',
            'description',
            'project',
            'assigned_to',
            'deadline',
            'status',
        )

        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control'}),
            'project': forms.Select(attrs={'class': 'form-control', 'id': 'id_project'}),
            'assigned_to': forms.Select(attrs={'class': 'form-control', 'id': 'id_assigned_to'}),
            'deadline': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'status': forms.Select(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        project_id = kwargs.pop('project_id', None)
        super().__init__(*args, **kwargs)

        # If a specific project is selected, show only its team members who are occupied
        if project_id:
            try:
                project = Project.objects.get(pk=project_id)
                self.fields['assigned_to'].queryset = project.team_members.filter(role='employee', availability='occupied')
            except Exception:
                self.fields['assigned_to'].queryset = User.objects.none()
        else:
            # No project selected, show no one until a project is chosen
            self.fields['assigned_to'].queryset = User.objects.none()

# ---------- Scrumban Backlog Form ----------
class ScrumbanBacklogForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ('title', 'description', 'project', 'priority')
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'project': forms.Select(attrs={'class': 'form-control'}),
            'priority': forms.Select(attrs={'class': 'form-select'}),
        }


# ---------- Daily Task Report Form ----------
class DailyTaskReportForm(forms.ModelForm):

    class Meta:
        model = DailyTaskReport
        fields = ('done_today', 'pending', 'status')

        widgets = {
            'done_today': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'What did you accomplish today?'
            }),
            'pending': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'What is still pending?'
            }),
            'status': forms.Select(attrs={'class': 'form-select'}),
        }


# ---------- User Story Form (Backlog) ----------
class UserStoryForm(forms.ModelForm):

    class Meta:
        model = UserStory
        fields = ('title', 'description', 'project', 'priority', 'story_points')

        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'project': forms.Select(attrs={'class': 'form-control'}),
            'priority': forms.Select(attrs={'class': 'form-select'}),
            'story_points': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
        }


# ---------- Sprint Form ----------
class SprintForm(forms.ModelForm):

    class Meta:
        model = Sprint
        fields = ('name', 'goal', 'project', 'start_date', 'end_date', 'user_stories')

        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'goal': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'project': forms.Select(attrs={'class': 'form-control'}),
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'end_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'user_stories': forms.CheckboxSelectMultiple(),
        }

    def __init__(self, *args, **kwargs):
        project_id = kwargs.pop('project_id', None)
        super().__init__(*args, **kwargs)

        if project_id:
            # Only show backlog stories for the selected project
            self.fields['user_stories'].queryset = UserStory.objects.filter(
                project_id=project_id,
                status='backlog'
            )
        else:
            self.fields['user_stories'].queryset = UserStory.objects.none()