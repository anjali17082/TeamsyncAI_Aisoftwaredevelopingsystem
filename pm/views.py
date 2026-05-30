from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.http import HttpResponseForbidden, JsonResponse

from datetime import date, timedelta, datetime as dt
import calendar
import random
import json
import urllib.request
import urllib.error

from .models import User, Project, Task, ChatMessage, LeaveRequest, DailyTaskReport, UserStory, Sprint, Meeting
from .forms import (
    CustomUserCreationForm,
    CustomUserChangeForm,
    ProjectForm,
    TaskForm,
    EmployeeProfileForm,
    DailyTaskReportForm,
    UserStoryForm,
    SprintForm,
    ScrumbanBacklogForm,
)
from django.db.models import Q




# --- Ollama ---
OLLAMA_URL   = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "llama3"

# --- Gemini ---
GEMINI_API_KEYS = [
    "AIzaSyAonvDYUjC6pwn7-fH2vBQE5EwCsBGXfxA",
    "AIzaSyBxzraypsrQz6nTkftGttB7QLZNcxJs-b8",
    "AIzaSyAKCo6ALMXpfiy2X96_5YTt_V7M3KXkwBg",
    "AIzaSyCnAVVgaGHRf4yuw8GVixscymsBWREtXiQ4"
]

ROLE_LABELS = {
    'frontend': 'Frontend Developer',
    'backend':  'Backend Developer',
    'qa':       'QA Engineer',
    'ba':       'Business Analyst',
    'devops':   'DevOps Engineer',
}


def _skill_str(emp):
    raw = emp.skills or ''
    sl = [s.strip() for s in raw.replace(',', '\n').splitlines() if s.strip()]
    if not sl:
        return 'a broad range of technical competencies'
    if len(sl) == 1:
        return sl[0]
    return ', '.join(sl[:-1]) + ' and ' + sl[-1]


def call_ollama(prompt):
    """Call Ollama API. Returns (text, 'ollama') or (None, None) on failure."""
    try:
        payload = json.dumps({"model": OLLAMA_MODEL, "prompt": prompt, "stream": False}).encode('utf-8')
        req = urllib.request.Request(
            OLLAMA_URL,
            data=payload,
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode('utf-8'))
                text = data.get('response', '').strip()
                if text:
                    return text, 'ollama'
    except Exception:
        pass
    return None, None


def call_gemini(prompt):
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}]
    }).encode('utf-8')

    for key in GEMINI_API_KEYS:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            "gemini-2.5-flash:generateContent?key=" + key
        )
        req = urllib.request.Request(
            url,
            data=body,
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode('utf-8'))
                    candidates = data.get('candidates', [])
                    if candidates:
                        text = candidates[0]['content']['parts'][0]['text'].strip()
                        if text:
                            return text, 'gemini'
        except urllib.error.HTTPError as e:
            if e.code == 429:
                print(f"Gemini API Rate Limit hit for key {key[:10]}... trying next.")
                continue  # Try next key
            print(f"Gemini API HTTP Error: {e}")
            if hasattr(e, 'read'):
                print(f"Response: {e.read().decode('utf-8')}")
            break # Stop trying other keys if it's a structural error (e.g., 400 Bad Request)
        except Exception as e:
            print(f"Gemini API Exception: {e}")
            break
            
    return None, None


def call_ai(prompt):
    
    # text, source = call_ollama(prompt)
    # if text:
    #     return text, source
    
    text, source = call_gemini(prompt)
    if text:
        return text, source
        
    return None, None


def build_resume_prompt(emp, emp_tasks, emp_projects):
    role_label = ROLE_LABELS.get(emp.employee_role, emp.employee_role or 'Software Professional')
    skills = _skill_str(emp)
    total = emp_tasks.count()
    done = emp_tasks.filter(status='completed').count()
    proj_titles = ', '.join([p.title for p in emp_projects]) or 'None'

    return (
        f"You are an HR assistant. Write a professional 3-paragraph resume summary for the following employee.\n\n"
        f"Name: {emp.username}\n"
        f"Role: {role_label}\n"
        f"Skills: {skills}\n"
        f"Education: {emp.education or 'Not specified'}\n"
        f"Certifications: {emp.certifications or 'None'}\n"
        f"Work Experience: {emp.work_experience or 'Not specified'}\n"
        f"Previous Projects: {emp.previous_projects or 'None'}\n"
        f"Area of Interest: {emp.area_of_interest or 'Not specified'}\n"
        f"Bio: {emp.bio or 'Not specified'}\n"
        f"Assigned Projects: {proj_titles}\n"
        f"Task Stats: {done}/{total} tasks completed\n\n"
        f"Write 3 concise paragraphs. Be professional and positive."
    )


def build_report_prompt(emp, emp_tasks, emp_projects):
    role_label = ROLE_LABELS.get(emp.employee_role, emp.employee_role or 'employee')
    total = emp_tasks.count()
    done = emp_tasks.filter(status='completed').count()
    inprog = emp_tasks.filter(status='in_progress').count()
    pending = emp_tasks.filter(status='pending').count()
    proj_titles = ', '.join([p.title for p in emp_projects]) or 'None'
    today = date.today()
    overdue = [t.title for t in emp_tasks if t.deadline < today and t.status != 'completed']

    return (
        f"You are a project manager. Write a concise 3-paragraph performance report for an employee.\n\n"
        f"Name: {emp.username}\n"
        f"Role: {role_label}\n"
        f"Assigned Projects: {proj_titles}\n"
        f"Total Tasks: {total}, Completed: {done}, In Progress: {inprog}, Pending: {pending}\n"
        f"Overdue Tasks: {', '.join(overdue) if overdue else 'None'}\n\n"
        f"Paragraph 1: summarise task performance. "
        f"Paragraph 2: give a rating (Excellent/Good/Moderate/Needs Improvement) with justification. "
        f"Paragraph 3: give a specific recommendation."
    )


def generate_resume_summary(emp, emp_tasks, emp_projects):
    """Try Ollama → Gemini → fall back to local template engine."""
    prompt = build_resume_prompt(emp, emp_tasks, emp_projects)
    result, src = call_ai(prompt)
    if result:
        return result, src

    # --- Local fallback ---
    role_label = ROLE_LABELS.get(emp.employee_role, emp.employee_role or 'Software Professional')
    skills   = _skill_str(emp)
    exp      = emp.work_experience or 'multiple years of professional experience'
    edu      = emp.education or 'a strong academic background'
    certs    = emp.certifications or None
    interests = emp.area_of_interest or ''
    prev     = emp.previous_projects or ''
    bio      = emp.bio or ''

    proj_count = emp_projects.count()
    cert_line = (
        f' Additionally, {emp.username} holds certifications in {certs}, '
        f'which further validates their technical expertise.' if certs else ''
    )

    p1_opts = [
        f"{emp.username} is a results-driven {role_label} with {exp}. "
        f"Specialising in {skills}, {emp.username} has consistently delivered high-quality "
        f"software solutions and contributed meaningfully to cross-functional teams.",
        f"A dedicated {role_label}, {emp.username} brings {exp} of hands-on expertise in "
        f"{skills}. Known for a problem-solving mindset and attention to detail, they excel "
        f"in fast-paced development environments.",
    ]

    p2_opts = [
        f"Academically grounded in {edu}, {emp.username} complements theoretical knowledge "
        f"with practical application.{cert_line} Their core skill set encompasses {skills}.",
        f"Equipped with {edu},{cert_line} {emp.username} brings a solid educational foundation "
        f"to every project. Their expertise in {skills} allows them to deliver clean, scalable code.",
    ]

    proj_note = (
        f"Currently contributing to {proj_count} active project(s), "
        if proj_count > 0
        else "Well-versed in collaborating on enterprise-level software projects, "
    )
    prev_note = f" Previously, they have worked on {prev}." if prev else ''
    int_note  = f" Areas of professional interest include {interests}." if interests else ''
    bio_note  = f" {bio}" if bio else ''

    p3 = (
        f"{proj_note}{emp.username} has demonstrated the ability to manage responsibilities "
        f"effectively and deliver within deadlines.{prev_note}{int_note}{bio_note}"
    )

    return f"{random.choice(p1_opts)}\n\n{random.choice(p2_opts)}\n\n{p3}", 'local'


