from users.models import AuditLog


def log_action(request, action):
    AuditLog.objects.create(
        user=request.user if request.user.is_authenticated else None,
        action=action,
        ip_address=request.META.get("REMOTE_ADDR"),
    )
