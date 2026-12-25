from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Course, Enrollment, Lesson, LessonProgress


def course_catalog(request):
    courses = Course.objects.filter(is_published=True).prefetch_related("lessons")
    return render(request, "education/course_catalog.html", {"courses": courses})


def course_detail(request, slug):
    course = get_object_or_404(Course, slug=slug, is_published=True)
    enrollment = None
    if request.user.is_authenticated:
        enrollment = Enrollment.objects.filter(student=request.user, course=course).first()
    lessons = course.lessons.filter(is_published=True)
    completed_ids = set()
    if enrollment:
        completed_ids = set(enrollment.lesson_progress.values_list("lesson_id", flat=True))
    return render(request, "education/course_detail.html", {
        "course": course, "enrollment": enrollment,
        "lessons": lessons, "completed_ids": completed_ids,
    })


@login_required
@require_POST
def enroll_course(request, slug):
    course = get_object_or_404(Course, slug=slug, is_published=True)
    Enrollment.objects.get_or_create(student=request.user, course=course)
    messages.success(request, "You are enrolled. Your learning progress will be saved here.")
    return redirect("education:course_detail", slug=slug)


@login_required
def my_learning(request):
    enrollments = Enrollment.objects.filter(
        student=request.user, course__is_published=True,
    ).select_related("course").prefetch_related("lesson_progress")
    rows = []
    for enrollment in enrollments:
        total = enrollment.course.lessons.filter(is_published=True).count()
        completed = enrollment.lesson_progress.filter(
            lesson__is_published=True, lesson__course=enrollment.course,
        ).count()
        rows.append({
            "enrollment": enrollment, "total": total, "completed": completed,
            "percent": round(completed * 100 / total) if total else 0,
        })
    return render(request, "education/my_learning.html", {"learning_rows": rows})


@login_required
@require_POST
@transaction.atomic
def complete_lesson(request, lesson_id):
    lesson = get_object_or_404(Lesson.objects.select_related("course"), pk=lesson_id,
                               is_published=True, course__is_published=True)
    enrollment = get_object_or_404(Enrollment, student=request.user, course=lesson.course)
    LessonProgress.objects.get_or_create(enrollment=enrollment, lesson=lesson)
    total = lesson.course.lessons.filter(is_published=True).count()
    completed = LessonProgress.objects.filter(
        enrollment=enrollment, lesson__is_published=True, lesson__course=lesson.course,
    ).count()
    if total and completed >= total and enrollment.completed_at is None:
        enrollment.completed_at = lesson_progress_time()
        enrollment.save(update_fields=["completed_at"])
    messages.success(request, "Lesson completion saved.")
    return redirect("education:course_detail", slug=lesson.course.slug)


def lesson_progress_time():
    from django.utils import timezone
    return timezone.now()
