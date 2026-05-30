from django.urls import path
from . import views

urlpatterns = [

    # ---------- Home / Authentication ----------
    path('', views.home, name='home'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('register/', views.register, name='register'),

    # ---------- Admin ----------
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('user-management/', views.user_management, name='user_management'),
    path('add-user/', views.add_user, name='add_user'),
    path('user/edit/<int:user_id>/', views.edit_user, name='edit_user'),
    path('user/delete/<int:user_id>/', views.delete_user, name='delete_user'),
    path('user/approve/<int:user_id>/', views.approve_user, name='approve_user'),
    path('user/deny/<int:user_id>/', views.deny_user, name='deny_user'),


    # ---------- Project Manager ----------
    path('pm-dashboard/', views.pm_dashboard, name='pm_dashboard'),
    
    # Contextual Methodology Routes
    path('<str:methodology>-dashboard/create-project/', views.create_project, name='method_create_project'),
    path('<str:methodology>-dashboard/view-projects/', views.view_projects, name='method_view_projects'),
    path('<str:methodology>-dashboard/team-list/', views.team_list, name='method_team_list'),
    path('<str:methodology>-dashboard/assign-team-to-project/', views.assign_team_to_project, name='method_assign_team_to_project'),
    path('<str:methodology>-dashboard/create-task/', views.create_task, name='method_create_task'),
    path('<str:methodology>-dashboard/task-list/', views.task_list, name='method_task_list'),
    path('<str:methodology>-dashboard/search-bot/', views.search_bot, name='method_search_bot'),
    path('<str:methodology>-dashboard/pm-calendar/', views.pm_calendar, name='method_calendar'),
    path('create-project/', views.create_project, name='create_project'),
    path('view-projects/', views.view_projects, name='view_projects'),
    path('edit-project/<int:pk>/', views.edit_project, name='edit_project'),
    path('scrum-dashboard/', views.scrum_dashboard, name='scrum_dashboard'),
    path('scrum-dashboard/<int:project_id>/', views.scrum_dashboard, name='scrum_dashboard_with_id'),
    path('kanban-dashboard/', views.kanban_dashboard, name='kanban_dashboard'),
    path('kanban-dashboard/<int:project_id>/', views.kanban_dashboard, name='kanban_dashboard_with_id'),
    path('scrumban-dashboard/', views.scrumban_dashboard, name='scrumban_dashboard'),
    path('scrumban-dashboard/<int:project_id>/', views.scrumban_dashboard, name='scrumban_dashboard_with_id'),
    path('add-scrumban-backlog/', views.add_scrumban_backlog, name='add_scrumban_backlog'),
    path('create-todo-list/', views.create_todo_list, name='create_todo_list'),

    # ---------- New Scrum Features ----------
    path('add-backlog/', views.add_backlog, name='add_backlog'),
    path('create-sprint/', views.create_sprint, name='create_sprint'),
    path('complete-sprint/<int:sprint_id>/', views.complete_sprint, name='complete_sprint'),

    # ---------- New Kanban Features ----------
    path('employee-kanban/', views.employee_kanban, name='employee_kanban'),
    path('employee-scrumban/', views.employee_scrumban, name='employee_scrumban'),
    path('add-kanban-task/', views.add_kanban_task, name='add_kanban_task'),

    path('team-list/', views.team_list, name='team_list'),
    path('add-team-member/', views.add_team_member, name='add_team_member'),
    path('remove-member/<int:user_id>/', views.remove_member, name='remove_member'),

    path('assign-team-to-project/', views.assign_team_to_project, name='assign_team_to_project'),
    path('change-team/', views.change_team, name='change_team'),

    path('create-task/', views.create_task, name='create_task'),
    path('task-list/', views.task_list, name='task_list'),
    path('get-project-members/<int:project_id>/', views.get_project_members, name='get_project_members'),

    # ---------- Project Completion / Reopen ----------
    path('complete-project/<int:pk>/', views.complete_project, name='complete_project'),
    path('reopen-project/<int:pk>/', views.reopen_project, name='reopen_project'),

    # ---------- Project Report ----------
    path('project-report/<int:pk>/', views.project_report, name='project_report'),

    # ---------- AI Search Bot ----------
    path('search-bot/', views.search_bot, name='search_bot'),

    # ---------- PM Calendar & Leave Management ----------
    path('pm-calendar/', views.pm_calendar, name='pm_calendar'),
    path('leave/approve/<int:leave_id>/', views.approve_leave, name='approve_leave'),
    path('leave/reject/<int:leave_id>/', views.reject_leave, name='reject_leave'),

    # ---------- Employee ----------
    path('employee-dashboard/', views.employee_dashboard, name='employee_dashboard'),
    path('employee-tasks/', views.employee_tasks, name='employee_tasks'),
    path('task/update/<int:task_id>/', views.update_task_status, name='update_task_status'),
    
    # New Employee Sprint Routes
    path('employee-sprints/', views.employee_sprints, name='employee_sprints'),
    path('sprint-story/pick/<int:story_id>/', views.employee_pick_sprint_story, name='pick_sprint_story'),
    path('sprint-story/done/<int:story_id>/', views.employee_mark_done, name='mark_story_done'),

    # Employee Daily Report
    path('daily-report/', views.daily_report, name='daily_report'),

    # Employee profile
    path('employee-profile/', views.employee_profile, name='employee_profile'),

    # Employee Calendar & Leave
    path('employee-calendar/', views.employee_calendar, name='employee_calendar'),
    path('leave/apply/', views.apply_leave, name='apply_leave'),
    path('leave/cancel/<int:leave_id>/', views.cancel_leave, name='cancel_leave'),

    # ---------- Chat ----------
    path('chat/<int:project_id>/', views.chat_room, name='chat_room'),

    # ---------- Meetings ----------
    path('schedule-meeting/', views.schedule_meeting, name='schedule_meeting'),
    path('pm-meetings/', views.pm_meetings, name='pm_meetings'),
    path('employee-meetings/', views.employee_meetings, name='employee_meetings'),
]
