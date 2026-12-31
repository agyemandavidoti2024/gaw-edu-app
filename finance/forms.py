from django import forms
from django.utils import timezone

from .models import FeeStructure, Payment


class FeeStructureForm(forms.ModelForm):
    class Meta:
        model = FeeStructure
        fields = ["school_class", "term", "amount", "description"]


class PaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = [
            "student", "fee_structure", "amount", "method", "reference",
            "payment_date", "notes",
        ]
        widgets = {"payment_date": forms.DateInput(attrs={"type": "date"})}

    def clean_payment_date(self):
        date = self.cleaned_data.get("payment_date")
        if date and date > timezone.localdate():
            raise forms.ValidationError(
                "Payment date cannot be in the future.")
        return date

    def clean(self):
        cleaned = super().clean()
        reference = (cleaned.get("reference") or "").strip().upper()
        cleaned["reference"] = reference
        duplicates = Payment.objects.filter(
            reference__iexact=reference, method=cleaned.get("method"))
        if self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if reference and duplicates.exists():
            raise forms.ValidationError(
                "A payment with this reference already exists. "
                "Check for a duplicate before recording it again.")
        student = cleaned.get("student")
        structure = cleaned.get("fee_structure")
        amount = cleaned.get("amount")
        if student and structure:
            if structure.school_class_id != student.school_class_id:
                raise forms.ValidationError(
                    "This fee structure belongs to a different class "
                    "than the student.")
            if amount:
                from .models import student_fee_balance
                balance = student_fee_balance(student, structure)["balance"]
                if self.instance.pk and self.instance.fee_structure_id == structure.pk:
                    balance += self.instance.amount
                if amount > balance:
                    raise forms.ValidationError(
                        f"This payment is more than the outstanding "
                        f"balance of GH₵ {balance} for this fee. "
                        "Overpayments/credit are not recorded; enter "
                        "the exact balance or split the payment.")
        return cleaned