def generate_project_report(emp, emp_tasks, emp_projects):
    prompt = build_report_prompt(emp, emp_tasks, emp_projects)
    result, src = call_ai(prompt)
    if result:
        return result, src

    # --- Local fallback ---
    role_label  = ROLE_LABELS.get(emp.employee_role, emp.employee_role or 'employee')
    total_tasks = emp_tasks.count()
    done_tasks  = emp_tasks.filter(status='completed').count()
    inprog      = emp_tasks.filter(status='in_progress').count()
    pending     = emp_tasks.filter(status='pending').count()
    proj_count  = emp_projects.count()

    today   = date.today()
    overdue = [t for t in emp_tasks if t.deadline < today and t.status != 'completed']
    rate    = int((done_tasks / total_tasks) * 100) if total_tasks else 0

    if total_tasks == 0:
        rating = "Insufficient data"
        rating_note = "No tasks have been assigned to this employee yet."
    elif rate >= 80:
        rating = "Excellent"
        rating_note = f"{emp.username} has demonstrated excellent task completion with {rate}% of assigned tasks completed."
    elif rate >= 60:
        rating = "Good"
        rating_note = f"{emp.username} shows good progress with a {rate}% task completion rate."
    elif rate >= 40:
        rating = "Moderate"
        rating_note = f"{emp.username} has a moderate completion rate of {rate}%."
    else:
        rating = "Needs Improvement"
        rating_note = f"With a completion rate of {rate}%, {emp.username} may need additional support."

    if proj_count > 0:
        proj_titles = ', '.join([p.title for p in emp_projects])
        p1 = (
            f"{emp.username} ({role_label}) is currently assigned to {proj_count} project(s): "
            f"{proj_titles}. Across these engagements, {total_tasks} task(s) have been allocated. "
            f"Of these, {done_tasks} are completed, {inprog} are in progress, and {pending} remain pending."
        )
    else:
        p1 = (
            f"{emp.username} ({role_label}) has {total_tasks} task(s) assigned with no active "
            f"project allocation. Of these, {done_tasks} are completed, {inprog} are in progress, "
            f"and {pending} are pending."
        )

    p2 = f"Performance Assessment: {rating}. {rating_note}"
    if overdue:
        overdue_titles = ', '.join([t.title for t in overdue])
        p2 += (
            f" However, {len(overdue)} task(s) are past their deadline: {overdue_titles}. "
            f"It is recommended to review these items with the employee promptly."
        )
    else:
        p2 += " All current tasks are within their scheduled deadlines."

    if rate >= 80:
        rec = (f"{emp.username} is a high-performing team member. Consider assigning them to more "
               f"complex or leadership tasks.")
    elif rate >= 50:
        rec = (f"{emp.username} is performing adequately. Regular check-ins may help accelerate deliverables.")
    else:
        rec = (f"It is advisable to schedule a one-on-one review with {emp.username} to identify "
               f"blockers and provide necessary support.")

    return f"{p1}\n\n{p2}\n\n{rec}", 'local'


# ---------- Automatic Project Status Update ----------
def update_project_status():
    """Auto-complete projects whose deadline has passed, only if not manually reopened."""
    projects = Project.objects.filter(status='active', manually_reopened=False)
    for project in projects:
        if project.end_date < date.today():
            project.status = 'completed'
            project.save()
            for member in project.team_members.all():
                # Only free if not in another active project
                still_occupied = member.projects_assigned.filter(status='active').exists()
                if not still_occupied:
                    member.availability = 'free'
                    member.save()



# ---------- Calendar Helpers ----------
def build_calendar_weeks(year, month):
    """Return list of week-lists; each entry is (day_number, date_obj) or None for padding."""
    cal = calendar.Calendar(firstweekday=6)  # Sunday first
    month_days = cal.monthdayscalendar(year, month)
    weeks = []
    for week in month_days:
        row = []
        for d in week:
            if d == 0:
                row.append(None)
            else:
                row.append(date(year, month, d))
        weeks.append(row)
    return weeks


# ---------- Role Checks ----------
def is_admin(user):
    return user.is_authenticated and user.role == 'admin'


def is_project_manager(user):
    return user.is_authenticated and user.role == 'project_manager'


def is_employee(user):
    return user.is_authenticated and user.role == 'employee'


# ---------- Home & Auth ----------
def home(request):
    return render(request, 'home.html')


def login_view(request):

    if request.method == 'POST':

        username = request.POST['username']
        password = request.POST['password']

        user = authenticate(request, username=username, password=password)

        if user:

            # Block unapproved PM / Employee accounts
            if not user.is_approved and user.role in ('project_manager', 'employee'):
                messages.error(
                    request,
                    'Admin has not approved your entry. Please try again after some time.'
                )
                return render(request, 'home.html')

            login(request, user)

            if user.role == 'admin':
                return redirect('admin_dashboard')

            elif user.role == 'project_manager':
                return redirect('pm_dashboard')

            else:
                return redirect('employee_dashboard')

        else:
            messages.error(request, 'Invalid credentials')

    return render(request, 'home.html')


def logout_view(request):
    logout(request)
    return redirect('home')


def register(request):

    if request.method == 'POST':

        form = CustomUserCreationForm(request.POST)

        if form.is_valid():

            user = form.save(commit=False)

            if user.role == 'admin':
                # Admin accounts are auto-approved
                user.is_approved = True
                user.save()
                login(request, user)
                return redirect('admin_dashboard')
            else:
                # PM / Employee: save but require admin approval
                user.is_approved = False
                user.save()
                return redirect('/register/?registered=1')

    else:
        form = CustomUserCreationForm()

    return render(request, 'registration/register.html', {'form': form})


# ---------- Chat Room ----------
@login_required
def chat_room(request, project_id):

    project = get_object_or_404(Project, id=project_id)

    if request.user.role == 'project_manager' and project.created_by == request.user:

        chat_messages = ChatMessage.objects.filter(project=project).order_by('timestamp')

        return render(request, 'pm/chat_room.html', {
            'project': project,
            'messages': chat_messages
        })

    if request.user.role == 'employee' and request.user in project.team_members.all():

        chat_messages = ChatMessage.objects.filter(project=project).order_by('timestamp')

        return render(request, 'pm/chat_room.html', {
            'project': project,
            'messages': chat_messages
        })

    return HttpResponseForbidden("You are not allowed to access this chat room.")


# ---------- Admin ----------
@login_required
@user_passes_test(is_admin)
def admin_dashboard(request):

    update_project_status()

    pending_users = User.objects.filter(
        is_approved=False,
        role__in=['project_manager', 'employee']
    ).order_by('date_joined')

    return render(request, 'admin/admin_dashboard.html', {
        'pending_users': pending_users,
        'total_pms': User.objects.filter(role='project_manager', is_approved=True).count(),
        'total_employees': User.objects.filter(role='employee', is_approved=True).count(),
    })



@login_required
@user_passes_test(is_admin)
def user_management(request):

    users = User.objects.all()

    return render(request, 'admin/user_management.html', {'users': users})


@login_required
@user_passes_test(is_admin)
def add_user(request):

    if request.method == 'POST':

        form = CustomUserCreationForm(request.POST)

        if form.is_valid():
            user = form.save(commit=False)
            user.is_approved = True  # Users added directly by admin are auto-approved
            user.save()
            messages.success(request, 'User added successfully')
            return redirect('user_management')

    else:
        form = CustomUserCreationForm()

    return render(request, 'admin/add_user.html', {'form': form})


@login_required
@user_passes_test(is_admin)
def approve_user(request, user_id):
    if request.method == 'POST':
        user = get_object_or_404(User, pk=user_id)
        user.is_approved = True
        user.save()
        messages.success(request, f'{user.username} has been approved.')
    return redirect('admin_dashboard')


@login_required
@user_passes_test(is_admin)
def deny_user(request, user_id):
    if request.method == 'POST':
        user = get_object_or_404(User, pk=user_id)
        username = user.username
        user.delete()
        messages.success(request, f'{username}\'s registration has been denied and removed.')
    return redirect('admin_dashboard')


@login_required
@user_passes_test(is_admin)
def edit_user(request, user_id):

    user = get_object_or_404(User, pk=user_id)

    if request.method == 'POST':

        form = CustomUserChangeForm(request.POST, instance=user)

        if form.is_valid():
            form.save()
            messages.success(request, 'User updated successfully')
            return redirect('user_management')

    else:
        form = CustomUserChangeForm(instance=user)

    return render(request, 'admin/edit_user.html', {'form': form})


@login_required
@user_passes_test(is_admin)
def delete_user(request, user_id):

    user = get_object_or_404(User, pk=user_id)

    if user == request.user:
        messages.error(request, "You cannot delete yourself.")
        return redirect('user_management')

    if request.method == 'POST':
        user.delete()
        messages.success(request, 'User deleted successfully')
        return redirect('user_management')

    return render(request, 'admin/delete_user.html', {'user': user})


# ---------- Project Manager Dashboard ----------
@login_required
@user_passes_test(is_project_manager)
def pm_dashboard(request):

    update_project_status()

    projects = Project.objects.filter(created_by=request.user).order_by('-start_date')
    tasks = Task.objects.filter(project__created_by=request.user)

    context = {
        'projects': projects,
        'total_projects': projects.count(),
        'completed_projects': projects.filter(status='completed').count(),
        'in_progress_projects': projects.filter(status='active').count(),
        'pending_projects': 0, # Placeholder if needed, currently projects only active/completed
        'total_tasks': tasks.count(),
        'total_sprints': Sprint.objects.filter(project__created_by=request.user).count(),
        'active_sprints': Sprint.objects.filter(project__created_by=request.user, status='active').count(),
    }

    return render(request, 'pm/pm_dashboard.html', context)
