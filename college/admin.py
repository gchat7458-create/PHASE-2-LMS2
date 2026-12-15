from django.contrib import admin
from .models import College, Course, Section, CollegeCourse, CollegeCourseSection, StudentGroupAccess, CollegeAdminProfile, CollegeFeatureAccess


class CollegeFeatureAccessInline(admin.StackedInline):
    model = CollegeFeatureAccess
    can_delete = False
    extra = 0


@admin.register(College)
class CollegeAdmin(admin.ModelAdmin):
    list_display = ('name', 'contact_email', 'contact_number', 'is_active', 'created_at')
    search_fields = ('name', 'contact_email')
    list_filter = ('is_active',)
    inlines = [CollegeFeatureAccessInline]


@admin.register(CollegeAdminProfile)
class CollegeAdminProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'college', 'designation', 'can_manage_students', 'can_manage_trainers', 'can_manage_tpo')
    search_fields = ('user__first_name', 'user__email', 'college__name')
    list_filter = ('college',)


@admin.register(CollegeFeatureAccess)
class CollegeFeatureAccessAdmin(admin.ModelAdmin):
    list_display = (
        'college', 'is_active', 'max_students',
        'enable_exams', 'enable_practice_tests', 'enable_materials',
        'enable_compiler', 'enable_company_prep', 'enable_resumes', 'enable_tpo'
    )
    list_filter = ('is_active', 'enable_exams', 'enable_materials', 'enable_compiler')
    search_fields = ('college__name',)


admin.site.register(Course)
admin.site.register(Section)
admin.site.register(CollegeCourse)
admin.site.register(CollegeCourseSection)
admin.site.register(StudentGroupAccess)

