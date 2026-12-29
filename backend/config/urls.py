from django.contrib import admin
from django.urls import path, include
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
    TokenBlacklistView,
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('inventory.urls')),
    path('api/', include('households.urls')),
    path('api/token/', TokenObtainPairView.as_view(),
        name='token_obtain_pair'),

    path('api/token/refresh/', TokenRefreshView.as_view(),
        name='token_refresh'),

    path('api/logout/', TokenBlacklistView.as_view(),
        name='token_blacklist'),

    path('api/', include('accounts.urls')),
]
