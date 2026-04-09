import json
from io import BytesIO
from typing import Any

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import IntegrityError
from django.db.models import Q
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import slugify

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from .ai import chat_assistant, generate_legal_document, improve_text, suggest_clauses
from .forms import DocumentEditForm, LoginForm, SignupForm, TemplateAdminForm
from .models import ChatMessage, Document, DocumentTemplate

User = get_user_model()

def _is_admin(user) -> bool:
    return user.is_authenticated and user.is_staff


def _ensure_default_templates() -> None:
    def make_unique_slug(base: str, *, exclude_id: int | None = None) -> str:
        base = base or "template"
        candidate = base
        i = 2
        while (
            DocumentTemplate.objects.filter(slug=candidate)
            .exclude(id=exclude_id)
            .exists()
        ):
            candidate = f"{base}-{i}"
            i += 1
        return candidate

    for tmpl in DocumentTemplate.objects.filter(Q(slug__isnull=True) | Q(slug="")):
        tmpl.slug = make_unique_slug(slugify(tmpl.name), exclude_id=tmpl.id)
        tmpl.save(update_fields=["slug"])

    defaults = [
        {
            "name": "Rent Agreement",
            "description": "Create a residential rent agreement between landlord and tenant.",
            "schema": [
                {"name": "landlord_name", "label": "Landlord Name", "type": "text", "required": True},
                {"name": "tenant_name", "label": "Tenant Name", "type": "text", "required": True},
                {"name": "property_address", "label": "Property Address", "type": "textarea", "required": True},
                {"name": "rent_amount", "label": "Monthly Rent (INR)", "type": "number", "required": True},
                {"name": "start_date", "label": "Start Date", "type": "date", "required": True},
                {"name": "duration_months", "label": "Duration (months)", "type": "number", "required": True},
                {"name": "security_deposit", "label": "Security Deposit (INR)", "type": "number", "required": False},
                {"name": "special_terms", "label": "Special Terms", "type": "textarea", "required": False},
            ],
            "prompt": (
                "Draft an India-friendly rent agreement with clauses for rent, security deposit, "
                "maintenance, termination, notice period, dispute resolution, and signatures."
            ),
        },
        {
            "name": "Non-Disclosure Agreement (NDA)",
            "description": "Protect confidential information shared between parties.",
            "schema": [
                {"name": "disclosing_party", "label": "Disclosing Party", "type": "text", "required": True},
                {"name": "receiving_party", "label": "Receiving Party", "type": "text", "required": True},
                {"name": "purpose", "label": "Purpose of Disclosure", "type": "textarea", "required": True},
                {"name": "effective_date", "label": "Effective Date", "type": "date", "required": True},
                {"name": "term_months", "label": "Term (months)", "type": "number", "required": False},
                {"name": "governing_law", "label": "Governing Law/State", "type": "text", "required": False},
            ],
            "prompt": (
                "Draft a mutual NDA. Include definitions, exclusions, obligations, "
                "return/destruction, term, remedies, governing law, and signatures."
            ),
        },
        {
            "name": "Employment Contract",
            "description": "Generate an employment agreement with role, salary, and policies.",
            "schema": [
                {"name": "employer_name", "label": "Employer Name", "type": "text", "required": True},
                {"name": "employee_name", "label": "Employee Name", "type": "text", "required": True},
                {"name": "job_title", "label": "Job Title", "type": "text", "required": True},
                {"name": "start_date", "label": "Start Date", "type": "date", "required": True},
                {"name": "salary", "label": "Salary (INR/month)", "type": "number", "required": True},
                {"name": "work_location", "label": "Work Location", "type": "text", "required": False},
                {"name": "probation_months", "label": "Probation (months)", "type": "number", "required": False},
                {"name": "special_terms", "label": "Special Terms", "type": "textarea", "required": False},
            ],
            "prompt": (
                "Draft an employment contract. Include duties, compensation, probation, "
                "confidentiality, IP assignment, termination, notice period, and dispute resolution."
            ),
        },
        {
            "name": "Partnership Agreement",
            "description": "Create a partnership deed outlining profit share and responsibilities.",
            "schema": [
                {"name": "partner_1", "label": "Partner 1 Name", "type": "text", "required": True},
                {"name": "partner_2", "label": "Partner 2 Name", "type": "text", "required": True},
                {"name": "business_name", "label": "Business Name", "type": "text", "required": True},
                {"name": "business_address", "label": "Business Address", "type": "textarea", "required": False},
                {"name": "profit_share", "label": "Profit Sharing (e.g., 50/50)", "type": "text", "required": True},
                {"name": "capital_contribution", "label": "Capital Contribution", "type": "textarea", "required": False},
                {"name": "effective_date", "label": "Effective Date", "type": "date", "required": True},
                {"name": "special_terms", "label": "Special Terms", "type": "textarea", "required": False},
            ],
            "prompt": (
                "Draft a partnership agreement. Include capital, profit/loss sharing, "
                "roles, banking, audit, admission/retirement, dissolution, and dispute resolution."
            ),
        },
    ]

    for d in defaults:
        base_slug = slugify(d["name"])
        desired_slug = make_unique_slug(base_slug)
        tmpl, created = DocumentTemplate.objects.get_or_create(
            name=d["name"],
            defaults={
                "slug": desired_slug,
                "description": d["description"],
                "schema": d["schema"],
                "prompt": d["prompt"],
            },
        )
        if not created:
            changed = False
            if not tmpl.slug:
                tmpl.slug = make_unique_slug(base_slug, exclude_id=tmpl.id)
                changed = True
            if not tmpl.description and d["description"]:
                tmpl.description = d["description"]
                changed = True
            if not tmpl.schema and d["schema"]:
                tmpl.schema = d["schema"]
                changed = True
            if not tmpl.prompt and d["prompt"]:
                tmpl.prompt = d["prompt"]
                changed = True
            if changed:
                tmpl.save()