def update_task_status(request, task_id):
    if request.method == 'POST':
        try:
            is_ajax = request.content_type == 'application/json'
            if is_ajax:
                data = json.loads(request.body)
                new_status = data.get('status')
            else:
                new_status = request.POST.get('status')
                
            task = get_object_or_404(Task, id=task_id)

            # Security: check if user is PM or assigned
            is_pm = task.project.created_by == request.user
            is_emp = task.project.team_members.filter(id=request.user.id).exists()
            if not (is_pm or is_emp):
                if is_ajax: return JsonResponse({'status': 'error', 'message': 'Permission denied'})
                else:
                    messages.error(request, 'Permission denied')
                    return redirect(request.META.get('HTTP_REFERER', '/'))

            if new_status in dict(Task.STATUS_CHOICES).keys():
                # Kanban & Scrumban specific: WIP limit for "in_progress"
                if task.project.methodology in ['kanban', 'scrumban'] and new_status == 'in_progress' and task.status != 'in_progress':
                    if is_emp and not is_pm:
                        # Employee WIP limit check
                        current_in_progress = Task.objects.filter(project=task.project, assigned_to=request.user, status='in_progress').count()
                        if current_in_progress >= 3:
                            msg = 'WIP Limit Reached: You can only have 3 tasks In Progress at a time.'
                            if is_ajax: return JsonResponse({'status': 'error', 'message': msg})
                            else:
                                messages.error(request, msg)
                                return redirect(request.META.get('HTTP_REFERER', '/'))
                    elif task.project.methodology == 'kanban':
                        # Project-level WIP limit check for PM in Kanban
                        current_in_progress = Task.objects.filter(project=task.project, status='in_progress').count()
                        if current_in_progress >= 3:
                            msg = 'WIP Limit Reached: Maximum 3 tasks allowed in In Progress'
                            if is_ajax: return JsonResponse({'status': 'error', 'message': msg})
                            else:
                                messages.error(request, msg)
                                return redirect(request.META.get('HTTP_REFERER', '/'))
                
                # Assign if picked up by employee
                if task.status == 'todo' and new_status == 'in_progress' and is_emp:
                    if task.assigned_to and task.assigned_to != request.user and not is_pm:
                        msg = 'Task is already locked by another employee.'
                        if is_ajax: return JsonResponse({'status': 'error', 'message': msg})
                        else:
                            messages.error(request, msg)
                            return redirect(request.META.get('HTTP_REFERER', '/'))
                    task.assigned_to = request.user
                    
                task.status = new_status
                task.save()
                if is_ajax:
                    return JsonResponse({'status': 'success'})
                else:
                    messages.success(request, f'Task status updated to {task.get_status_display()}')
                    return redirect(request.META.get('HTTP_REFERER', '/'))
            else:
                if is_ajax: return JsonResponse({'status': 'error', 'message': 'Invalid status'})
                else:
                    messages.error(request, 'Invalid status')
                    return redirect(request.META.get('HTTP_REFERER', '/'))
        except Exception as e:
            is_ajax = request.content_type == 'application/json'
            if is_ajax: return JsonResponse({'status': 'error', 'message': str(e)})
            else:
                messages.error(request, str(e))
                return redirect(request.META.get('HTTP_REFERER', '/'))
            
    return JsonResponse({'status': 'error', 'message': 'Invalid request'})


# ---------- Scrum Dashboard ----------
@login_required
@user_passes_test(is_project_manager)
def scrum_dashboard(request, project_id=None):
    update_project_status()
    from django.db.models import Q
    all_projects = Project.objects.filter(
        created_by=request.user,
        status='active',
        methodology='scrum'
    )
    
    if not all_projects.exists():
        return render(request, 'pm/scrum_dashboard.html', {
            'projects': all_projects, 
            'total_projects': 0,
            'backlog_stories': [],
            'sprint_stories': [],
            'inprogress_stories': [],
            'done_stories': [],
            'all_sprints': [],
            'pending_count': 0,
            'inprogress_count': 0,
            'completed_count': 0,
            'average_velocity': 0,
            'sprint_labels': "[]",
            'sprint_data': "[]",
            'current_methodology': 'scrum',
        })
        
    if project_id:
        selected_project = get_object_or_404(all_projects, id=project_id)
    else:
        # Default to first project if none selected
        selected_project = all_projects.first()
        
    all_stories = UserStory.objects.filter(project=selected_project)
    active_sprint = Sprint.objects.filter(project=selected_project, status='active').first()
    all_sprints = Sprint.objects.filter(project=selected_project).order_by('-start_date')
    
    # --- Sprint Stats Calculation ---
    sprint_labels = []
    sprint_data = []
    total_velocity = 0
    completed_sprints = all_sprints.filter(status='completed')
    
    recent_sprints = list(all_sprints.order_by('start_date'))
    # Limit to last 6 sprints for chart natively
    recent_sprints = recent_sprints[-6:] if len(recent_sprints) > 6 else recent_sprints
    
    for sp in recent_sprints:
        sprint_labels.append(sp.name)
        pts = sum(story.story_points for story in sp.user_stories.filter(status='done'))
        sprint_data.append(pts)
        
    for sp in completed_sprints:
        total_velocity += sum(story.story_points for story in sp.user_stories.filter(status='done'))
        
    avg_velocity = int(total_velocity / completed_sprints.count()) if completed_sprints.exists() else 0

    context = {
        'projects': all_projects,
        'total_projects': all_projects.count(),
        'selected_project': selected_project,
        'active_sprint': active_sprint,
        'all_sprints': all_sprints,
        'backlog_stories': all_stories.filter(status='backlog'),
        'sprint_stories': all_stories.filter(status='in_sprint'),
        'inprogress_stories': all_stories.filter(status='in_progress'),
        'done_stories': all_stories.filter(status='done'),
        'pending_count': all_stories.filter(status='backlog').count(),
        'inprogress_count': all_stories.filter(status='in_progress').count(),
        'completed_count': all_stories.filter(status='done').count(),
        'average_velocity': avg_velocity,
        'sprint_labels': json.dumps(sprint_labels),
        'sprint_data': json.dumps(sprint_data),
        'current_methodology': 'scrum',
    }
    return render(request, 'pm/scrum_dashboard.html', context)


@login_required
@user_passes_test(is_project_manager)
def add_backlog(request):
    if request.method == 'POST':
        form = UserStoryForm(request.POST)
        # Show all active projects
        form.fields['project'].queryset = Project.objects.filter(
            created_by=request.user,
            status='active'
        )
        if form.is_valid():
            story = form.save(commit=False)
            story.created_by = request.user
            story.status = 'backlog'
            story.save()
            
            project = story.project
            if project.methodology == 'none':
                project.methodology = 'scrum'
                project.save()
                
            messages.success(request, 'Backlog item added successfully.')
            return redirect(f'/scrum-dashboard/{story.project.id}/')
        else:
            messages.error(request, 'Error adding backlog item.')
    return redirect('scrum_dashboard')


@login_required
@user_passes_test(is_project_manager)
def create_sprint(request):
    if request.method == 'POST':
        project_id = request.POST.get('project')
        project = get_object_or_404(Project, id=project_id, created_by=request.user)
        
        # Check if project already has an active sprint
        if Sprint.objects.filter(project=project, status='active').exists():
            messages.error(request, f'Project "{project.title}" already has an active sprint. Complete it first.')
            return redirect(f'/scrum-dashboard/{project.id}/')

        form = SprintForm(request.POST, project_id=project_id)
        form.fields['project'].queryset = Project.objects.filter(created_by=request.user).exclude(status='completed')
        if form.is_valid():
            sprint = form.save(commit=False)
            sprint.created_by = request.user
            sprint.status = 'active'
            sprint.save()
            form.save_m2m() # Save selected user stories
            
            project = sprint.project
            if project.methodology == 'none':
                project.methodology = 'scrum'
                project.save()
            
            # Move selected stories to "in_sprint"
            for story in sprint.user_stories.all():
                story.status = 'in_sprint'
                story.save()
                
            messages.success(request, f'Sprint "{sprint.name}" started successfully.')
            return redirect(f'/scrum-dashboard/{project.id}/')
        else:
            messages.error(request, 'Error creating sprint.')
    return redirect('scrum_dashboard')


@login_required
@user_passes_test(is_project_manager)
def complete_sprint(request, sprint_id):
    sprint = get_object_or_404(Sprint, id=sprint_id, created_by=request.user)
    if request.method == 'POST':
        sprint.status = 'completed'
        sprint.save()
        
        # Move any unfinished stories back to backlog
        unfinished_stories = sprint.user_stories.exclude(status='done')
        for story in unfinished_stories:
            story.status = 'backlog'
            story.save()
            
        messages.success(request, f'Sprint "{sprint.name}" completed.')
        return redirect(f'/scrum-dashboard/{sprint.project.id}/')
    return redirect('scrum_dashboard')


