from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Course, Enrollment, Lesson, LessonProgress


class EducationLearningTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.student = User.objects.create_user(username="learner-one", email="learner-one@education.test", password="strong-pass-123")
        self.other = User.objects.create_user(username="learner-two", email="learner-two@education.test", password="strong-pass-123")
        self.course = Course.objects.create(
            title="Digital Foundations", slug="digital-foundations",
            summary="Learn essential digital skills.", is_published=True,
        )
        self.lesson = Lesson.objects.create(
            course=self.course, title="Getting started",
            content="Lesson material for enrolled learners.", position=1, is_published=True,
        )

    def test_catalog_lists_only_published_courses(self):
        Course.objects.create(title="Draft course", slug="draft-course", summary="Not public")
        response = self.client.get(reverse("education:catalog"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Digital Foundations")
        self.assertNotContains(response, "Draft course")

    def test_course_lesson_content_is_hidden_until_enrolment(self):
        response = self.client.get(reverse("education:course_detail", args=[self.course.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enrol to access lesson content")
        self.assertNotContains(response, "Lesson material for enrolled learners.")

    def test_enrolment_requires_login_and_post(self):
        url = reverse("education:enroll", args=[self.course.slug])
        self.assertEqual(self.client.post(url).status_code, 302)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertEqual(Enrollment.objects.filter(student=self.student, course=self.course).count(), 1)
        self.client.post(url)
        self.assertEqual(Enrollment.objects.filter(student=self.student, course=self.course).count(), 1)

    def test_only_enrolled_student_can_complete_own_lesson(self):
        url = reverse("education:complete_lesson", args=[self.lesson.pk])
        self.client.force_login(self.student)
        self.assertEqual(self.client.post(url).status_code, 404)
        enrollment = Enrollment.objects.create(student=self.student, course=self.course)
        self.client.post(url)
        self.assertTrue(LessonProgress.objects.filter(enrollment=enrollment, lesson=self.lesson).exists())
        self.assertIsNotNone(Enrollment.objects.get(pk=enrollment.pk).completed_at)

    def test_student_cannot_view_another_users_learning_dashboard(self):
        Enrollment.objects.create(student=self.other, course=self.course)
        self.client.force_login(self.student)
        response = self.client.get(reverse("education:my_learning"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["learning_rows"], [])

    def test_unpublished_course_and_lesson_cannot_be_accessed(self):
        self.client.force_login(self.student)
        self.course.is_published = False
        self.course.save(update_fields=["is_published", "updated_at"])
        self.assertEqual(self.client.get(reverse("education:course_detail", args=[self.course.slug])).status_code, 404)
        self.course.is_published = True
        self.course.save(update_fields=["is_published", "updated_at"])
        self.lesson.is_published = False
        self.lesson.save(update_fields=["is_published"])
        self.assertEqual(self.client.post(reverse("education:complete_lesson", args=[self.lesson.pk])).status_code, 404)
