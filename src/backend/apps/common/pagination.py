from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """Consistent page-number pagination for list endpoints (NFR-01: bounded pages)."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