def home(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("core:dashboard")
    return redirect("core:login")


def signup_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("core:dashboard")

    if request.method == "POST":
        form = SignupForm(request.POST)
        if form.is_valid():
            try:
                user = form.save()
            except IntegrityError:
                form.add_error("username", "This username is already taken.")
                return render(request, "core/signup.html", {"form": form}, status=400)
            login(request, user)
            messages.success(request, "Account created successfully.")
            return redirect("core:dashboard")
    else:
        form = SignupForm()

    return render(request, "core/signup.html", {"form": form})


def login_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("core:dashboard")

    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            login(request, form.cleaned_data["user"])
            messages.success(request, "Logged in successfully.")
            return redirect("core:dashboard")
    else:
        form = LoginForm()

    return render(request, "core/login.html", {"form": form})


@login_required
def logout_view(request: HttpRequest) -> HttpResponse:
    logout(request)
    messages.info(request, "Logged out.")
    return redirect("core:login")


@login_required
def dashboard(request: HttpRequest) -> HttpResponse:
    _ensure_default_templates()
    recent_docs = Document.objects.filter(user=request.user).select_related("template")[:5]
    template_count = DocumentTemplate.objects.count()
    doc_count = Document.objects.filter(user=request.user).count()
    ai_enabled = bool(getattr(settings, "OPENAI_API_KEY", ""))
    return render(
        request,
        "core/dashboard.html",
        {
            "recent_docs": recent_docs,
            "template_count": template_count,
            "doc_count": doc_count,
            "ai_enabled": ai_enabled,
        },
    )


@login_required
def templates_page(request: HttpRequest) -> HttpResponse:
    _ensure_default_templates()
    q = request.GET.get("q", "").strip()
    templates = DocumentTemplate.objects.all()
    if q:
        templates = templates.filter(Q(name__icontains=q) | Q(description__icontains=q))
    return render(request, "core/templates_page.html", {"templates": templates, "q": q})


def _extract_inputs(schema: list[dict[str, Any]], data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """
    Returns (inputs, errors).
    """

    inputs: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for field in schema:
        name = field.get("name")
        if not name:
            continue
        raw = (data.get(name) or "").strip() if isinstance(data.get(name), str) else data.get(name)
        required = bool(field.get("required"))
        if required and (raw is None or raw == ""):
            errors[name] = "This field is required."
            continue
        inputs[name] = raw
    return inputs, errors


@login_required
def generator(request: HttpRequest, slug: str | None = None) -> HttpResponse:
    _ensure_default_templates()
    templates = DocumentTemplate.objects.all()
    selected = None
    if slug:
        selected = get_object_or_404(DocumentTemplate, slug=slug)
    return render(
        request,
        "core/generator.html",
        {"templates": templates, "selected": selected},
    )


@login_required
def generate(request: HttpRequest, slug: str) -> HttpResponse:
    if request.method != "POST":
        return redirect("core:generator", slug=slug)

    template = get_object_or_404(DocumentTemplate, slug=slug)
    inputs, errors = _extract_inputs(template.schema or [], request.POST)
    title = (request.POST.get("title") or "").strip() or f"{template.name} - {timezone.now():%Y-%m-%d}"

    if errors:
        templates = DocumentTemplate.objects.all()
        return render(
            request,
            "core/generator.html",
            {"templates": templates, "selected": template, "errors": errors, "posted": request.POST, "title": title},
            status=400,
        )

    content, used_ai = generate_legal_document(
        template_name=template.name, base_prompt=template.prompt or "", user_inputs=inputs
    )
    doc = Document.objects.create(
        user=request.user,
        template=template,
        title=title,
        input_data=inputs,
        content=content,
    )
    if used_ai:
        messages.success(request, "Document generated using AI.")
    else:
        messages.warning(request, "Document generated without AI (OPENAI_API_KEY missing).")
    return redirect("core:preview", doc_id=doc.id)


@login_required
def documents(request: HttpRequest) -> HttpResponse:
    docs = Document.objects.filter(user=request.user).select_related("template")
    return render(request, "core/documents.html", {"docs": docs})


@login_required
def document_delete(request: HttpRequest, doc_id: int) -> HttpResponse:
    doc = get_object_or_404(Document, id=doc_id, user=request.user)
    if request.method == "POST":
        doc.delete()
        messages.success(request, "Document deleted.")
        return redirect("core:documents")
    raise Http404()


@login_required
def preview(request: HttpRequest, doc_id: int) -> HttpResponse:
    doc = get_object_or_404(Document.objects.select_related("template"), id=doc_id, user=request.user)
    if request.method == "POST":
        form = DocumentEditForm(request.POST, instance=doc)
        if form.is_valid():
            form.save()
            messages.success(request, "Changes saved.")
            return redirect("core:preview", doc_id=doc.id)
    else:
        form = DocumentEditForm(instance=doc)

    return render(request, "core/preview.html", {"doc": doc, "form": form})


def _pdf_response(*, title: str, content: str) -> HttpResponse:
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    margin_x = 50
    margin_y = 60
    y = height - margin_y

    c.setTitle(title)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(margin_x, y, title)
    y -= 26

    c.setFont("Helvetica", 10)
    max_width = width - (2 * margin_x)

    def draw_line(line: str) -> None:
        nonlocal y
        if y < margin_y:
            c.showPage()
            c.setFont("Helvetica", 10)
            y = height - margin_y
        c.drawString(margin_x, y, line)
        y -= 14

    for para in (content or "").splitlines():
        if not para.strip():
            draw_line("")
            continue
        words = para.split(" ")
        current = ""
        for w in words:
            candidate = (current + " " + w).strip()
            if c.stringWidth(candidate, "Helvetica", 10) <= max_width:
                current = candidate
            else:
                if current:
                    draw_line(current)
                current = w
        if current:
            draw_line(current)

    c.showPage()
    c.save()
    buffer.seek(0)
    resp = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="{title}.pdf"'
    return resp


@login_required
def download_pdf(request: HttpRequest, doc_id: int) -> HttpResponse:
    doc = get_object_or_404(Document.objects.select_related("template"), id=doc_id, user=request.user)
    safe_title = "".join(ch for ch in doc.title if ch.isalnum() or ch in (" ", "_", "-")).strip() or "document"
    return _pdf_response(title=safe_title, content=doc.content)


@login_required
def chat(request: HttpRequest) -> HttpResponse:
    history = ChatMessage.objects.filter(user=request.user).order_by("-created_at")[:20]
    return render(request, "core/chat.html", {"history": reversed(list(history))})


@login_required
def api_chat(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)

    payload = {}
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        payload = {}

    question = (payload.get("message") or "").strip()
    if not question:
        return JsonResponse({"error": "Message is required"}, status=400)

    recent = ChatMessage.objects.filter(user=request.user).order_by("-created_at")[:8]
    history: list[dict[str, str]] = []
    for msg in reversed(list(recent)):
        history.append({"role": "user", "content": msg.user_message})
        history.append({"role": "assistant", "content": msg.assistant_message})

    answer = chat_assistant(question=question, history=history)
    ChatMessage.objects.create(user=request.user, user_message=question, assistant_message=answer)
    return JsonResponse({"answer": answer})


@login_required
def api_suggest_clauses(request: HttpRequest, doc_id: int) -> JsonResponse:
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    doc = get_object_or_404(Document.objects.select_related("template"), id=doc_id, user=request.user)
    suggestions = suggest_clauses(document_type=doc.template.name, context=doc.content[:4000])
    return JsonResponse({"suggestions": suggestions})


@login_required
def api_improve_text(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    try:
        payload = json.loads(request.body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        payload = {}
    text = (payload.get("text") or "").strip()
    if not text:
        return JsonResponse({"error": "Text is required"}, status=400)
    improved = improve_text(text=text)
    return JsonResponse({"improved": improved})


@user_passes_test(_is_admin)
def admin_panel(request: HttpRequest) -> HttpResponse:
    _ensure_default_templates()
    return render(
        request,
        "core/admin_panel.html",
        {
            "user_count": request.user.__class__.objects.count(),
            "doc_count": Document.objects.count(),
            "template_count": DocumentTemplate.objects.count(),
            "templates": DocumentTemplate.objects.all(),
        },
    )


@user_passes_test(_is_admin)
def admin_templates(request: HttpRequest) -> HttpResponse:
    q = request.GET.get("q", "").strip()
    templates = DocumentTemplate.objects.all()
    if q:
        templates = templates.filter(Q(name__icontains=q) | Q(description__icontains=q) | Q(slug__icontains=q))
    return render(request, "core/admin_templates.html", {"templates": templates, "q": q})


@user_passes_test(_is_admin)
def admin_template_create(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = TemplateAdminForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Template created.")
            return redirect("core:admin_templates")
    else:
        form = TemplateAdminForm(initial={"schema": "[]"})
    return render(request, "core/admin_template_form.html", {"form": form, "mode": "create"})


@user_passes_test(_is_admin)
def admin_template_edit(request: HttpRequest, template_id: int) -> HttpResponse:
    tmpl = get_object_or_404(DocumentTemplate, id=template_id)
    if request.method == "POST":
        form = TemplateAdminForm(request.POST, instance=tmpl)
        if form.is_valid():
            form.save()
            messages.success(request, "Template updated.")
            return redirect("core:admin_templates")
    else:
        form = TemplateAdminForm(instance=tmpl, initial={"schema": json.dumps(tmpl.schema or [], indent=2)})
    return render(request, "core/admin_template_form.html", {"form": form, "mode": "edit", "tmpl": tmpl})


@user_passes_test(_is_admin)
def admin_template_delete(request: HttpRequest, template_id: int) -> HttpResponse:
    tmpl = get_object_or_404(DocumentTemplate, id=template_id)
    if request.method == "POST":
        tmpl.delete()
        messages.success(request, "Template deleted.")
        return redirect("core:admin_templates")
    raise Http404()


@user_passes_test(_is_admin)
def admin_users(request: HttpRequest) -> HttpResponse:
    q = request.GET.get("q", "").strip()
    users_qs = User.objects.all().order_by("-date_joined")
    if q:
        users_qs = users_qs.filter(Q(username__icontains=q) | Q(email__icontains=q))
    return render(request, "core/admin_users.html", {"users": users_qs[:300], "q": q})


@user_passes_test(_is_admin)
def admin_user_toggle_active(request: HttpRequest, user_id: int) -> HttpResponse:
    if request.method != "POST":
        raise Http404()
    user = get_object_or_404(User, id=user_id)
    if user.id == request.user.id:
        messages.error(request, "You can't deactivate your own account.")
        return redirect("core:admin_users")
    user.is_active = not user.is_active
    user.save(update_fields=["is_active"])
    messages.success(request, f"User updated: {user.username}")
    return redirect("core:admin_users")


@user_passes_test(_is_admin)
def admin_documents(request: HttpRequest) -> HttpResponse:
    q = request.GET.get("q", "").strip()
    docs = Document.objects.select_related("template", "user").all().order_by("-updated_at")
    if q:
        docs = docs.filter(Q(title__icontains=q) | Q(user__username__icontains=q) | Q(template__name__icontains=q))
    return render(request, "core/admin_documents.html", {"docs": docs[:300], "q": q})


@user_passes_test(_is_admin)
def admin_document_delete(request: HttpRequest, doc_id: int) -> HttpResponse:
    if request.method != "POST":
        raise Http404()
    doc = get_object_or_404(Document, id=doc_id)
    doc.delete()
    messages.success(request, "Document deleted.")
    return redirect("core:admin_documents")
