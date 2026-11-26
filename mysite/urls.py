from django.contrib import admin
from django.urls import include, path

admin.site.site_header = 'Pollbox admin'
admin.site.site_title = 'Pollbox admin'
admin.site.index_title = 'Manage users, polls and votes'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('core.urls')),
]
