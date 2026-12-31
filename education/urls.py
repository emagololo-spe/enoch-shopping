from django.urls import path

from . import views

app_name = "education"

urlpatterns = [
    path("", views.course_catalog, name="catalog"),
    path("my-learning/", views.my_learning, name="my_learning"),
    path("courses/<slug:slug>/", views.course_detail, name="course_detail"),
    path("courses/<slug:slug>/enroll/", views.enroll_course, name="enroll"),
    path("lessons/<int:lesson_id>/complete/", views.complete_lesson, name="complete_lesson"),
]
