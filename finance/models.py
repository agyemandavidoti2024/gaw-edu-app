from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum
from django.utils import timezone

from core.money import format_money, money


class FeeStructure(models.Model):
    school_class = models.ForeignKey(
        "academics.SchoolClass", on_delete=models.CASCADE,
        related_name="fee_structures",
    )
    term = models.ForeignKey(
        "core.Term", on_delete=models.PROTECT, related_name="fee_structures"
    )
    amount = models.DecimalField(
        max_digits=10, decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["term", "school_class"]
        constraints = [
            models.UniqueConstraint(
                fields=["school_class", "term"], name="unique_fee_per_class_term"
            )
        ]

    def __str__(self):
        return f"{self.school_class} {self.term}: GH₵ {format_money(self.amount)}"


class Payment(models.Model):
    class Method(models.TextChoices):
        CASH = "CASH", "Cash"
        BANK = "BANK", "Bank transfer"
        MOBILE_MONEY = "MOBILE_MONEY", "Mobile money"
        CARD = "CARD", "Card (recorded manually)"
        OTHER = "OTHER", "Other"

    student = models.ForeignKey(
        "students.Student", on_delete=models.PROTECT, related_name="payments"
    )
    fee_structure = models.ForeignKey(
        FeeStructure, on_delete=models.PROTECT, related_name="payments"
    )
    amount = models.DecimalField(
        max_digits=10, decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    method = models.CharField(max_length=20, choices=Method.choices, default=Method.CASH)
    reference = models.CharField(max_length=100, blank=True)
    receipt_number = models.CharField(max_length=30, unique=True, blank=True, db_index=True)
    payment_date = models.DateField(default=timezone.localdate)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="payments_received",
    )
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-payment_date", "-id"]
        indexes = [models.Index(fields=["student", "fee_structure"])]
        constraints = [
            models.UniqueConstraint(
                fields=["method", "reference"],
                condition=~models.Q(reference=""),
                name="unique_payment_method_reference"),
        ]

    def __str__(self):
        return f"{self.receipt_number} {self.student} GH₵ {format_money(self.amount)}"

    def save(self, *args, **kwargs):
        # References are case-insensitive for duplicate purposes.
        self.reference = (self.reference or "").strip().upper()
        super().save(*args, **kwargs)
        if not self.receipt_number:
            self.receipt_number = f"RCP-{self.payment_date.year}-{self.pk:05d}"
            super().save(update_fields=["receipt_number"])


def student_fee_balance(student, fee_structure=None):
    """Fees charged minus paid for the current term.

    Scoping to the current term stops a promoted student instantly
    owing every fee ever set for the new class, and stops old-class
    payments reducing the new term's balance. If no term is marked
    current, all structures for the class are used (demo fallback).
    """
    if fee_structure is not None:
        # Historical structure (e.g. before promotion): balance for
        # that exact charge, even if the student has moved class.
        structures = FeeStructure.objects.filter(pk=fee_structure.pk)
    else:
        structures = FeeStructure.objects.filter(school_class=student.school_class)
        current = structures.filter(term__is_current=True)
        if current.exists():
            structures = current
    charged = money(structures.aggregate(total=Sum("amount"))["total"])
    payments = Payment.objects.filter(student=student)
    if fee_structure is None and structures.exists():
        payments = payments.filter(fee_structure__in=structures)
    if fee_structure:
        payments = payments.filter(fee_structure=fee_structure)
    paid = money(payments.aggregate(total=Sum("amount"))["total"])
    return {"charged": charged, "paid": paid, "balance": money(charged - paid)}


def finance_summary():
    """Term-scoped finance totals that reconcile with student balances.

    Charged/collected/outstanding cover the CURRENT term only (the
    same scope as student_fee_balance). Earlier terms are reported
    separately as arrears instead of inflating current figures.
    If no term is marked current, all structures are treated as
    current (local demo fallback, matching student_fee_balance).
    """
    from django.db.models import Count, Q

    structures = FeeStructure.objects.select_related(
        "school_class", "term").annotate(
        active_students=Count(
            "school_class__students",
            filter=Q(school_class__students__is_active=True)))
    current = [fs for fs in structures if fs.term.is_current]
    if not current:
        current, arrears = list(structures), []
    else:
        arrears = [fs for fs in structures if not fs.term.is_current]

    def totals(items):
        charged = money(sum(
            (fs.amount * fs.active_students for fs in items), Decimal("0")))
        collected = money(Payment.objects.filter(
            fee_structure__in=items).aggregate(t=Sum("amount"))["t"])
        return charged, collected, money(charged - collected)

    charged, collected, outstanding = totals(current)
    a_charged, a_collected, a_outstanding = totals(arrears)
    return {
        "charged": charged, "collected": collected,
        "outstanding": outstanding,
        "arrears_charged": a_charged, "arrears_collected": a_collected,
        "arrears_outstanding": a_outstanding,
        "current_term": current[0].term if current and current[0].term.is_current else None,
    }
