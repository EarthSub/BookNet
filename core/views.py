from django.contrib.auth import get_user_model
from django.views.generic import TemplateView

from core.mixins import PageTitleMixin


class HomeView(PageTitleMixin, TemplateView):
    template_name = 'core/home.html'
    page_title = 'Home'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['member_count'] = get_user_model().objects.count()
        return context


class AboutView(PageTitleMixin, TemplateView):
    template_name = 'core/about.html'
    page_title = 'About BookNet'