# ---------- Kanban Dashboard ----------
@login_required
@user_passes_test(is_project_manager)
def kanban_dashboard(request, project_id=None):
    update_project_status()
    base_projects = Project.objects.filter(
        created_by=request.user,
        status='active',
        methodology='kanban'
    )
    
    if project_id:
        projects = base_projects.filter(id=project_id)
        all_tasks = Task.objects.filter(project_id=project_id, project__created_by=request.user)
        selected_project = projects.first()
    else:
        projects = base_projects
        all_tasks = Task.objects.filter(
            project__created_by=request.user,
            project__status='active'
        )
        selected_project = projects.first() if projects.exists() else None

    done_tasks = all_tasks.filter(status='completed')
    
    # --- Kanban Metrics ---
    throughput_labels = []
    throughput_data = []
    today = date.today()
    for i in range(6, -1, -1):
        day = today - timedelta(days=i)
        throughput_labels.append(day.strftime('%a'))
        throughput_data.append(0)
        
    total_cycle_time = 0
    valid_tasks = 0
    for task in done_tasks:
        if task.updated_at and task.created_at:
            delta = (task.updated_at.date() - task.created_at.date()).days
            total_cycle_time += max(0, delta)
            valid_tasks += 1
            day_diff = (today - task.updated_at.date()).days
            if 0 <= day_diff <= 6:
                idx = 6 - day_diff
                throughput_data[idx] += 1
                
    avg_cycle_time = total_cycle_time / valid_tasks if valid_tasks > 0 else 0
    total_count = all_tasks.count()
    pct_todo = int((all_tasks.filter(status='todo').count() / total_count) * 100) if total_count else 0
    pct_inprog = int((all_tasks.filter(status='in_progress').count() / total_count) * 100) if total_count else 0
    pct_review = int((all_tasks.filter(status='review').count() / total_count) * 100) if total_count else 0
    pct_done = int((done_tasks.count() / total_count) * 100) if total_count else 0

    context = {
        'projects': projects,
        'selected_project': selected_project,
        'total_projects': projects.count(),
        'todo_tasks': all_tasks.filter(status='todo'),
        'inprogress_tasks': all_tasks.filter(status='in_progress'),
        'review_tasks': all_tasks.filter(status='review'),
        'done_tasks': done_tasks,
        'completed_count': done_tasks.count(),
        'inprogress_count': all_tasks.filter(status='in_progress').count(),
        'todo_count': all_tasks.filter(status='todo').count(),
        'pending_count': all_tasks.filter(status='todo').count(),
        'avg_cycle_time': avg_cycle_time,
        'throughput_labels': json.dumps(throughput_labels),
        'throughput_data': json.dumps(throughput_data),
        'pct_todo': pct_todo,
        'pct_inprog': pct_inprog,
        'pct_review': pct_review,
        'pct_done': pct_done,
        'current_methodology': 'kanban',
    }
    return render(request, 'pm/kanban_dashboard.html', context)


@login_required
@user_passes_test(is_project_manager)
def add_kanban_task(request):
    if request.method == 'POST':
        project_id = request.POST.get('project')
        title = request.POST.get('title')
        description = request.POST.get('description')
        if project_id and title:
            # Allow any active project
            project = get_object_or_404(
                Project,
                id=project_id,
                created_by=request.user,
                status='active'
            )
            
            if project.methodology == 'none':
                project.methodology = 'kanban'
                project.save()
                
            Task.objects.create(
                title=title,
                description=description,
                project=project,
                created_by=request.user,
                status='todo',
                deadline=date.today() + timedelta(days=7) # default deadline 7 days
            )
            messages.success(request, 'Task added to Kanban To Do.')
            return redirect(f'/kanban-dashboard/{project_id}/')
    return redirect('kanban_dashboard')


@login_required
def employee_kanban(request):
    update_project_status()
    # Get Kanban projects the employee is assigned to
    projects = request.user.projects_assigned.filter(methodology='kanban', status='active')
    project_id = request.GET.get('project')
    if project_id:
        selected_project = projects.filter(id=project_id).first()
    else:
        selected_project = projects.first()

    todo_tasks = []
    inprogress_tasks = []
    review_tasks = []
    done_tasks = []

    if selected_project:
        todo_tasks = Task.objects.filter(project=selected_project, status='todo')
        inprogress_tasks = Task.objects.filter(project=selected_project, status='in_progress')
        review_tasks = Task.objects.filter(project=selected_project, status='review')
        done_tasks = Task.objects.filter(project=selected_project, status='completed')

    context = {
        'projects': projects,
        'selected_project': selected_project,
        'todo_tasks': todo_tasks,
        'inprogress_tasks': inprogress_tasks,
        'review_tasks': review_tasks,
        'done_tasks': done_tasks,
    }
    return render(request, 'employee/employee_kanban.html', context)


    return redirect(request.META.get('HTTP_REFERER', '/'))


# ---------- Scrumban Dashboard ----------
@login_required
@user_passes_test(is_project_manager)
def scrumban_dashboard(request, project_id=None):
    update_project_status()
    base_projects = Project.objects.filter(
        created_by=request.user,
        status='active',
        methodology='scrumban'
    )
    
    if project_id:
        projects = base_projects.filter(id=project_id)
        all_tasks = Task.objects.filter(project_id=project_id, project__created_by=request.user)
        selected_project = projects.first()
    else:
        projects = base_projects
        all_tasks = Task.objects.filter(
            project__created_by=request.user,
            project__status='active'
        )
        selected_project = projects.first()
        if selected_project:
            all_tasks = all_tasks.filter(project=selected_project)
            
    from django.db.models import Case, When, Value, IntegerField
    
    # Sort backlogs internally mapping string to integer
    backlogs = all_tasks.filter(status='backlog').annotate(
        priority_value=Case(
            When(priority='high', then=Value(1)),
            When(priority='medium', then=Value(2)),
            When(priority='low', then=Value(3)),
            output_field=IntegerField(),
        )
    ).order_by('priority_value', '-created_at')

    done_tasks = all_tasks.filter(status='completed')
    
    # --- Scrumban Metrics ---
    total_lead_time = 0
    valid_tasks = 0
    scrumban_weeks = ["Week -3", "Week -2", "Week -1", "This Week"]
    scrumban_lead_times = [0, 0, 0, 0]
    scrumban_delivered = [0, 0, 0, 0]
    lead_time_sums = [0, 0, 0, 0]
    today = date.today()
    
    for task in done_tasks:
        if task.updated_at and task.created_at:
            delta = (task.updated_at.date() - task.created_at.date()).days
            total_lead_time += max(0, delta)
            valid_tasks += 1
            
            day_diff = (today - task.updated_at.date()).days
            week_idx = day_diff // 7
            if 0 <= week_idx <= 3:
                idx = 3 - week_idx
                scrumban_delivered[idx] += 1
                lead_time_sums[idx] += max(0, delta)
                
    avg_lead_time = total_lead_time / valid_tasks if valid_tasks > 0 else 0
    for i in range(4):
        if scrumban_delivered[i] > 0:
            scrumban_lead_times[i] = round(lead_time_sums[i] / scrumban_delivered[i], 1)
            
    total_count = all_tasks.count()
    pct_backlog = int((backlogs.count() / total_count) * 100) if total_count else 0
    pct_todo = int((all_tasks.filter(status='todo').count() / total_count) * 100) if total_count else 0
    pct_inprog = int((all_tasks.filter(status='in_progress').count() / total_count) * 100) if total_count else 0
    pct_done = int((done_tasks.count() / total_count) * 100) if total_count else 0

    context = {
        'projects': projects,
        'selected_project': selected_project,
        'total_projects': projects.count(),
        'backlog_tasks': backlogs,
        'todo_tasks': all_tasks.filter(status='todo'),
        'inprogress_tasks': all_tasks.filter(status='in_progress'),
        'review_tasks': all_tasks.filter(status='review'),
        'done_tasks': done_tasks,
        'backlog_count': backlogs.count(),
        'todo_count': all_tasks.filter(status='todo').count(),
        'inprogress_count': all_tasks.filter(status='in_progress').count(),
        'review_count': all_tasks.filter(status='review').count(),
        'done_count': done_tasks.count(),
        'pending_count': backlogs.count(),
        'avg_lead_time': avg_lead_time,
        'scrumban_weeks': json.dumps(scrumban_weeks),
        'scrumban_lead_times': json.dumps(scrumban_lead_times),
        'scrumban_delivered': json.dumps(scrumban_delivered),
        'pct_backlog': pct_backlog,
        'pct_todo': pct_todo,
        'pct_inprog': pct_inprog,
        'pct_done': pct_done,
        'current_methodology': 'scrumban',
    }
    
    form = ScrumbanBacklogForm(initial={'project': selected_project} if selected_project else {})
    # Show all active projects
    form.fields['project'].queryset = Project.objects.filter(
        created_by=request.user,
        status='active'
    )
    context['form'] = form
    return render(request, 'pm/scrumban_dashboard.html', context)


