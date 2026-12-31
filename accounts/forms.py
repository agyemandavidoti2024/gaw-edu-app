from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError

from .models import ParentGuardian, Profile


class ParentForm(forms.ModelForm):
    class Meta:
        model = ParentGuardian
        fields = ["first_name", "last_name", "relationship", "email", "phone", "address", "occupation", "is_active"]


class CreateLoginForm(forms.Form):
    """Optional login account created by an administrator for a record."""

    username = forms.CharField(max_length=150, required=False)
    password = forms.CharField(
        required=False, widget=forms.PasswordInput,
        help_text="Leave both blank to create the record without a login.",
    )

    def clean(self):
        cleaned = super().clean()
        username, password = cleaned.get("username"), cleaned.get("password")
        if bool(username) != bool(password):
            raise forms.ValidationError(
                "Enter both a username and a password, or leave both blank."
            )
        if username and User.objects.filter(username=username).exists():
            raise forms.ValidationError("That username is already taken.")
        if password:
            # Use Django's configured validators (length, common
            # passwords, similarity), not just a length check.
            try:
                validate_password(password)
            except DjangoValidationError as error:
                raise forms.ValidationError(error.messages)
        return cleaned

    def create_user(self, first_name, last_name, email, role):
        username = self.cleaned_data.get("username")
        if not username:
            return None
        user = User.objects.create_user(
            username=username,
            password=self.cleaned_data["password"],
            first_name=first_name,
            last_name=last_name,
            email=email or "",
        )
        Profile.objects.create(user=user, role=role, must_change_password=True)
        return user
