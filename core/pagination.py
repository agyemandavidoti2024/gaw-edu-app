"""Small pagination helper shared by list pages.

Keeps the active search/filter parameters in Previous/Next links
so page 2 of a filtered list stays filtered.
"""
from django.core.paginator import Paginator


def paginate(request, queryset, per_page=50):
    page = Paginator(queryset, per_page).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return page, params.urlencode()