@login_required
@user_passes_test(is_project_manager)
def add_scrumban_backlog(request):
    if request.method == 'POST':
        form = ScrumbanBacklogForm(request.POST)
        # Show all active projects
        form.fields['project'].queryset = Project.objects.filter(
            created_by=request.user,
            status='active'
        )
        if form.is_valid():
            task = form.save(commit=False)
            task.created_by = request.user
            task.status = 'backlog'
            task.deadline = date.today() + timedelta(days=30)  # Default deadline for backlog items
            task.save()
            messages.success(request, 'Backlog added successfully!')
            project_id = task.project.id
            return redirect(f'/scrumban-dashboard/{project_id}/')
        else:
            messages.error(request, 'Please correct the errors inside the form.')
    return redirect('scrumban_dashboard')


@login_required
@user_passes_test(is_project_manager)
def create_todo_list(request):
    if request.method == 'POST':
        task_ids = request.POST.getlist('task_ids')
        if not task_ids:
            messages.warning(request, 'No tasks selected to move to To Do.')
            return redirect('scrumban_dashboard')
            
        tasks = Task.objects.filter(id__in=task_ids, project__created_by=request.user, status='backlog')
        project_id = tasks.first().project.id if tasks.exists() else None
        
        # Ensure they are assigned (optional based on Scrumban logic, maybe assign to whole team)
        # Update status to todo
        tasks.update(status='todo')
        messages.success(request, f'Successfully moved {len(task_ids)} backlogs to To Do.')
        if project_id:
            return redirect(f'/scrumban-dashboard/{project_id}/')
    return redirect('scrumban_dashboard')


# ---------- Project Manager Functions ----------
@login_required
@user_passes_test(is_project_manager)
def create_project(request, methodology=None):
    # methodology can come from the URL segment (e.g. /scrum-dashboard/create-project/)
    # or from a GET param
    if not methodology:
        methodology = request.GET.get('methodology', 'none')

    if request.method == 'POST':
        form = ProjectForm(request.POST)
        methodology = request.POST.get('methodology', methodology)

        if form.is_valid():
            project = form.save(commit=False)
            project.created_by = request.user
            if methodology in ('scrum', 'kanban', 'scrumban'):
                project.methodology = methodology
            else:
                project.methodology = 'none'
            project.save()

            messages.success(request, 'Project created successfully')
            # Redirect back to the originating methodology dashboard
            if methodology in ('scrum', 'kanban', 'scrumban'):
                return redirect(f'/{methodology}-dashboard/')
            return redirect('view_projects')

    else:
        form = ProjectForm()

    return render(request, 'pm/create_project.html', {'form': form, 'methodology': methodology, 'current_methodology': methodology})


@login_required
@user_passes_test(is_project_manager)
def view_projects(request, methodology=None):

    update_project_status()
    methodology = methodology or request.GET.get('methodology')

    if methodology:
        projects = Project.objects.filter(created_by=request.user, methodology=methodology).order_by('status', '-start_date')
    else:
        projects = Project.objects.filter(created_by=request.user).order_by('status', '-start_date')

    return render(request, 'pm/view_projects.html', {
        'projects': projects,
        'current_methodology': methodology
    })


@login_required
@user_passes_test(is_project_manager)
def edit_project(request, pk):

    project = get_object_or_404(Project, pk=pk, created_by=request.user)
    methodology = request.GET.get('methodology') or project.methodology

    if request.method == 'POST':

        form = ProjectForm(request.POST, instance=project)

        if form.is_valid():
            form.save()
            messages.success(request, 'Project updated')
            methodology = request.POST.get('methodology', methodology)
            if methodology in ('scrum', 'kanban', 'scrumban'):
                return redirect(f'/{methodology}-dashboard/')
            return redirect('view_projects')

    else:
        form = ProjectForm(instance=project)

    return render(request, 'pm/edit_project.html', {'form': form, 'methodology': methodology, 'current_methodology': methodology})


@login_required
@user_passes_test(is_project_manager)
def team_list(request, methodology=None):

    employees = User.objects.filter(role='employee')

    return render(request, 'pm/team_list.html', {'employees': employees, 'current_methodology': methodology})


@login_required
@user_passes_test(is_project_manager)
def add_team_member(request):

    if request.method == 'POST':

        form = CustomUserCreationForm(request.POST)

        if form.is_valid():

            user = form.save(commit=False)
            user.role = 'employee'
            user.save()

            messages.success(request, 'Employee added successfully')
            return redirect('team_list')

    else:
        form = CustomUserCreationForm()

    return render(request, 'pm/add_team_member.html', {'form': form})


@login_required
@user_passes_test(is_project_manager)
def remove_member(request, user_id):

    employee = get_object_or_404(User, pk=user_id, role='employee')

    if request.method == 'POST':

        employee.delete()
        messages.success(request, 'Employee removed successfully')
        return redirect('team_list')

    return render(request, 'pm/remove_member.html', {'employee': employee})


# ---------- Assign Team ----------
@login_required
@user_passes_test(is_project_manager)
def assign_team_to_project(request, methodology=None):

    update_project_status()

    projects = Project.objects.filter(created_by=request.user)
    selected_project_id = request.GET.get('project')
    project_team_ids = []

    eligible_employees = User.objects.filter(role='employee', availability__in=['free', 'occupied'])
    if selected_project_id:
        try:
            selected_project = Project.objects.get(pk=selected_project_id, created_by=request.user)
            project_team_ids = list(selected_project.team_members.values_list('id', flat=True))
            employees = (eligible_employees | selected_project.team_members.all()).distinct()
        except Project.DoesNotExist:
            employees = eligible_employees
    else:
        employees = eligible_employees

    if request.method == 'POST':

        project_id = request.POST.get('project')
        employee_ids = request.POST.getlist('employees')

        project = get_object_or_404(Project, pk=project_id, created_by=request.user)

        # Free previously assigned members who are no longer in the project
        old_members = set(project.team_members.values_list('id', flat=True))
        new_members = set(int(eid) for eid in employee_ids)
        removed_ids = old_members - new_members
        for emp_id in removed_ids:
            try:
                emp = User.objects.get(id=emp_id)
                # Only free if not in another active project
                still_occupied = emp.projects_assigned.filter(status='active').exclude(pk=project.pk).exists()
                if not still_occupied:
                    emp.availability = 'free'
                    emp.save()
            except User.DoesNotExist:
                pass

        project.team_members.set(employee_ids)

        for emp_id in employee_ids:
            emp = User.objects.get(id=emp_id)
            if emp.availability == 'free':
                emp.availability = 'occupied'
                emp.save()

        messages.success(request, 'Team assigned successfully')

        return redirect('pm_dashboard')

    return render(request, 'pm/assign_team_to_project.html', {
        'projects': projects,
        'employees': employees,
        'selected_project_id': selected_project_id,
        'project_team_ids': project_team_ids,
        'current_methodology': methodology
    })


@login_required
@user_passes_test(is_project_manager)
def change_team(request):
    return redirect('assign_team_to_project')


@login_required
@user_passes_test(is_project_manager)
def create_task(request, methodology=None):

    project_id = request.GET.get('project') or request.POST.get('project')

    if request.method == 'POST':

        form = TaskForm(request.POST, project_id=project_id)
        next_url = request.POST.get('next') or request.GET.get('next') or ''
        # Show all active projects
        form.fields['project'].queryset = Project.objects.filter(created_by=request.user).exclude(status='completed')

        if form.is_valid():

            task = form.save(commit=False)
            task.created_by = request.user
            task.save()

            # Mark assigned employee as 'working'
            if task.assigned_to:
                emp = task.assigned_to
                emp.availability = 'working'
                emp.save()

            messages.success(request, 'Task created')

            next_url = request.POST.get('next') or request.GET.get('next')
            if next_url:
                return redirect(next_url)
                
            project = task.project
            
            next_url = request.POST.get('next') or request.GET.get('next') or ''
            if project.methodology == 'none':
                if methodology == 'scrum' or 'scrum' in next_url: project.methodology = 'scrum'
                elif methodology == 'kanban' or 'kanban' in next_url: project.methodology = 'kanban'
                elif methodology == 'scrumban' or 'scrumban' in next_url: project.methodology = 'scrumban'
                if project.methodology != 'none': project.save()
                
            if project.methodology == 'scrum':
                return redirect(f'/scrum-dashboard/{project.id}/')
            elif project.methodology == 'kanban':
                return redirect(f'/kanban-dashboard/{project.id}/')
            elif project.methodology == 'scrumban':
                return redirect(f'/scrumban-dashboard/{project.id}/')

            return redirect('task_list')

    else:

        form = TaskForm(project_id=project_id)
        next_url = request.GET.get('next') or request.POST.get('next') or ''
        # Show all active projects
        form.fields['project'].queryset = Project.objects.filter(created_by=request.user).exclude(status='completed')

    return render(request, 'pm/create_task.html', {'form': form, 'selected_project_id': project_id, 'current_methodology': methodology})


