import logging

from django.http import Http404
from django.views.generic import DetailView, ListView

from .models import GalleryCase, Package, Service, ServiceCategory

logger = logging.getLogger("nuvela.clinic")


class ServiceListView(ListView):
    template_name = "clinic/service_list.html"
    context_object_name = "services"

    def get_queryset(self):
        self.category = self.request.GET.get("category", "")
        return Service.objects.active().in_category(self.category).with_translations(self.request.content_locale)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        locale = self.request.content_locale
        context.update(
            categories=ServiceCategory.choices,
            category=self.category,
            packages=Package.objects.active().with_translations(locale),
        )
        logger.info("Treatments listed category=%s", self.category or "all")
        return context


class ServiceDetailView(DetailView):
    template_name = "clinic/service_detail.html"
    context_object_name = "service"

    def get_object(self, queryset=None):
        locale = self.request.content_locale
        service = Service.objects.active().with_translations(locale).filter(slug=self.kwargs["slug"]).first()
        if service is None:
            raise Http404("Treatment not found")
        return service

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        locale = self.request.content_locale
        service = self.object
        context.update(
            copy=service.tr(locale),
            cases=GalleryCase.objects.published().filter(service=service).with_translations(locale)[:3],
            doctors=service.doctors.bookable().with_rating()[:4],
        )
        logger.info("Treatment viewed slug=%s locale=%s", service.slug, locale)
        return context


class GalleryView(ListView):
    template_name = "clinic/gallery.html"
    context_object_name = "cases"
    paginate_by = 6

    def get_queryset(self):
        self.category = self.request.GET.get("category", "")
        return (
            GalleryCase.objects.published()
            .in_category(self.category)
            .select_related("service")
            .with_translations(self.request.content_locale)
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(categories=[c for c in ServiceCategory.choices if c[0] != "treatment"], category=self.category)
        return context
