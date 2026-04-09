import os
from typing import Any

from django.conf import settings


def _has_openai_key() -> bool:
    return bool(getattr(settings, "OPENAI_API_KEY", None) or os.getenv("OPENAI_API_KEY"))


def generate_legal_document(
    *,
    template_name: str,
    base_prompt: str,
    user_inputs: dict[str, Any],
) -> tuple[str, bool]:
    """
    Returns (content, used_ai).
    If OPENAI_API_KEY is not configured, returns a basic non-AI document.
    """

    if not _has_openai_key():
        lines = [
            template_name,
            "",
            "This is a draft generated without AI because OPENAI_API_KEY is not configured.",
            "",
            "Details Provided:",
        ]
        for k, v in user_inputs.items():
            lines.append(f"- {k}: {v}")
        lines.append("")
        lines.append("Please review and edit before finalizing.")
        return "\n".join(lines), False

    from openai import OpenAI

    client = OpenAI(api_key=getattr(settings, "OPENAI_API_KEY", None))
    system = (
        "You are a legal document drafting assistant. Draft professional, clear, and "
        "structured legal language. Avoid hallucinating facts. Use placeholders when needed. "
        "Return only the final document text (no explanations)."
    )
    user = (
        f"Document type: {template_name}\n\n"
        f"Base instructions:\n{base_prompt}\n\n"
        f"User inputs (JSON):\n{user_inputs}\n\n"
        "Draft the full legal document with clear headings and numbered clauses."
    )
    resp = client.chat.completions.create(
        model=getattr(settings, "OPENAI_MODEL", "gpt-4o-mini"),
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.2,
    )
    return resp.choices[0].message.content.strip(), True


def chat_assistant(*, question: str, history: list[dict[str, str]] | None = None) -> str:
    """
    Simple legal chatbot. Not a substitute for professional legal advice.
    """

    if not _has_openai_key():
        return "OPENAI_API_KEY not configured. Set it to enable the legal chatbot."

    from openai import OpenAI

    client = OpenAI(api_key=getattr(settings, "OPENAI_API_KEY", None))
    messages: list[dict[str, str]] = [
        {
            "role": "system",
            "content": (
                "You are a helpful legal information assistant. Be clear and practical. "
                "Always add a short disclaimer that this is not legal advice."
            ),
        }
    ]
    if history:
        messages.extend(history[-10:])
    messages.append({"role": "user", "content": question})

    resp = client.chat.completions.create(
        model=getattr(settings, "OPENAI_MODEL", "gpt-4o-mini"),
        messages=messages,
        temperature=0.4,
    )
    return resp.choices[0].message.content.strip()


def suggest_clauses(*, document_type: str, context: str) -> str:
    if not _has_openai_key():
        return "OPENAI_API_KEY not configured. Set it to enable clause suggestions."

    from openai import OpenAI

    client = OpenAI(api_key=getattr(settings, "OPENAI_API_KEY", None))
    resp = client.chat.completions.create(
        model=getattr(settings, "OPENAI_MODEL", "gpt-4o-mini"),
        messages=[
            {
                "role": "system",
                "content": "Suggest additional clauses for the given legal document type. Output in bullet points.",
            },
            {"role": "user", "content": f"Type: {document_type}\n\nContext:\n{context}"},
        ],
        temperature=0.4,
    )
    return resp.choices[0].message.content.strip()


def improve_text(*, text: str, goal: str = "Improve clarity and professionalism") -> str:
    if not _has_openai_key():
        return "OPENAI_API_KEY not configured. Set it to enable text improvement."

    from openai import OpenAI

    client = OpenAI(api_key=getattr(settings, "OPENAI_API_KEY", None))
    resp = client.chat.completions.create(
        model=getattr(settings, "OPENAI_MODEL", "gpt-4o-mini"),
        messages=[
            {"role": "system", "content": "Rewrite text in professional legal language. Keep meaning."},
            {"role": "user", "content": f"Goal: {goal}\n\nText:\n{text}"},
        ],
        temperature=0.2,
    )
    return resp.choices[0].message.content.strip()

