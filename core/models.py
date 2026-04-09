from django.conf import settings
from django.db import models
from django.utils.text import slugify


class DocumentTemplate(models.Model):
    """
    Admin-maintained templates for legal documents.
    `schema` defines dynamic form fields used on the generator page.
    `prompt` is used as base instructions for the AI to generate the document.
    """

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True, blank=True)
    description = models.TextField(blank=True)
    schema = models.JSONField(default=list, blank=True)
    prompt = models.TextField(blank=True)
    is_premium = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Document(models.Model):
    """
    A generated (and user-editable) legal document stored securely per user.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    template = models.ForeignKey(
        DocumentTemplate, on_delete=models.PROTECT, related_name="documents"
    )
    title = models.CharField(max_length=200)
    input_data = models.JSONField(default=dict, blank=True)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"{self.title} ({self.user_id})"


class ChatMessage(models.Model):
    """
    Stores user ↔ assistant chat history for the legal chatbot.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    user_message = models.TextField()
    assistant_message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"ChatMessage({self.user_id}, {self.created_at:%Y-%m-%d %H:%M})"

