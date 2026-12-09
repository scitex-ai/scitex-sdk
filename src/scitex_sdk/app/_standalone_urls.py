"""Root routes supplied by the standalone SDK launcher."""

from django.conf import settings
from django.urls import include, path

from ._chat._django import chat_stream_urlpatterns

urlpatterns = [
    path("_scitex/assistant/", include((chat_stream_urlpatterns, "assistant"))),
    path("", include(settings.SCITEX_STANDALONE_APP_URLCONF)),
]
