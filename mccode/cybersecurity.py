"""Local, permission-gated checks for systems the user is authorized to assess."""
from __future__ import annotations

import asyncio
import ipaddress
import shutil
import socket
import ssl
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx

COMMON_TCP_PORTS = (21, 22, 23, 25, 53, 80, 110, 143, 443, 445, 3306, 3389, 5432, 5900, 6379, 8080, 8443, 9200, 27017)
BLOCKED_METADATA = {ipaddress.ip_address("169.254.169.254"), ipaddress.ip_address("169.254.170.2")}


def tools_status() -> dict:
    """Report locally available test utilities without attempting to run them."""
    candidates = {
        "nmap": ("nmap", "nmap.exe"),
        "owasp_zap": ("zap", "zap.bat", "ZAP.exe"),
        "nuclei": ("nuclei", "nuclei.exe"),
        "testssl": ("testssl.sh", "testssl.cmd", "testssl.exe"),
    }
    found = {}
    for name, commands in candidates.items():
        path = next((shutil.which(command) for command in commands if shutil.which(command)), None)
        found[name] = {"available": bool(path), "path": path or ""}
    return {"tools": found, "built_in_baseline": True}


def _origin(raw: str) -> tuple[str, str, int, str]:
    value = str(raw or "").strip()
    if len(value) > 2048:
        raise ValueError("Target URL is too long.")
    parsed = urlsplit(value)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ValueError("Enter a full http:// or https:// URL for a system you own or are authorized to test.")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing usernames or passwords are not accepted.")
    if parsed.fragment:
        raise ValueError("Remove the URL fragment; it is not sent to the server.")
    try:
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    except ValueError as exc:
        raise ValueError("The target URL has an invalid port.") from exc
    host = parsed.hostname.encode("idna").decode("ascii").lower()
    if host in ("metadata.google.internal", "metadata", "metadata.google"):
        raise ValueError("Cloud metadata endpoints are not supported as scan targets.")
    try:
        literal_ip = ipaddress.ip_address(host)
    except ValueError:
        literal_ip = None
    if literal_ip and (not literal_ip.is_global or literal_ip in BLOCKED_METADATA):
        raise ValueError("Private, loopback, link-local, and reserved IP addresses cannot be scanned from this panel.")
    netloc = f"[{host}]" if ":" in host else host
    if port != (443 if parsed.scheme.lower() == "https" else 80):
        netloc += f":{port}"
    return parsed.scheme.lower(), host, port, f"{parsed.scheme.lower()}://{netloc}/"


async def _resolve(host: str, port: int) -> list[str]:
    try:
        records = await asyncio.to_thread(socket.getaddrinfo, host, port, 0, socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"DNS lookup failed: {exc}") from exc
    addresses = list(dict.fromkeys(record[4][0] for record in records))
    if not addresses:
        raise ValueError("The target did not resolve to an IP address.")
    if any(ipaddress.ip_address(address) in BLOCKED_METADATA for address in addresses):
        raise ValueError("Cloud metadata service addresses are not supported as scan targets.")
    if any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValueError("This hostname resolves to a private, loopback, link-local, or reserved address and cannot be scanned from this panel.")
    return addresses


def _certificate(host: str, port: int) -> dict:
    context = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=4) as raw:
        with context.wrap_socket(raw, server_hostname=host) as secured:
            cert = secured.getpeercert()
            expires = ssl.cert_time_to_seconds(cert["notAfter"]) if cert.get("notAfter") else None
            return {
                "tls_version": secured.version(),
                "expires_at": datetime.fromtimestamp(expires, timezone.utc).isoformat() if expires else "",
                "days_remaining": max(0, int((expires - datetime.now(timezone.utc).timestamp()) / 86400)) if expires else None,
                "issuer": ", ".join(f"{key}={value}" for group in cert.get("issuer", ()) for key, value in group),
            }


def _check(name: str, label: str, ok: bool, evidence: str, remediation: str, severity: str = "medium") -> dict:
    return {"id": name, "label": label, "status": "pass" if ok else "finding", "severity": "info" if ok else severity, "evidence": evidence, "remediation": remediation}


async def _port_open(host: str, port: int) -> dict:
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=0.65)
        writer.close()
        await writer.wait_closed()
        return {"port": port, "state": "open"}
    except (OSError, asyncio.TimeoutError):
        return {"port": port, "state": "closed_or_filtered"}


