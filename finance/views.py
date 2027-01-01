from django.contrib import messages
from core.pagination import paginate
from django.db.models import ProtectedError, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.models import log_audit
from core.money import ZERO, format_money, money
from core.permissions import management_required
from students.models import Student

from .forms import FeeStructureForm, PaymentForm
from .models import FeeStructure, Payment, finance_summary, student_fee_balance


@management_required
def finance_dashboard(request):
    structures = FeeStructure.objects.select_related("school_class", "term")
    summary = finance_summary()
    charged, collected = summary["charged"], summary["collected"]
    outstanding_students = []
    for student in Student.objects.filter(is_active=True).select_related("school_class"):
        fee = student_fee_balance(student)
        if fee["balance"] > 0:
            student.fee = fee
            outstanding_students.append(student)
    return render(request, "finance/dashboard.html", {
        "structures": structures,
        "charged": charged, "collected": collected,
        "outstanding": summary["outstanding"],
        "arrears_outstanding": summary["arrears_outstanding"],
        "current_term": summary["current_term"],
        "recent_payments": Payment.objects.select_related("student")[:10],
        "outstanding_students": outstanding_students[:20],
    })


@management_required
def fee_structure_create(request):
    form = FeeStructureForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Fee structure saved.")
        return redirect("finance:dashboard")
    return render(request, "shared/form.html", {
        "title": "Set class fees", "form": form, "back_url": "finance:dashboard"})


@management_required
def payment_list(request):
    payments = Payment.objects.select_related("student", "fee_structure")
    query = request.GET.get("q", "").strip()
    if query:
        payments = payments.filter(
            Q(student__first_name__icontains=query)
            | Q(student__last_name__icontains=query)
            | Q(student__student_id__icontains=query)
            | Q(receipt_number__icontains=query)
            | Q(reference__icontains=query)
        )
    page, querystring = paginate(request, payments)
    return render(request, "finance/payment_list.html",
                  {"payments": page, "page_obj": page, "query": query, "querystring": querystring})


@management_required
def payment_create(request):
    initial = {}
    if request.GET.get("student"):
        initial["student"] = request.GET["student"]
    form = PaymentForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        payment = form.save(commit=False)
        # Guard against paying a fee structure for a different class.
        if payment.fee_structure.school_class_id != payment.student.school_class_id:
            form.add_error(
                "fee_structure",
                "This fee structure belongs to a different class than the student.",
            )
        else:
            payment.received_by = request.user
            payment.save()
            log_audit(request.user, "payment.record",
                      f"{payment.receipt_number} {payment.student.student_id} "
                      f"{format_money(payment.amount, thousands=False)}")
            messages.success(
                request,
                f"Payment recorded. Receipt {payment.receipt_number}. "
                "This records a payment; no online payment was processed.",
            )
            return redirect("finance:receipt", pk=payment.pk)
    return render(request, "shared/form.html", {
        "title": "Record fee payment", "form": form,
        "back_url": "finance:payment_list"})


@management_required
def receipt(request, pk):
    payment = get_object_or_404(
        Payment.objects.select_related("student", "fee_structure", "received_by"),
        pk=pk,
    )
    return render(request, "finance/receipt.html", {
        "payment": payment,
        "fee": student_fee_balance(payment.student, payment.fee_structure),
    })


@management_required
def fee_structure_edit(request, pk):
    structure = get_object_or_404(FeeStructure, pk=pk)
    form = FeeStructureForm(request.POST or None, instance=structure)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_audit(request.user, "fee_structure.update", str(structure))
        messages.success(request, "Fee structure updated.")
        return redirect("finance:dashboard")
    return render(request, "shared/form.html", {
        "title": "Edit class fees", "form": form,
        "back_url": "finance:dashboard"})


@management_required
@require_POST
def fee_structure_delete(request, pk):
    from django.db.models import ProtectedError
    structure = get_object_or_404(FeeStructure, pk=pk)
    try:
        label = str(structure)
        structure.delete()
        log_audit(request.user, "fee_structure.delete", label)
        messages.success(request, "Fee structure deleted.")
    except ProtectedError:
        messages.error(request, "Payments exist for this fee structure; "
                                "it cannot be deleted safely.")
    return redirect("finance:dashboard")


@management_required
def payment_edit(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    form = PaymentForm(request.POST or None, instance=payment)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_audit(request.user, "payment.update",
                  f"{payment.receipt_number} {payment.student.student_id}")
        messages.success(request, "Payment updated.")
        return redirect("finance:receipt", pk=payment.pk)
    return render(request, "shared/form.html", {
        "title": f"Edit payment {payment.receipt_number}", "form": form,
        "back_url": "finance:payment_list"})


@management_required
@require_POST
def payment_delete(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    label = f"{payment.receipt_number} {payment.student.student_id} {payment.amount}"
    payment.delete()
    log_audit(request.user, "payment.delete", label)
    messages.success(request, "Payment deleted and recorded in the audit log.")
    return redirect("finance:payment_list")
