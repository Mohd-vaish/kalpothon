from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
import json

from .models import Document, DocumentTemplate

User = get_user_model()


class SignupForm(forms.ModelForm):
    password1 = forms.CharField(widget=forms.PasswordInput)
    password2 = forms.CharField(widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ["username", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ["username", "email"]:
            if name in self.fields:
                self.fields[name].widget.attrs.update({"placeholder": name.replace("_", " ").title()})
        self.fields["password1"].widget.attrs.update({"placeholder": "Password"})
        self.fields["password2"].widget.attrs.update({"placeholder": "Confirm Password"})

    def clean_password1(self):
        password1 = self.cleaned_data.get("password1", "")
        validate_password(password1)
        return password1

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip()
        if not username:
            return username
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("This username is already taken.")
        return username

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip()
        if not email:
            return email
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email is already registered.")
        return email

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("password1")
        p2 = cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Passwords do not match.")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class LoginForm(forms.Form):
    username = forms.CharField(widget=forms.TextInput(attrs={"placeholder": "Username"}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={"placeholder": "Password"}))

    def clean(self):
        cleaned = super().clean()
        username = cleaned.get("username")
        password = cleaned.get("password")
        user = authenticate(username=username, password=password)
        if not user:
            raise forms.ValidationError("Invalid username or password.")
        cleaned["user"] = user
        return cleaned


class DocumentEditForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ["title", "content"]
        widgets = {"content": forms.Textarea(attrs={"rows": 18})}


class TemplateAdminForm(forms.ModelForm):
    class Meta:
        model = DocumentTemplate
        fields = ["name", "slug", "description", "is_premium", "schema", "prompt"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "prompt": forms.Textarea(attrs={"rows": 6}),
            "schema": forms.Textarea(attrs={"rows": 8}),
        }

    def clean_schema(self):
        schema = self.cleaned_data.get("schema")
        if schema in (None, ""):
            return []
        if isinstance(schema, str):
            try:
                schema = json.loads(schema)
            except json.JSONDecodeError as exc:
                raise forms.ValidationError("Schema must be valid JSON.") from exc
        if not isinstance(schema, list):
            raise forms.ValidationError("Schema must be a JSON list of fields.")
        return schema
