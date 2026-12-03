from django.db import models
from django.db import transaction
from django.core.validators import FileExtensionValidator


class ContactSubmission(models.Model):
    SERVICE_CHOICES = [
        ('seo-audit', 'SEO Audit'),
        ('content-strategy', 'Content Strategy'),
        ('leadnexus', 'LeadNexus Implementation'),
        ('full-stack', 'Full Stack Development'),
        ('ai-integration', 'AI & Automation'),
    ]

    name        = models.CharField(max_length=50)
    email       = models.EmailField()
    phone       = models.CharField(max_length=20, blank=True, default='')
    service     = models.CharField(max_length=50, choices=SERVICE_CHOICES)
    message     = models.TextField(max_length=1000)
    submitted_at = models.DateTimeField(auto_now_add=True)
    is_read     = models.BooleanField(default=False)

    class Meta:
        ordering = ['-submitted_at']
        verbose_name = 'Contact Submission'
        verbose_name_plural = 'Contact Submissions'

    def __str__(self):
        return f"{self.name} — {self.get_service_display()} ({self.submitted_at.strftime('%d %b %Y')})"


class POSSoftwareRelease(models.Model):
    version = models.CharField(max_length=32, unique=True)
    installer = models.FileField(
        upload_to='pos_downloads/',
        validators=[FileExtensionValidator(allowed_extensions=['exe'])],
        help_text='Upload the Windows installer (.exe).',
    )
    is_active = models.BooleanField(
        default=True,
        help_text='The active release is shown on the POS page. Activating this release retires the previous one.',
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-uploaded_at']
        verbose_name = 'POS Software Release'
        verbose_name_plural = 'POS Software Releases'

    def __str__(self):
        return f'POS Software v{self.version}'

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.is_active:
                type(self).objects.filter(is_active=True).exclude(pk=self.pk).update(
                    is_active=False
                )
            super().save(*args, **kwargs)
