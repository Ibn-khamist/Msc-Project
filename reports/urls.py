from django.urls import path
from . import views

urlpatterns = [
    path("", views.budget_report, name="budget_report"),
]