import ipaddress

from fastapi import Request

from app.core.config import Settings


def _is_ip_in_trusted_list(ip_str: str, trusted_entries: list[str]) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    for entry in trusted_entries:
        try:
            if "/" in entry:
                if addr in ipaddress.ip_network(entry, strict=False):
                    return True
            else:
                if addr == ipaddress.ip_address(entry):
                    return True
        except ValueError:
            continue
    return False


def extract_trusted_client_ip(request: Request, settings: Settings) -> str:
    """Return the real client IP while NEVER trusting arbitrary forwarded headers.

    `X-Forwarded-For` is inspected ONLY when the immediate peer (`request.client.host`)
    is explicitly listed in `TRUSTED_PROXY_IPS`.
    """
    peer_ip = request.client.host if request.client else "unknown"
    trusted = settings.trusted_proxy_ip_list
    if not trusted or peer_ip == "unknown" or not _is_ip_in_trusted_list(peer_ip, trusted):
        return peer_ip

    forwarded = request.headers.get("X-Forwarded-For", "")
    if not forwarded:
        return peer_ip

    # Walk right-to-left skipping trusted proxy hops; first untrusted valid IP is the client.
    candidates = [part.strip() for part in forwarded.split(",") if part.strip()]
    for candidate in reversed(candidates):
        try:
            ipaddress.ip_address(candidate)
        except ValueError:
            continue
        if not _is_ip_in_trusted_list(candidate, trusted):
            return candidate
    return peer_ip
