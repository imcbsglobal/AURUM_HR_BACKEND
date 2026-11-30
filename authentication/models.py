"""Authentication models: the one user table shared by every role."""
from django.conf import settings
from django.contrib.auth.models import AbstractUser, Group, Permission, UserManager as DjangoUserManager
from django.db import models


class UserManager(DjangoUserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault('role', 'operations')
        extra_fields.setdefault('email_verified', True)
        return super().create_superuser(username, email, password, **extra_fields)

    def create_google_user(
        self, *, email, role, first_name='', last_name='', google_sub=None,
        avatar_url='', password=None,
    ):
        user = self.model(
            username=self._unique_username(email),
            email=email,
            first_name=first_name,
            last_name=last_name,
            role=role,
            google_sub=google_sub,
            avatar_url=avatar_url,
            email_verified=True,
        )
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def _unique_username(self, email):
        base = (email or 'user').split('@')[0][:120] or 'user'
        username, counter = base, 1
        while self.model.objects.filter(username__iexact=username).exists():
            counter += 1
            username = f'{base[:120 - len(str(counter))]}{counter}'
        return username


class User(AbstractUser):
    class Role(models.TextChoices):
        OPERATIONS = 'operations', 'AURUM operations'
        CLINIC = 'clinic', 'Clinic'
        CANDIDATE = 'candidate', 'Candidate'

    ROLE_LABELS = {
        Role.OPERATIONS: 'AURUM operations',
        Role.CLINIC: 'Clinic',
        Role.CANDIDATE: 'Candidate',
    }

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CANDIDATE)
    google_sub = models.CharField(max_length=80, blank=True, null=True, unique=True)
    avatar_url = models.URLField(blank=True)
    email_verified = models.BooleanField(default=False)

    groups = models.ManyToManyField(
        Group,
        related_name='aurum_user_set',
        related_query_name='aurum_user',
        blank=True,
        db_table='accounts_user_groups',
        verbose_name='groups',
        help_text='The groups this user belongs to.',
    )
    user_permissions = models.ManyToManyField(
        Permission,
        related_name='aurum_user_set',
        related_query_name='aurum_user',
        blank=True,
        db_table='accounts_user_user_permissions',
        verbose_name='user permissions',
        help_text='Specific permissions for this user.',
    )

    objects = UserManager()

    class Meta:
        ordering = ['-date_joined']
        db_table = 'accounts_user'

    def __str__(self):
        return f'{self.display_name} ({self.effective_role})'

    @property
    def display_name(self):
        return self.get_full_name() or self.email or self.username

    @property
    def effective_role(self):
        if self.is_superuser:
            return self.Role.OPERATIONS
        return self.role

    @property
    def role_label(self):
        return self.ROLE_LABELS.get(self.effective_role, 'Member')

    @property
    def is_clinic(self):
        return self.effective_role == self.Role.CLINIC

    @property
    def is_candidate(self):
        return self.effective_role == self.Role.CANDIDATE

    @property
    def can_use_google(self):
        return self.effective_role in getattr(settings, 'GOOGLE_LOGIN_ROLES', ('clinic', 'candidate'))
