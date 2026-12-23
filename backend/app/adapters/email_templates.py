import html


def _wrap_html(title: str, intro: str, body_html: str, action_url: str | None = None, action_label: str | None = None) -> str:
    safe_title = html.escape(title)
    safe_intro = html.escape(intro)
    button = ""
    if action_url and action_label:
        safe_url = html.escape(action_url, quote=True)
        safe_label = html.escape(action_label)
        button = (
            f'<p style="margin:24px 0;">'
            f'<a href="{safe_url}" '
            f'style="display:inline-block;background:#0f2942;color:#ffffff;text-decoration:none;'
            f'padding:12px 22px;border-radius:8px;font-weight:600;font-size:14px;">'
            f'{safe_label}</a></p>'
            f'<p style="font-size:12px;color:#64748b;word-break:break-all;">'
            f'If the button does not work, copy this link:<br>{safe_url}</p>'
        )
    return (
        "<!doctype html><html><body style=\"margin:0;padding:24px;background:#f8fafc;"
        "font-family:Inter,Arial,sans-serif;color:#0f172a;\">"
        "<div style=\"max-width:560px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;"
        "border-radius:12px;padding:32px;\">"
        "<div style=\"font-size:18px;font-weight:700;color:#0f2942;margin-bottom:20px;\">"
        "AcademicConnect</div>"
        f"<h1 style=\"font-size:20px;margin:0 0 12px;color:#0b1f33;\">{safe_title}</h1>"
        f"<p style=\"font-size:14px;line-height:1.6;color:#334155;\">{safe_intro}</p>"
        f"{body_html}{button}"
        "<hr style=\"border:none;border-top:1px solid #e2e8f0;margin:28px 0 16px;\">"
        "<p style=\"font-size:12px;color:#94a3b8;margin:0;\">"
        "The Right Expertise. The Right Institution. One Connection.</p>"
        "</div></body></html>"
    )


def render_email_verification(full_name: str, verify_url: str, expires_hours: int) -> tuple[str, str, str]:
    subject = "Verify your AcademicConnect email address"
    text_body = (
        f"Hello {full_name},\n\n"
        f"Please verify your email address for AcademicConnect using this link:\n"
        f"{verify_url}\n\n"
        f"This link expires in {expires_hours} hours.\n"
        f"If you did not create an account, you can safely ignore this email."
    )
    html_body = _wrap_html(
        title="Verify your email address",
        intro=f"Hello {full_name}, confirm your email address to unlock applications, invitations, document uploads, and requirement publishing on AcademicConnect.",
        body_html=f'<p style="font-size:13px;color:#475569;">This link expires in {int(expires_hours)} hours.</p>',
        action_url=verify_url,
        action_label="Verify email",
    )
    return subject, text_body, html_body


def render_password_reset(full_name: str, reset_url: str, expires_minutes: int) -> tuple[str, str, str]:
    subject = "Reset your AcademicConnect password"
    text_body = (
        f"Hello {full_name},\n\n"
        f"A password reset was requested for your AcademicConnect account.\n"
        f"Reset link: {reset_url}\n\n"
        f"This link expires in {expires_minutes} minutes.\n"
        f"If you did not request this, you can safely ignore this email."
    )
    html_body = _wrap_html(
        title="Reset your password",
        intro=f"Hello {full_name}, we received a request to reset your AcademicConnect password.",
        body_html=f'<p style="font-size:13px;color:#475569;">This one-time link expires in {int(expires_minutes)} minutes. If you did not request this, no action is needed.</p>',
        action_url=reset_url,
        action_label="Reset password",
    )
    return subject, text_body, html_body


def render_security_alert(full_name: str, event_title: str, detail: str) -> tuple[str, str, str]:
    subject = f"AcademicConnect security alert: {event_title}"
    text_body = (
        f"Hello {full_name},\n\n"
        f"{event_title}\n"
        f"{detail}\n\n"
        f"If you did not perform this action, please reset your password immediately."
    )
    html_body = _wrap_html(
        title=event_title,
        intro=f"Hello {full_name}, {detail}",
        body_html='<p style="font-size:13px;color:#b91c1c;">If you did not perform this action, reset your password immediately.</p>',
    )
    return subject, text_body, html_body


def render_notification_email(title: str, body: str) -> tuple[str, str, str]:
    subject = f"AcademicConnect: {title}"
    text_body = f"{title}\n\n{body}\n\nSign in to AcademicConnect to view details."
    html_body = _wrap_html(
        title=title,
        intro=body,
        body_html="",
    )
    return subject, text_body, html_body
