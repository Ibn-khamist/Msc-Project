from django.db import models
from django.contrib.auth.models import User


class UserProfile(models.Model):

    ROLE_CHOICES = [
        ('ADMIN', 'System Administrator'),
        ('DATA_OFFICER', 'Data Officer'),
        ('ANALYST', 'Budget Analyst'),
        ('APPROVER', 'Publisher / Approver'),
        ('PUBLIC', 'Public Viewer'),
    ]

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile'
    )

    role = models.CharField(
        max_length=30,
        choices=ROLE_CHOICES,
        default='ANALYST'
    )

    department = models.CharField(
        max_length=150,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.get_role_display()}"