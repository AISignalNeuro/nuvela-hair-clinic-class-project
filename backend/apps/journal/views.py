import logging

from django.http import Http404
from django.views.generic import DetailView, ListView

from .models import BlogPost, Faq, FaqCategory, PostCategory

logger = logging.getLogger("nuvela.journal")


class PostListView(ListView):
    template_name = "journal/post_list.html"
    context_object_name = "posts"
    paginate_by = 4

    def get_queryset(self):
        locale = self.request.content_locale
        self.category = self.request.GET.get("category", "")
        self.query = self.request.GET.get("q", "").strip()[:80]
        return (
            BlogPost.objects.published()
            .in_category(self.category)
            .search(self.query, locale)
            .select_related("author")
            .with_translations(locale)
            .order_by("-published_at")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(categories=PostCategory.choices, category=self.category, query=self.query)
        logger.info("Journal listed category=%s q=%r", self.category or "all", self.query)
        return context


class PostDetailView(DetailView):
    template_name = "journal/post_detail.html"
    context_object_name = "post"

    def get_object(self, queryset=None):
        post = BlogPost.objects.published().select_related("author").with_translations(self.request.content_locale).filter(slug=self.kwargs["slug"]).first()
        if post is None:
            raise Http404("Article not found")
        return post

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        locale = self.request.content_locale
        post = self.object
        context.update(
            copy=post.tr(locale),
            related=BlogPost.objects.published().filter(category=post.category).exclude(pk=post.pk).with_translations(locale)[:3],
        )
        return context


class FaqView(ListView):
    template_name = "journal/faq.html"
    context_object_name = "faqs"

    def get_queryset(self):
        return Faq.objects.active().for_locale(self.request.content_locale)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        labels = dict(FaqCategory.choices)
        groups = {}
        for faq in context["faqs"]:
            groups.setdefault(labels.get(faq.category, faq.category), []).append(faq)
        context["groups"] = groups
        return context
