from django.contrib.auth.models import User
from django.db import models


class Profile(models.Model):
    """
    Profile feature's own data — one-to-one with Django's User.
    Kept separate from the User model itself so Profile can evolve
    (bio, avatar, etc.) without touching Django's built-in auth tables.
    """
    ROLE_CHOICES = [
        ('student', 'Student'),
        ('coordinator', 'Coordinator'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    full_name = models.CharField(max_length=150, blank=True)
    role = models.CharField(max_length=12, choices=ROLE_CHOICES, default='student')
    section = models.ForeignKey(
        'school_admin.Section',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='students',
    )
    share_with_school = models.BooleanField(default=False)
    student_id = models.CharField(max_length=30, blank=True)
    course = models.CharField(max_length=100, blank=True)
    school = models.CharField(max_length=150, blank=True)
    bio = models.TextField(blank=True)
    profile_image = models.ImageField(upload_to='profile/', blank=True, null=True)

    class Meta:
        db_table = 'profile'

    def __str__(self):
        return self.user.username
