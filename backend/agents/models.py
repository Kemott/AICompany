from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class AIAgent(models.Model):
    GPU_CHOICES = [
        ('auto', 'Automatic'),
        ('true', 'Enabled'),
        ('false', 'Disabled'),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='ai_agents',
    )
    name = models.CharField(max_length=100)
    role = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    provider = models.CharField(max_length=50, blank=True)
    model_name = models.CharField(max_length=100, blank=True)
    instructions = models.TextField(blank=True)
    model_path = models.CharField(max_length=1024, blank=True)
    gpu = models.CharField(max_length=5, choices=GPU_CHOICES, default='auto')
    context_size = models.PositiveIntegerField(
        default=8192,
        validators=[MinValueValidator(512), MaxValueValidator(131072)],
    )
    avatar_url = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name', 'id']

    def __str__(self):
        return f'{self.name} ({self.role})'


class SharedInformation(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='shared_information',
    )
    key = models.SlugField(max_length=80)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['key']
        constraints = [
            models.UniqueConstraint(
                fields=['owner', 'key'],
                name='unique_shared_information_key_per_owner',
            ),
        ]

    def __str__(self):
        return f'{{{{shared:{self.key}}}}}'


class SharedInfoChange(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'
        CONFLICT = 'conflict', 'Conflict'

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='shared_information_changes',
    )
    agent = models.ForeignKey(
        AIAgent,
        on_delete=models.CASCADE,
        related_name='shared_information_changes',
    )
    key = models.SlugField(max_length=80)
    proposed_content = models.TextField()
    base_exists = models.BooleanField(default=False)
    base_content = models.TextField(blank=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f'{self.agent.name}: {{shared:{self.key}}} ({self.status})'


class ChatConversation(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='chat_conversations',
    )
    agent = models.ForeignKey(
        AIAgent,
        on_delete=models.CASCADE,
        related_name='conversations',
    )
    title = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_activity = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-last_activity', '-id']

    def __str__(self):
        return self.title or f'Rozmowa z {self.agent.name}'


class ChatMessage(models.Model):
    class Role(models.TextChoices):
        USER = 'user', 'User'
        ASSISTANT = 'assistant', 'Assistant'

    conversation = models.ForeignKey(
        ChatConversation,
        on_delete=models.CASCADE,
        related_name='messages',
    )
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f'{self.role}: {self.content[:60]}'
