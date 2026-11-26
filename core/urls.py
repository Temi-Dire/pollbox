from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('register/', views.register, name='register'),
    path('login/', views.LoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('verify-email/', views.verify_email, name='verify_email'),
    path('verify-email/resend/', views.resend_otp, name='resend_otp'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('polls/', views.poll_list, name='poll_list'),
    path('polls/new/', views.poll_create, name='poll_create'),
    path('polls/<int:pk>/', views.poll_detail, name='poll_detail'),
    path('polls/<int:pk>/vote/', views.poll_vote, name='poll_vote'),
    path('polls/<int:pk>/toggle/', views.poll_toggle, name='poll_toggle'),
]
