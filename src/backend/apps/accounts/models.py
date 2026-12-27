from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db import models
from django.utils import timezone

from apps.common.models import TimeStampedModel


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, username, email, password, **extra_fields):
        if not username:
            raise ValueError("A username is required.")
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email)
        user = self.model(username=username.strip(), email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(username, email, password, **extra_fields)

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", User.Role.UIL_ADMIN)
        extra_fields.setdefault("must_change_password", False)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(username, email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Custom user model: one account carries exactly one of the five system roles."""

    class Role(models.TextChoices):
        STUDENT = "STUDENT", "Student"
        COORDINATOR = "COORDINATOR", "Department Internship Coordinator"
        UIL_ADMIN = "UIL_ADMIN", "UIL Officer / System Administrator"
        ADVISOR = "ADVISOR", "Academic Advisor"
        SUPERVISOR = "SUPERVISOR", "Company Supervisor"

    username = models.CharField(
        max_length=150,
        unique=True,
        validators=[UnicodeUsernameValidator()],
        error_messages={"unique": "A user with that username already exists."},
    )
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
        db_index=True,
    )
    is_active = models.BooleanField(default=True, db_index=True)
    is_staff = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=True)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "username"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["email", "full_name"]

    class Meta:
        ordering = ["full_name", "username"]

    def __str__(self):
        return f"{self.full_name} ({self.username})"


class Student(TimeStampedModel):
    class EligibilityStatus(models.TextChoices):
        PENDING = "PENDING", "Pending verification"
        ELIGIBLE = "ELIGIBLE", "Eligible"
        INELIGIBLE = "INELIGIBLE", "Ineligible"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="student_profile",
    )
    program = models.ForeignKey(
        "departments.AcademicProgram",
        on_delete=models.PROTECT,
        related_name="students",
    )
    student_number = models.CharField(max_length=50, unique=True)
    academic_year = models.CharField(max_length=20)
    eligibility_status = models.CharField(
        max_length=10,
        choices=EligibilityStatus.choices,
        default=EligibilityStatus.PENDING,
    )
    eligibility_note = models.TextField(blank=True)
    eligibility_verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    eligibility_verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["student_number"]
        indexes = [
            models.Index(
                fields=["program", "eligibility_status"],
                name="student_program_elig_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(eligibility_status__in=["PENDING", "ELIGIBLE", "INELIGIBLE"]),
                name="student_eligibility_valid",
            ),
        ]

    def __str__(self):
        return f"{self.student_number} — {self.user.full_name}"

    @property
    def department(self):
        return self.program.department


class Coordinator(TimeStampedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="coordinator_profile",
    )
    department = models.ForeignKey(
        "departments.Department",
        on_delete=models.PROTECT,
        related_name="coordinators",
    )

    class Meta:
        ordering = ["user__full_name"]

    def __str__(self):
        return f"{self.user.full_name} — {self.department.code}"


class Advisor(TimeStampedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="advisor_profile",
    )
    department = models.ForeignKey(
        "departments.Department",
        on_delete=models.PROTECT,
        related_name="advisors",
    )

    class Meta:
        ordering = ["user__full_name"]

    def __str__(self):
        return f"{self.user.full_name} — {self.department.code}"


class Supervisor(TimeStampedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="supervisor_profile",
    )
    company = models.ForeignKey(
        "companies.Company",
        on_delete=models.PROTECT,
        related_name="supervisors",
    )
    job_title = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["user__full_name"]

    def __str__(self):
        return f"{self.user.full_name} — {self.company.name}"