async def scan_origin(target: str, *, authorized: bool, check_ports: bool = False) -> dict:
    """Fetch one origin root and inspect its TLS/headers; optionally test common TCP ports.

    The HTTP part issues one GET to the origin root and does not follow redirects,
    submit forms, crawl links, or send attack payloads. Port probes only attempt TCP
    connection establishment and send no application data.
    """
    if not authorized:
        raise ValueError("Confirm that you own this system or have permission before scanning it.")
    scheme, host, port, url = _origin(target)
    addresses = await _resolve(host, port)
    checks = []
    response = None
    request_error = ""
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8.0), follow_redirects=False, trust_env=False, verify=True) as client:
            async with client.stream("GET", url, headers={"User-Agent": "McCode-Cybersecurity-Baseline/1.0", "Accept": "text/html,application/xhtml+xml,*/*;q=0.5"}) as streamed:
                response = httpx.Response(streamed.status_code, headers=streamed.headers, request=streamed.request)
    except (httpx.HTTPError, OSError) as exc:
        request_error = f"{type(exc).__name__}: {str(exc)[:240]}"

    if scheme != "https":
        checks.append(_check("https", "HTTPS enabled", False, "The supplied origin uses plain HTTP.", "Enable HTTPS and redirect HTTP traffic to HTTPS.", "high"))
    else:
        checks.append(_check("https", "HTTPS enabled", True, "The supplied origin uses HTTPS.", ""))

    cert = None
    cert_error = ""
    if scheme == "https":
        try:
            cert = await asyncio.to_thread(_certificate, host, port)
            expires_soon = cert.get("days_remaining") is not None and cert["days_remaining"] < 30
            checks.append(_check("tls", "TLS certificate", not expires_soon, f"{cert['tls_version']} · expires {cert['expires_at']} · {cert['days_remaining']} days remaining", "Renew the certificate before it expires." if expires_soon else ""))
        except (OSError, ssl.SSLError, ValueError) as exc:
            cert_error = f"{type(exc).__name__}: {str(exc)[:240]}"
            checks.append(_check("tls", "TLS certificate", False, cert_error, "Install a valid certificate and supported TLS configuration.", "high"))

    if response is None:
        checks.append(_check("http", "HTTP response", False, request_error or "The origin did not return an HTTP response.", "Confirm the host and port, then check that the service is reachable.", "high"))
        headers = {}
        status_code = None
        cookies = []
        location = ""
    else:
        headers = {key.lower(): value for key, value in response.headers.items()}
        status_code = response.status_code
        location = headers.get("location", "")[:512]
        cookies = response.headers.get_list("set-cookie")
        checks.append(_check("http", "HTTP response", status_code < 500, f"HTTP {status_code}" + (f" · redirect to {location}" if location else ""), "Resolve server errors and avoid exposing framework traces." if status_code >= 500 else "", "high"))

    if scheme == "https":
        checks.append(_check("hsts", "Strict-Transport-Security", bool(headers.get("strict-transport-security")), headers.get("strict-transport-security", "Header not present"), "Set HSTS after confirming all subdomains support HTTPS."))
    checks.append(_check("csp", "Content-Security-Policy", bool(headers.get("content-security-policy")), headers.get("content-security-policy", "Header not present"), "Add a restrictive Content-Security-Policy appropriate for the site."))
    checks.append(_check("nosniff", "X-Content-Type-Options", headers.get("x-content-type-options", "").lower() == "nosniff", headers.get("x-content-type-options", "Header not present"), "Set X-Content-Type-Options: nosniff."))
    framed = "frame-ancestors" in headers.get("content-security-policy", "").lower() or bool(headers.get("x-frame-options"))
    checks.append(_check("framing", "Clickjacking protection", framed, headers.get("x-frame-options") or ("CSP frame-ancestors directive present" if framed else "No frame restriction found"), "Set X-Frame-Options or a Content-Security-Policy frame-ancestors directive."))
    checks.append(_check("referrer", "Referrer-Policy", bool(headers.get("referrer-policy")), headers.get("referrer-policy", "Header not present"), "Set a deliberate Referrer-Policy, commonly strict-origin-when-cross-origin."))
    checks.append(_check("permissions", "Permissions-Policy", bool(headers.get("permissions-policy")), headers.get("permissions-policy", "Header not present"), "Restrict browser features that the site does not use."))
    if headers.get("server"):
        checks.append(_check("server_banner", "Server banner", False, headers["server"][:180], "Remove or minimize version-specific server banners.", "low"))
    if headers.get("x-powered-by"):
        checks.append(_check("powered_by", "Framework banner", False, headers["x-powered-by"][:180], "Remove X-Powered-By where practical.", "low"))
    for cookie in cookies:
        first = cookie.split(";", 1)[0].strip()
        name = first.split("=", 1)[0][:80]
        lower = cookie.lower()
        missing = [flag for flag, present in (("Secure", "secure" in lower), ("HttpOnly", "httponly" in lower), ("SameSite", "samesite=" in lower)) if not present]
        checks.append(_check("cookie:" + name, "Cookie flags · " + name, not missing, "Flags present" if not missing else "Missing " + ", ".join(missing), "Set Secure, HttpOnly, and an intentional SameSite value for session cookies.", "high"))

    port_results = []
    if check_ports:
        port_results = await asyncio.gather(*(_port_open(addresses[0], candidate) for candidate in COMMON_TCP_PORTS))
    findings = sum(item["status"] == "finding" for item in checks)
    return {
        "target": url,
        "host": host,
        "addresses": addresses,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "scope": "One origin-root HTTP GET; no redirect following, crawling, form submission, or attack payloads. TCP check uses connection-only probes against the listed common ports.",
        "http_status": status_code,
        "location": location,
        "request_error": request_error,
        "certificate": cert,
        "certificate_error": cert_error,
        "checks": checks,
        "port_scan_requested": bool(check_ports),
        "ports": port_results,
        "summary": {"checks": len(checks), "findings": findings, "passed": len(checks) - findings},
    }
