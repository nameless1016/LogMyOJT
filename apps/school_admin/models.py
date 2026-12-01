import secrets

from django.contrib.auth.models import User
from django.db import models

INVITE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'


def generate_invite_code(length=8):
    """Generate an uppercase invite code excluding O, 0, I, 1."""
    return ''.join(secrets.choice(INVITE_ALPHABET) for _ in range(length))


class Section(models.Model):
    """SECTION — an OJT class/section managed by a school coordinator."""
    name = models.CharField(max_length=100)
    term = models.CharField(max_length=50)
    invite_code = models.CharField(max_length=10, unique=True, blank=True)
    coordinator = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sections')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'section'

    def save(self, *args, **kwargs):
        if not self.invite_code:
            for _ in range(10):
                candidate = generate_invite_code()
                if not Section.objects.filter(invite_code=candidate).exists():
                    self.invite_code = candidate
                    break
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.term})"


class AuditLog(models.Model):
    """AUDIT_LOG — records coordinator views, report downloads, and roster exports."""
    ACTION_CHOICES = [
        ('view_student', 'Viewed student'),
        ('download_report', 'Downloaded PDF report'),
        ('export_roster', 'Exported roster CSV'),
    ]

    coordinator = models.ForeignKey(User, on_delete=models.CASCADE, related_name='coordinator_audits')
    student = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE, related_name='student_audits')
    action = models.CharField(max_length=30, choices=ACTION_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'audit_log'

    def __str__(self):
        return f"{self.coordinator.username} {self.action} ({self.created_at:%Y-%m-%d})"

