from django.contrib import admin
from .models import User, Project, Task, ChatMessage, LeaveRequest, DailyTaskReport, UserStory, Sprint

@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('username', 'email', 'role', 'employee_role')
    list_filter = ('role', 'employee_role')

admin.site.register(Project)
admin.site.register(Task)
admin.site.register(ChatMessage)
admin.site.register(LeaveRequest)
admin.site.register(DailyTaskReport)
admin.site.register(UserStory)
admin.site.register(Sprint)