@login_required
@user_passes_test(is_project_manager)
def task_list(request, methodology=None):

    project_id = request.GET.get('project')
    tasks = Task.objects.filter(project__created_by=request.user)

    if project_id:
        tasks = tasks.filter(project__id=project_id)

    return render(request, 'pm/task_list.html', {'tasks': tasks, 'selected_project_id': project_id, 'current_methodology': methodology})


@login_required
@user_passes_test(is_project_manager)
def get_project_members(request, project_id):
    try:
        project = Project.objects.get(pk=project_id, created_by=request.user)
        members = project.team_members.filter(role='employee', availability='occupied')
        data = [{'id': m.id, 'username': f"{m.username} | Role: {m.get_employee_role_display()} | Status: {m.availability}"} for m in members]
        return JsonResponse({'members': data})
    except Project.DoesNotExist:
        return JsonResponse({'members': []})


# ---------- Employee ----------
@login_required
@user_passes_test(is_employee)
def employee_dashboard(request):

    update_project_status()

    tasks = Task.objects.filter(assigned_to=request.user)
    projects = request.user.projects_assigned.filter(status="active")

    # Get active sprints for these projects
    active_sprints = Sprint.objects.filter(project__in=projects, status='active')
    kanban_projects = projects.filter(methodology='kanban')
    scrumban_projects = projects.filter(methodology='scrumban')

    # Get upcoming meetings for this employee
    from django.utils import timezone
    now = timezone.now()
    my_meetings = Meeting.objects.filter(
        notified_members=request.user
    ).order_by('scheduled_at')

    context = {
        'tasks': tasks,
        'projects': projects,
        'active_sprints': active_sprints,
        'kanban_projects': kanban_projects,
        'scrumban_projects': scrumban_projects,
        'total_tasks': tasks.count(),
        'completed_count': tasks.filter(status='completed').count(),
        'in_progress_count': tasks.filter(status='in_progress').count(),
        'todo_count': tasks.filter(status='todo').count(),
        'my_meetings': my_meetings,
        'upcoming_meetings': my_meetings.filter(scheduled_at__gte=now)[:5],
    }
    return render(request, 'employee/employee_dashboard.html', context)


@login_required
@user_passes_test(is_employee)
def employee_scrumban(request):
    project_id = request.GET.get('project')
    if project_id:
        projects = request.user.projects_assigned.filter(id=project_id, methodology='scrumban')
        all_tasks = Task.objects.filter(
            Q(project_id=project_id) & 
            Q(project__methodology='scrumban') & 
            (Q(assigned_to=request.user) | Q(assigned_to__isnull=True, status='todo'))
        )
        selected_project = projects.first()
    else:
        projects = request.user.projects_assigned.filter(methodology='scrumban')
        selected_project = projects.first()
        if selected_project:
            all_tasks = Task.objects.filter(
                Q(project=selected_project) & 
                (Q(assigned_to=request.user) | Q(assigned_to__isnull=True, status='todo'))
            )
        else:
            all_tasks = Task.objects.none()
            
    todo_tasks = all_tasks.filter(status='todo')
    inprogress_tasks = all_tasks.filter(status='in_progress')
    review_tasks = all_tasks.filter(status='review')
    done_tasks = all_tasks.filter(status='completed')
    
    context = {
        'projects': projects,
        'selected_project': selected_project,
        'todo_tasks': todo_tasks,
        'inprogress_tasks': inprogress_tasks,
        'review_tasks': review_tasks,
        'done_tasks': done_tasks,
    }
    return render(request, 'employee/employee_scrumban.html', context)

# ---------- Employee Sprint Views ----------
@login_required
@user_passes_test(is_employee)
def employee_sprints(request):
    projects = request.user.projects_assigned.filter(status='active', methodology='scrum')
    active_sprints = Sprint.objects.filter(project__in=projects, status='active').order_by('-start_date')
    
    return render(request, 'employee/employee_sprints.html', {
        'active_sprints': active_sprints,
    })
@login_required
@user_passes_test(is_employee)
def employee_pick_sprint_story(request, story_id):
    story = get_object_or_404(UserStory, id=story_id)
    # Check if the employee is part of the story's project
    if not request.user.projects_assigned.filter(id=story.project.id).exists():
        return HttpResponseForbidden("You don't have access to this story.")
        
    if request.method == 'POST':
        story.status = 'in_progress'
        story.save()
        messages.success(request, f'You picked up story "{story.title}".')
    return redirect('employee_sprints')

@login_required
@user_passes_test(is_employee)
def employee_mark_done(request, story_id):
    story = get_object_or_404(UserStory, id=story_id)
    if not request.user.projects_assigned.filter(id=story.project.id).exists():
        return HttpResponseForbidden("You don't have access to this story.")
        
    if request.method == 'POST':
        story.status = 'done'
        story.save()
        messages.success(request, f'Story "{story.title}" marked as Done.')
    return redirect('employee_sprints')


# ---------- Complete / Reopen Project ----------
@login_required
@user_passes_test(is_project_manager)
def complete_project(request, pk):
    project = get_object_or_404(Project, pk=pk, created_by=request.user)
    if request.method == 'POST':
        project.status = 'completed'
        project.manually_reopened = False  # allow auto-complete again if future deadline runs
        project.save()

        # Release all team members
        for member in project.team_members.all():
            still_occupied = member.projects_assigned.filter(status='active').exists()
            if not still_occupied:
                member.availability = 'free'
                member.save()
        messages.success(request, f'Project "{project.title}" marked as Completed.')
    return redirect('view_projects')


@login_required
@user_passes_test(is_project_manager)
def reopen_project(request, pk):
    project = get_object_or_404(Project, pk=pk, created_by=request.user)
    if request.method == 'POST':
        project.status = 'active'
        project.manually_reopened = True  # prevent auto-complete from closing it
        project.save()

        # Re-mark all team members as occupied
        for member in project.team_members.all():
            if member.availability == 'free':
                member.availability = 'occupied'
                member.save()
        messages.success(request, f'Project "{project.title}" has been Reopened.')
    return redirect('view_projects')


# ---------- Project Report (PM) ----------
@login_required
@user_passes_test(is_project_manager)
def project_report(request, pk):
    project = get_object_or_404(Project, pk=pk, created_by=request.user)
    today = date.today()

    members = project.team_members.all()
    member_data = []

    best_performer = None
    best_score = -1

    # Compute past week start (Monday)
    week_start = today - timedelta(days=today.weekday())

    completed_count = 0
    in_progress_count = 0
    not_attempted_count = 0

    for member in members:
        tasks = Task.objects.filter(project=project, assigned_to=member)
        total = tasks.count()
        done = tasks.filter(status='completed').count()
        in_prog = tasks.filter(status='in_progress').count()
        pending_count = tasks.filter(status='pending').count()

        # Latest daily report for today
        today_reports = DailyTaskReport.objects.filter(employee=member, task__project=project, date=today)

        # Count statuses from daily reports (most recent)
        emp_completed = today_reports.filter(status='completed').count()
        emp_in_progress = today_reports.filter(status='in_progress').count()
        emp_not_attempted = today_reports.filter(status='not_attempted').count()

        completed_count += emp_completed
        in_progress_count += emp_in_progress
        not_attempted_count += emp_not_attempted

        # Best performer: most completed tasks this week
        week_reports = DailyTaskReport.objects.filter(
            employee=member, task__project=project,
            date__gte=week_start, status='completed'
        ).count()

        score = done * 2 + week_reports  # Weighted score
        if score > best_score:
            best_score = score
            best_performer = member

        # All daily reports for this member in this project
        all_reports = DailyTaskReport.objects.filter(
            employee=member, task__project=project
        ).order_by('-date')

        # Check if on leave today
        on_leave_today = LeaveRequest.objects.filter(
            employee=member, date=today, status='approved'
        ).exists()

        member_data.append({
            'member': member,
            'tasks': tasks,
            'total': total,
            'done': done,
            'in_progress': in_prog,
            'pending': pending_count,
            'today_reports': today_reports,
            'all_reports': all_reports,
            'on_leave_today': on_leave_today,
            'score': score,
        })

    # Chart data — task status by member
    chart_labels = [m['member'].username for m in member_data]
    chart_completed = [m['done'] for m in member_data]
    chart_inprogress = [m['in_progress'] for m in member_data]
    chart_pending = [m['pending'] for m in member_data]

    return render(request, 'pm/project_report.html', {
        'project': project,
        'member_data': member_data,
        'best_performer': best_performer,
        'completed_count': completed_count,
        'in_progress_count': in_progress_count,
        'not_attempted_count': not_attempted_count,
        'today': today,
        'chart_labels': json.dumps(chart_labels),
        'chart_completed': json.dumps(chart_completed),
        'chart_inprogress': json.dumps(chart_inprogress),
        'chart_pending': json.dumps(chart_pending),
        'status_filter': request.GET.get('filter', ''),
    })


