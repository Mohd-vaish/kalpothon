from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("signup/", views.signup_view, name="signup"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("templates/", views.templates_page, name="templates"),
    path("generator/", views.generator, name="generator"),
    path("generator/<slug:slug>/", views.generator, name="generator"),
    path("generate/<slug:slug>/", views.generate, name="generate"),
    path("documents/", views.documents, name="documents"),
    path("documents/<int:doc_id>/preview/", views.preview, name="preview"),
    path("documents/<int:doc_id>/delete/", views.document_delete, name="document_delete"),
    path("documents/<int:doc_id>/download/", views.download_pdf, name="download_pdf"),
    path("chat/", views.chat, name="chat"),
    path("api/chat/", views.api_chat, name="api_chat"),
    path("api/documents/<int:doc_id>/suggest-clauses/", views.api_suggest_clauses, name="api_suggest_clauses"),
    path("api/improve-text/", views.api_improve_text, name="api_improve_text"),
    path("admin-panel/", views.admin_panel, name="admin_panel"),
    path("admin-panel/templates/", views.admin_templates, name="admin_templates"),
    path("admin-panel/templates/create/", views.admin_template_create, name="admin_template_create"),
    path("admin-panel/templates/<int:template_id>/edit/", views.admin_template_edit, name="admin_template_edit"),
    path("admin-panel/templates/<int:template_id>/delete/", views.admin_template_delete, name="admin_template_delete"),
    path("admin-panel/users/", views.admin_users, name="admin_users"),
    path("admin-panel/users/<int:user_id>/toggle-active/", views.admin_user_toggle_active, name="admin_user_toggle_active"),
    path("admin-panel/documents/", views.admin_documents, name="admin_documents"),
    path("admin-panel/documents/<int:doc_id>/delete/", views.admin_document_delete, name="admin_document_delete"),
]
