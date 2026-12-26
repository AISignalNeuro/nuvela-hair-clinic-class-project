"""QuerySets for the doctors app.

* DoctorQuerySet.search() implements "search doctors by name and specialty" in one place,
  with_rating() annotates the average rating and review count for lists and sorting.
* ReviewQuerySet.published() hides moderated reviews everywhere.
* WorkingHourQuerySet.for_date() returns the blocks that apply to a calendar day.
"""
from django.db import models
from django.db.models import Avg, Count, FloatField, IntegerField, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce

from apps.core.models import TranslatableQuerySet


class DoctorQuerySet(TranslatableQuerySet):
    def active(self):
        return self.filter(is_active=True)

    def bookable(self):
        return self.active().filter(accepts_appointments=True)

    def search(self, query="", specialty=""):
        qs = self
        if query:
            qs = qs.filter(
                Q(name__icontains=query)
                | Q(specialties__name__icontains=query)
                | Q(translations__role__icontains=query)
                | Q(services__translations__title__icontains=query)
            )
        if specialty:
            qs = qs.filter(specialties__slug=specialty)
        return qs.distinct()

    def with_rating(self):
        # Subqueries, so joins added by search() cannot multiply the numbers.
        review_model = self.model.reviews.rel.related_model
        reviews = review_model.objects.filter(doctor=OuterRef("pk"), is_published=True).order_by().values("doctor")
        return self.annotate(
            rating_avg=Subquery(reviews.annotate(v=Avg("rating")).values("v"), output_field=FloatField()),
            rating_count=Coalesce(Subquery(reviews.annotate(v=Count("id")).values("v"), output_field=IntegerField()), 0),
        )


class WorkingHourQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def for_date(self, day):
        return self.active().filter(weekday=day.weekday())


class ReviewQuerySet(models.QuerySet):
    def published(self):
        return self.filter(is_published=True)

    def for_doctor(self, doctor):
        return self.filter(doctor=doctor)

    def summary(self):
        return self.aggregate(average=Avg("rating"), count=Count("id"))