# ---------- AI Search Bot ----------
@login_required
@user_passes_test(is_project_manager)
def search_bot(request, methodology=None):

    query = request.GET.get("query")
    results = []
    resume_summary = None
    project_report_text = None
    employee = None
    ai_source = None  # 'ollama' or 'local'
    project_result = None
    project_ai_report = None

    if query:

        q = query.lower()

        # ---------- PROJECT REPORT query ----------
        if 'report of project' in q or 'project report' in q or 'project status' in q:
            # Extract project name
            for kw in ['report of project', 'project report for', 'project report of', 'project status of', 'project report']:
                if kw in q:
                    name_part = q.split(kw)[-1].strip()
                    if name_part:
                        proj = Project.objects.filter(title__icontains=name_part, created_by=request.user).first()
                        if proj:
                            project_result = proj
                            members = proj.team_members.all()
                            today = date.today()
                            week_start = today - timedelta(days=today.weekday())

                            member_lines = []
                            best_performer = None
                            best_score = -1

                            for mem in members:
                                tasks = Task.objects.filter(project=proj, assigned_to=mem)
                                done = tasks.filter(status='completed').count()
                                total = tasks.count()
                                week_completed = DailyTaskReport.objects.filter(
                                    employee=mem, task__project=proj,
                                    date__gte=week_start, status='completed'
                                ).count()
                                score = done * 2 + week_completed
                                if score > best_score:
                                    best_score = score
                                    best_performer = mem

                                daily_summaries = DailyTaskReport.objects.filter(
                                    employee=mem, task__project=proj
                                ).order_by('-date')[:5]

                                daily_lines = []
                                for dr in daily_summaries:
                                    daily_lines.append(
                                        f"  {dr.date}: [{dr.get_status_display()}] Task: {dr.task.title} | Done: {dr.done_today or 'N/A'} | Pending: {dr.pending or 'N/A'}"
                                    )

                                member_lines.append(
                                    f"{mem.username} ({mem.get_employee_role_display() or 'Employee'}): "
                                    f"{done}/{total} tasks done.\n" +
                                    ("\n".join(daily_lines) if daily_lines else "  No daily reports yet.")
                                )

                            prompt = (
                                f"You are a project manager assistant. Generate a comprehensive project report.\n\n"
                                f"Project: {proj.title}\n"
                                f"Status: {proj.status}\n"
                                f"Technology: {proj.technology}\n"
                                f"Timeline: {proj.start_date} to {proj.end_date}\n"
                                f"Best Performer this week: {best_performer.username if best_performer else 'N/A'}\n\n"
                                f"Team Members & Activity:\n" + "\n\n".join(member_lines) + "\n\n"
                                f"Write a 4-paragraph report: 1) Project overview and status, "
                                f"2) Team performance and best performer, "
                                f"3) Daily activity highlights, "
                                f"4) Recommendations."
                            )

                            project_ai_report, ai_source = call_ai(prompt)
                            if not project_ai_report:
                                project_ai_report = f"Project '{proj.title}' has {proj.team_members.count()} members. Best performer: {best_performer.username if best_performer else 'N/A'}."
                                ai_source = 'local'
                        else:
                            project_ai_report = f"Project not found matching '{name_part}'."
                    else:
                        project_ai_report = "Please specify a project name. For example: 'report of project website'."
                    break

        # ---------- AI SUMMARY for a specific employee ----------
        elif "summary" in q or "report" in q or "profile" in q or "performance" in q:

            search_type = 'both'
            if "summary" in q or "profile" in q:
                search_type = 'summary'
            if "report" in q or "performance" in q:
                search_type = 'report'

            words = q.split()
            for kw in ["summary of", "report of", "profile of", "performance of", "summary", "report", "profile", "performance"]:
                if kw in q:
                    name_part = q.split(kw)[-1].strip()
                    if name_part:
                        words = [name_part]
                        break

            name = words[-1] if words else ""

            try:
                emp = User.objects.get(username__icontains=name, role="employee")
                employee = emp

                emp_tasks    = Task.objects.filter(assigned_to=emp)
                emp_projects = emp.projects_assigned.all()

                if search_type == 'summary':
                    resume_summary, ai_source = generate_resume_summary(emp, emp_tasks, emp_projects)
                elif search_type == 'report':
                    project_report_text, ai_source = generate_project_report(emp, emp_tasks, emp_projects)
                else:
                    resume_summary, ai_source = generate_resume_summary(emp, emp_tasks, emp_projects)
                    project_report_text, _ = generate_project_report(emp, emp_tasks, emp_projects)

            except User.DoesNotExist:
                resume_summary = "Employee not found. Please check the name and try again."

        # ---------- SEARCH by role/skill ----------
        else:

            if "frontend" in q:
                results = User.objects.filter(role="employee", employee_role="frontend")

            elif "backend" in q:
                results = User.objects.filter(role="employee", employee_role="backend")

            elif "qa" in q:
                results = User.objects.filter(role="employee", employee_role="qa")

            elif "business analyst" in q or "ba" in q:
                results = User.objects.filter(role="employee", employee_role="ba")

            elif "devops" in q:
                results = User.objects.filter(role="employee", employee_role="devops")

            else:
                results = User.objects.filter(role="employee").filter(
                    Q(username__icontains=query) |
                    Q(employee_role__icontains=query) |
                    Q(skills__icontains=query) |
                    Q(previous_projects__icontains=query) |
                    Q(work_experience__icontains=query) |
                    Q(area_of_interest__icontains=query) |
                    Q(bio__icontains=query)
                )

    return render(request, "pm/search_bot.html", {
        "results": results,
        "resume_summary": resume_summary,
        "project_report": project_report_text,
        "employee": employee,
        "query": query,
        "ai_source": ai_source,
        "project_result": project_result,
        "project_ai_report": project_ai_report,
        "quick_projects": Project.objects.filter(created_by=request.user).order_by('title'),
        "all_employees": User.objects.filter(role='employee', is_approved=True).order_by('username'),
        "current_methodology": methodology
    })




# ---------- PM Calendar ----------
@login_required
@user_passes_test(is_project_manager)
def pm_calendar(request, methodology=None):
    today = date.today()

    # Month navigation
    year  = int(request.GET.get('year',  today.year))
    month = int(request.GET.get('month', today.month))

    # Clamp
    if month < 1:  month = 12; year -= 1
    if month > 12: month = 1;  year += 1

    weeks = build_calendar_weeks(year, month)

    # All leave requests for this month
    leaves = LeaveRequest.objects.filter(
        date__year=year, date__month=month
    ).select_related('employee').order_by('date')

    # Build a dict: date -> list of leave requests
    leave_map = {}
    for lr in leaves:
        leave_map.setdefault(lr.date, []).append(lr)

    # Today's absent employees + their tasks
    today_leaves = LeaveRequest.objects.filter(date=today, status='approved').select_related('employee')
    today_absentees = []
    for lr in today_leaves:
        emp_tasks = Task.objects.filter(assigned_to=lr.employee)
        today_absentees.append({
            'employee': lr.employee,
            'tasks': list(emp_tasks),
        })

    # Prev / next month
    if month == 1:
        prev_year, prev_month = year - 1, 12
    else:
        prev_year, prev_month = year, month - 1
    if month == 12:
        next_year, next_month = year + 1, 1
    else:
        next_year, next_month = year, month + 1

    # Annotate weeks with leave data
    calendar_weeks = []
    for week in weeks:
        row = []
        for d in week:
            if d is None:
                row.append({'date': None, 'leaves': [], 'is_today': False})
            else:
                row.append({
                    'date': d,
                    'leaves': leave_map.get(d, []),
                    'is_today': d == today,
                    'is_past': d < today,
                })
        calendar_weeks.append(row)

    month_name = calendar.month_name[month]

    return render(request, 'pm/pm_calendar.html', {
        'calendar_weeks': calendar_weeks,
        'month_name': month_name,
        'year': year,
        'month': month,
        'today': today,
        'today_absentees': today_absentees,
        'prev_year': prev_year,
        'prev_month': prev_month,
        'next_year': next_year,
        'next_month': next_month,
        'current_methodology': methodology
    })


@login_required
@user_passes_test(is_project_manager)
def approve_leave(request, leave_id):
    leave = get_object_or_404(LeaveRequest, id=leave_id)
    if request.method == 'POST':
        leave.status = 'approved'
        leave.save()
        messages.success(request, f"Leave approved for {leave.employee.username} on {leave.date}.")
    year  = request.POST.get('year',  leave.date.year)
    month = request.POST.get('month', leave.date.month)
    return redirect(f"/pm-calendar/?year={year}&month={month}")


@login_required
@user_passes_test(is_project_manager)
def reject_leave(request, leave_id):
    leave = get_object_or_404(LeaveRequest, id=leave_id)
    if request.method == 'POST':
        leave.status = 'rejected'
        leave.save()
        messages.success(request, f"Leave rejected for {leave.employee.username} on {leave.date}.")
    year  = request.POST.get('year',  leave.date.year)
    month = request.POST.get('month', leave.date.month)
    return redirect(f"/pm-calendar/?year={year}&month={month}")


