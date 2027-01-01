from django.urls import path

app_name = "cart"
from rest_framework.routers import DefaultRouter
from .views import CartViewSet
from .voice_ordering import voice_ordering_page, voice_catalogue_search, voice_add_to_cart

router = DefaultRouter()
router.register("", CartViewSet, basename="cart")
urlpatterns = [
    path("voice/", voice_ordering_page, name="voice-ordering-page"),
    path("voice/search/", voice_catalogue_search, name="voice-catalogue-search"),
    path("voice/add-to-cart/", voice_add_to_cart, name="voice-add-to-cart"),
] + router.urls
