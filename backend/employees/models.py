
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Employee(models.Model):

    ROLE_CHOICES = [
        ("ADMIN", "Administrator"),
        ("MANAGER", "Manager"),
        ("CASHIER", "Cashier"),
        ("INVENTORY", "Inventory Clerk"),
        ("ACCOUNTANT", "Accountant"),
    ]

    EMPLOYMENT_STATUS_CHOICES = [
        ("ACTIVE", "Active"),
        ("INACTIVE", "Inactive"),
        ("SUSPENDED", "Suspended"),
        ("TERMINATED", "Terminated"),
    ]

    employee_number = models.CharField(
        max_length=30,
        unique=True,
    )

    first_name = models.CharField(max_length=100)

    last_name = models.CharField(max_length=100)

    other_names = models.CharField(
        max_length=100,
        blank=True,
    )

    phone = models.CharField(
        max_length=20,
        blank=True,
    )

    email = models.EmailField(
        blank=True,
    )

    national_id = models.CharField(
        max_length=30,
        blank=True,
    )

    address = models.TextField(blank=True)

    job_title = models.CharField(
        max_length=100,
        blank=True,
    )

    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default="CASHIER",
    )

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="employee_profile",
    )

    employment_status = models.CharField(
        max_length=20,
        choices=EMPLOYMENT_STATUS_CHOICES,
        default="ACTIVE",
    )

    date_hired = models.DateField(
        null=True,
        blank=True,
    )

    basic_salary = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
    )

    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["first_name", "last_name"]
        verbose_name = "Employee"
        verbose_name_plural = "Employees"

    def __str__(self):
        return f"{self.employee_number} - {self.full_name}"

    @property
    def full_name(self):
        names = [
            self.first_name,
            self.other_names,
            self.last_name,
        ]
        return " ".join(name for name in names if name).strip()

    @property
    def has_login(self):
        return self.user is not None