# ---------- Employee Calendar ----------
@login_required
@user_passes_test(is_employee)
def employee_calendar(request):
    today = date.today()

    year  = int(request.GET.get('year',  today.year))
    month = int(request.GET.get('month', today.month))

    if month < 1:  month = 12; year -= 1
    if month > 12: month = 1;  year += 1

    weeks = build_calendar_weeks(year, month)

    # All leave requests for this employee this month
    my_leaves = LeaveRequest.objects.filter(
        employee=request.user,
        date__year=year,
        date__month=month
    )
    leave_map = {lr.date: lr for lr in my_leaves}

    if month == 1:
        prev_year, prev_month = year - 1, 12
    else:
        prev_year, prev_month = year, month - 1
    if month == 12:
        next_year, next_month = year + 1, 1
    else:
        next_year, next_month = year, month + 1

    calendar_weeks = []
    for week in weeks:
        row = []
        for d in week:
            if d is None:
                row.append({'date': None})
            else:
                lr = leave_map.get(d)
                row.append({
                    'date': d,
                    'is_today': d == today,
                    'is_past': d < today,
                    'leave': lr,
                    'status': lr.status if lr else None,
                    'leave_id': lr.id if lr else None,
                })
        calendar_weeks.append(row)

    month_name = calendar.month_name[month]

    return render(request, 'employee/employee_calendar.html', {
        'calendar_weeks': calendar_weeks,
        'month_name': month_name,
        'year': year,
        'month': month,
        'today': today,
        'prev_year': prev_year,
        'prev_month': prev_month,
        'next_year': next_year,
        'next_month': next_month,
    })


@login_required
@user_passes_test(is_employee)
def apply_leave(request):
    if request.method == 'POST':
        leave_date_str = request.POST.get('date')
        reason = request.POST.get('reason', '')
        year   = request.POST.get('year')
        month  = request.POST.get('month')
        try:
            leave_date = date.fromisoformat(leave_date_str)
            obj, created = LeaveRequest.objects.get_or_create(
                employee=request.user,
                date=leave_date,
                defaults={'reason': reason, 'status': 'pending'}
            )
            if created:
                messages.success(request, f"Leave applied for {leave_date}.")
            else:
                messages.info(request, "You already have a leave request for that day.")
        except Exception:
            messages.error(request, "Invalid date.")
    return redirect(f"/employee-calendar/?year={year}&month={month}")


@login_required
@user_passes_test(is_employee)
def cancel_leave(request, leave_id):
    leave = get_object_or_404(LeaveRequest, id=leave_id, employee=request.user)
    year  = leave.date.year
    month = leave.date.month
    if request.method == 'POST':
        if leave.status == 'pending':
            leave.delete()
            messages.success(request, "Leave request cancelled.")
        else:
            messages.error(request, "Only pending leaves can be cancelled.")
    return redirect(f"/employee-calendar/?year={year}&month={month}")


# ---------- Employee Task List ----------
@login_required
@user_passes_test(is_employee)
def employee_tasks(request):

    tasks = Task.objects.filter(assigned_to=request.user)

    return render(
        request,
        'employee/tasks.html',
        {
            'tasks': tasks
        }
    )


@login_required
@user_passes_test(is_employee)
def employee_profile(request):

    if request.method == 'POST':

        form = EmployeeProfileForm(request.POST, instance=request.user)

        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully.")
            return redirect('employee_dashboard')

    else:
        form = EmployeeProfileForm(instance=request.user)

    return render(request, 'employee/employee_profile.html', {'form': form})


# ---------- Employee Daily Task Report ----------
@login_required
@user_passes_test(is_employee)
def daily_report(request):
    today = date.today()
    emp = request.user

    # Check if employee has approved leave today
    on_leave_today = LeaveRequest.objects.filter(
        employee=emp, date=today, status='approved'
    ).exists()

    # Get all tasks assigned to this employee
    tasks = Task.objects.filter(assigned_to=emp).select_related('project')

    # Handle form submission
    if request.method == 'POST' and not on_leave_today:
        task_id = request.POST.get('task_id')
        task = get_object_or_404(Task, id=task_id, assigned_to=emp)

        # Get or create today's report for this task
        report, created = DailyTaskReport.objects.get_or_create(
            employee=emp,
            task=task,
            date=today,
            defaults={
                'done_today': '',
                'pending': '',
                'status': 'not_attempted',
            }
        )

        form = DailyTaskReportForm(request.POST, instance=report)
        if form.is_valid():
            form.save()
            # Also sync the task status if report is completed
            new_status = form.cleaned_data.get('status')
            if new_status == 'completed':
                task.status = 'completed'
                task.save()
                has_active = Task.objects.filter(assigned_to=emp, status__in=['pending', 'in_progress']).exclude(id=task.id).exists()
                if not has_active:
                    emp.availability = 'occupied'
                    emp.save()
            elif new_status == 'in_progress':
                task.status = 'in_progress'
                task.save()
                emp.availability = 'working'
                emp.save()
            messages.success(request, f'Report submitted for "{task.title}".')
        return redirect('daily_report')

    # Build task + report data for display
    task_reports = []
    for task in tasks:
        try:
            report = DailyTaskReport.objects.get(employee=emp, task=task, date=today)
        except DailyTaskReport.DoesNotExist:
            report = None

        form = DailyTaskReportForm(instance=report) if report else DailyTaskReportForm()
        task_reports.append({
            'task': task,
            'report': report,
            'form': form,
        })

    return render(request, 'employee/daily_report.html', {
        'task_reports': task_reports,
        'today': today,
        'on_leave_today': on_leave_today,
    })


# ---------- Schedule Meeting ----------
@login_required
@user_passes_test(is_project_manager)
def schedule_meeting(request):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST required'}, status=405)

    try:
        data = json.loads(request.body)
        project_id   = data.get('project_id')
        platform     = data.get('platform', 'gmeet')
        scheduled_at = data.get('scheduled_at')  # ISO string "2026-03-30T14:00"
        title        = data.get('title', '').strip()

        project = get_object_or_404(Project, id=project_id, created_by=request.user)

        if not title:
            title = f"Meeting – {project.title}"

        # Parse the datetime
        scheduled_dt = dt.fromisoformat(scheduled_at)

        # Generate meeting link
        import urllib.parse
        encoded_title = urllib.parse.quote(title)
        if platform == 'gmeet':
            meeting_link = 'https://meet.google.com/new'
        else:
            meeting_link = f'https://teams.microsoft.com/l/meeting/new?subject={encoded_title}'

        meeting = Meeting.objects.create(
            title        = title,
            project      = project,
            created_by   = request.user,
            platform     = platform,
            meeting_link = meeting_link,
            scheduled_at = scheduled_dt,
        )

        # Notify all project team members
        members = project.team_members.all()
        meeting.notified_members.set(members)

        return JsonResponse({
            'status':       'ok',
            'meeting_id':   meeting.id,
            'meeting_link': meeting_link,
            'title':        meeting.title,
            'platform':     platform,
            'scheduled_at': scheduled_dt.strftime('%d %b %Y, %I:%M %p'),
            'members_count': members.count(),
        })

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)


# ---------- PM Meetings Page ----------
@login_required
@user_passes_test(is_project_manager)
def pm_meetings(request, methodology=None):
    from django.utils import timezone
    update_project_status()
    now = timezone.now()
    meetings = Meeting.objects.filter(created_by=request.user).order_by('-scheduled_at')

    # Annotate is_upcoming
    for m in meetings:
        m.is_upcoming = m.scheduled_at >= now

    upcoming_meetings = [m for m in meetings if m.is_upcoming]
    active_projects = Project.objects.filter(created_by=request.user, status='active')

    return render(request, 'pm/pm_meetings.html', {
        'meetings':         meetings,
        'active_projects':  active_projects,
        'current_methodology': methodology,
        'upcoming_count':   len(upcoming_meetings),
        'gmeet_count':      meetings.filter(platform='gmeet').count(),
        'teams_count':      meetings.filter(platform='teams').count(),
    })


# ---------- Employee Meetings Page ----------
@login_required
@user_passes_test(is_employee)
def employee_meetings(request):
    from django.utils import timezone
    now = timezone.now()
    meetings = Meeting.objects.filter(notified_members=request.user).order_by('scheduled_at')

    # Annotate is_upcoming
    for m in meetings:
        m.is_upcoming = m.scheduled_at >= now

    upcoming = [m for m in meetings if m.is_upcoming]
    past     = [m for m in meetings if not m.is_upcoming]

    return render(request, 'employee/employee_meetings.html', {
        'meetings':          meetings,
        'upcoming_meetings': upcoming,
        'past_meetings':     past,
        'upcoming_count':    len(upcoming),
        'gmeet_count':       sum(1 for m in meetings if m.platform == 'gmeet'),
        'teams_count':       sum(1 for m in meetings if m.platform == 'teams'),
    })