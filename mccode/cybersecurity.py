"""Local, permission-gated checks for systems the user is authorized to assess.

The CyberSecurity workbench is deliberately low impact. Every network action
requires an explicit authorization flag, targets one validated public origin or
host, uses bounded timeouts/concurrency/response sizes, and never authenticates,
submits forms, follows redirects, or sends exploit payloads. Source review is
performed in the browser against files the user already selected.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import ipaddress
import os
import re
import socket
import ssl
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx

COMMON_TCP_PORTS = (
    21, 22, 23, 25, 53, 80, 110, 143, 443, 445, 465, 587, 993, 995, 1433, 1521,
    2049, 2375, 2376, 3000, 3306, 3389, 5432, 5601, 5672, 5900, 6379, 6443,
    8000, 8080, 8081, 8443, 8888, 9000, 9090, 9200, 9300, 11211, 27017, 27018,
)
SERVICE_NAMES = {
    21: "ftp", 22: "ssh", 23: "telnet", 25: "smtp", 53: "dns", 80: "http",
    110: "pop3", 143: "imap", 443: "https", 445: "smb", 465: "smtps",
    587: "submission", 993: "imaps", 995: "pop3s", 1433: "mssql", 1521: "oracle",
    2049: "nfs", 2375: "docker", 2376: "docker-tls", 3000: "dev-http",
    3306: "mysql", 3389: "rdp", 5432: "postgres", 5601: "kibana",
    5672: "amqp", 5900: "vnc", 6379: "redis", 6443: "kubernetes-api",
    8000: "http-alt", 8080: "http-proxy", 8081: "http-alt", 8443: "https-alt",
    8888: "http-alt", 9000: "app-http", 9090: "prometheus", 9200: "elasticsearch",
    9300: "elasticsearch-transport", 11211: "memcached", 27017: "mongodb",
    27018: "mongodb-shard",
}
BLOCKED_METADATA = {ipaddress.ip_address("169.254.169.254"), ipaddress.ip_address("169.254.170.2")}
METADATA_HOSTS = {"metadata.google.internal", "metadata", "metadata.google"}
MAX_PORTS = 128
MAX_BODY_BYTES = 131072
MAX_PREVIEW_CHARS = 6000
USER_AGENT = "McCode-CyberSecurity-Workbench/1.0"
HASH_ALGORITHMS = ("md5", "sha1", "sha224", "sha256", "sha384", "sha512", "sha3_256", "sha3_512", "blake2b", "blake2s")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def tools_status() -> dict:
    """Report locally available test utilities without attempting to run them."""
    candidates = {
        "nmap": ("nmap", "nmap.exe"),
        "owasp_zap": ("zap", "zap.bat", "zap.sh", "ZAP.exe"),
        "burp_suite": ("burpsuite", "burpsuite.exe", "burp"),
        "nuclei": ("nuclei", "nuclei.exe"),
        "nikto": ("nikto", "nikto.pl", "nikto.exe"),
        "testssl": ("testssl.sh", "testssl.cmd", "testssl.exe"),
        "sslscan": ("sslscan", "sslscan.exe"),
        "sqlmap": ("sqlmap", "sqlmap.py", "sqlmap.exe"),
        "gobuster": ("gobuster", "gobuster.exe"),
        "feroxbuster": ("feroxbuster", "feroxbuster.exe"),
        "ffuf": ("ffuf", "ffuf.exe"),
        "dirb": ("dirb", "dirb.exe"),
        "wfuzz": ("wfuzz", "wfuzz.exe"),
        "whatweb": ("whatweb", "whatweb.exe"),
        "wpscan": ("wpscan", "wpscan.exe"),
        "hydra": ("hydra", "hydra.exe"),
        "john": ("john", "john.exe"),
        "hashcat": ("hashcat", "hashcat.exe"),
        "masscan": ("masscan", "masscan.exe"),
        "amass": ("amass", "amass.exe"),
        "subfinder": ("subfinder", "subfinder.exe"),
        "httpx": ("httpx", "httpx.exe"),
        "naabu": ("naabu", "naabu.exe"),
        "dnsrecon": ("dnsrecon", "dnsrecon.exe"),
        "theharvester": ("theHarvester", "theharvester", "theHarvester.exe"),
        "enum4linux": ("enum4linux", "enum4linux-ng", "enum4linux.exe"),
        "smbclient": ("smbclient", "smbclient.exe"),
        "crackmapexec": ("crackmapexec", "netexec", "nxc", "crackmapexec.exe"),
        "responder": ("responder", "Responder.py", "responder.exe"),
        "metasploit": ("msfconsole", "msfconsole.exe"),
        "wireshark": ("wireshark", "wireshark.exe", "tshark", "tshark.exe"),
        "tcpdump": ("tcpdump", "tcpdump.exe"),
    }
    extensions = []
    for extension in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(os.pathsep):
        extension = extension.strip().lower()
        if extension:
            extensions.append(extension if extension.startswith(".") else "." + extension)
    executable_names = {}
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if not directory:
            continue
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    try:
                        if entry.is_file():
                            executable_names.setdefault(entry.name.lower(), os.path.join(directory, entry.name))
                    except OSError:
                        continue
        except OSError:
            continue

    def locate(command):
        command = command.lower()
        names = [command]
        if not os.path.splitext(command)[1]:
            names.extend(command + extension for extension in extensions)
        return next((executable_names[name] for name in names if name in executable_names), None)

    found = {}
    for name, commands in candidates.items():
        path = next((path for path in (locate(command) for command in commands) if path), None)
        found[name] = {"available": bool(path), "path": path or ""}
    return {"tools": found, "built_in_baseline": True, "checked_at": _now()}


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
    if host in METADATA_HOSTS:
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


def _host_target(raw: str) -> tuple[str, int | None]:
    """Accept a URL or bare hostname (optionally host:port) for non-HTTP tools."""
    value = str(raw or "").strip()
    if not value:
        raise ValueError("Enter a hostname or URL for a system you own or are authorized to test.")
    if len(value) > 2048:
        raise ValueError("Target is too long.")
    if "://" in value:
        parsed = urlsplit(value)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
            raise ValueError("Enter a hostname or an http:// or https:// URL.")
        if parsed.username or parsed.password:
            raise ValueError("URLs containing usernames or passwords are not accepted.")
        try:
            port = parsed.port
        except ValueError as exc:
            raise ValueError("The target has an invalid port.") from exc
        host = parsed.hostname
    else:
        if any(char in value for char in "/?#"):
            raise ValueError("Enter only a hostname, optionally followed by :port.")
        parsed = urlsplit("//" + value)
        if not parsed.hostname:
            raise ValueError("Enter a valid hostname.")
        try:
            port = parsed.port
        except ValueError as exc:
            raise ValueError("The target has an invalid port.") from exc
        host = parsed.hostname
    host = host.encode("idna").decode("ascii").lower()
    if host in METADATA_HOSTS:
        raise ValueError("Cloud metadata endpoints are not supported as scan targets.")
    try:
        literal_ip = ipaddress.ip_address(host)
    except ValueError:
        literal_ip = None
    if literal_ip and (not literal_ip.is_global or literal_ip in BLOCKED_METADATA):
        raise ValueError("Private, loopback, link-local, and reserved IP addresses cannot be scanned from this panel.")
    return host, port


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


def _name(parts) -> str:
    return ", ".join(f"{key}={value}" for group in parts or () for key, value in group)


def _certificate_details(host: str, port: int) -> dict:
    context = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=5) as raw:
        with context.wrap_socket(raw, server_hostname=host) as secured:
            cert = secured.getpeercert()
            der = secured.getpeercert(binary_form=True) or b""
            cipher = secured.cipher()
            not_before = cert.get("notBefore") if cert else None
            not_after = cert.get("notAfter") if cert else None
            expires = ssl.cert_time_to_seconds(not_after) if not_after else None
            starts = ssl.cert_time_to_seconds(not_before) if not_before else None
            san = [f"{kind}:{value}" for kind, value in (cert.get("subjectAltName", ()) if cert else ())]
            return {
                "tls_version": secured.version(),
                "cipher": {"name": cipher[0], "protocol": cipher[1], "bits": cipher[2]} if cipher else None,
                "subject": _name(cert.get("subject")) if cert else "",
                "issuer": _name(cert.get("issuer")) if cert else "",
                "serial_number": cert.get("serialNumber", "") if cert else "",
                "not_before": datetime.fromtimestamp(starts, timezone.utc).isoformat() if starts else "",
                "expires_at": datetime.fromtimestamp(expires, timezone.utc).isoformat() if expires else "",
                "days_remaining": max(0, int((expires - datetime.now(timezone.utc).timestamp()) / 86400)) if expires else None,
                "subject_alt_names": san,
                "ocsp": list(cert.get("OCSP", ())) if cert else [],
                "ca_issuers": list(cert.get("caIssuers", ())) if cert else [],
                "sha256_fingerprint": hashlib.sha256(der).hexdigest() if der else "",
            }


def _certificate(host: str, port: int) -> dict:
    """Backward-compatible summary used by the baseline scan."""
    details = _certificate_details(host, port)
    return {
        "tls_version": details["tls_version"],
        "expires_at": details["expires_at"],
        "days_remaining": details["days_remaining"],
        "issuer": details["issuer"],
    }


def _check(name: str, label: str, ok: bool, evidence: str, remediation: str, severity: str = "medium") -> dict:
    return {"id": name, "label": label, "status": "pass" if ok else "finding", "severity": "info" if ok else severity, "evidence": evidence, "remediation": remediation}


def _netloc(host: str, port: int, scheme: str) -> str:
    base = f"[{host}]" if ":" in host else host
    if port != (443 if scheme == "https" else 80):
        base += f":{port}"
    return base


async def _fetch(scheme: str, host: str, port: int, path: str = "/", method: str = "GET",
                headers: dict | None = None, *, max_bytes: int = MAX_BODY_BYTES,
                timeout: float = 8.0) -> dict:
    url = f"{scheme}://{_netloc(host, port, scheme)}{path}"
    request_headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    if headers:
        request_headers.update(headers)
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout), follow_redirects=False,
                                     trust_env=False, verify=True) as client:
            async with client.stream(method, url, headers=request_headers) as response:
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) >= max_bytes:
                        break
                elapsed = int((time.perf_counter() - started) * 1000)
                return {
                    "url": url,
                    "status_code": response.status_code,
                    "reason": response.reason_phrase,
                    "headers": {key.lower(): value for key, value in response.headers.items()},
                    "set_cookies": response.headers.get_list("set-cookie"),
                    "body": bytes(body),
                    "truncated": len(body) >= max_bytes,
                    "elapsed_ms": elapsed,
                    "error": "",
                }
    except (httpx.HTTPError, OSError) as exc:
        return {
            "url": url, "status_code": None, "reason": "", "headers": {},
            "set_cookies": [], "body": b"", "truncated": False,
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "error": f"{type(exc).__name__}: {str(exc)[:240]}",
        }


def _safe_path(raw: str) -> str:
    path = str(raw or "/").strip() or "/"
    if len(path) > 2048:
        raise ValueError("Request path is too long.")
    if any(char in path for char in ("\r", "\n", "\x00")):
        raise ValueError("Request path contains invalid characters.")
    if not path.startswith("/"):
        path = "/" + path
    if path.startswith("//"):
        raise ValueError("Request path must start with a single slash.")
    return path


def _safe_headers(raw) -> dict:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("Headers must be a JSON object of names and values.")
    if len(raw) > 20:
        raise ValueError("At most 20 custom headers may be sent.")
    blocked = {"host", "content-length", "connection", "transfer-encoding", "upgrade", "proxy-connection"}
    cleaned = {}
    for name, value in raw.items():
        key = str(name).strip()
        if not re.fullmatch(r"[A-Za-z0-9-]{1,64}", key) or key.lower() in blocked:
            raise ValueError(f"Header name is not allowed: {key[:64]}")
        text = str(value)
        if len(text) > 512 or any(char in text for char in ("\r", "\n", "\x00")):
            raise ValueError(f"Header value is invalid for {key}.")
        cleaned[key] = text
    return cleaned


def _ports(raw, default=COMMON_TCP_PORTS) -> list[int]:
    if raw is None or raw == "":
        return list(default)
    if isinstance(raw, str):
        values = [part.strip() for part in raw.split(",") if part.strip()]
    elif isinstance(raw, (list, tuple)):
        values = list(raw)
    else:
        raise ValueError("Ports must be a comma-separated string or a list.")
    if len(values) > MAX_PORTS:
        raise ValueError(f"At most {MAX_PORTS} ports can be checked at once.")
    ports = []
    for value in values:
        try:
            port = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid TCP port: {str(value)[:32]}") from exc
        if port < 1 or port > 65535:
            raise ValueError(f"TCP port out of range: {port}")
        if port not in ports:
            ports.append(port)
    if not ports:
        raise ValueError("Enter at least one TCP port.")
    return ports


async def _port_open(host: str, port: int, *, banner: bool = False, timeout: float = 0.8) -> dict:
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=timeout)
        result = {"port": port, "state": "open", "service": SERVICE_NAMES.get(port, "")}
        if banner:
            try:
                data = await asyncio.wait_for(reader.read(256), timeout=0.9)
                text = data.decode("utf-8", "replace").strip()
                result["banner"] = "".join(char for char in text if char.isprintable() or char in "\t")[:240]
            except (OSError, asyncio.TimeoutError):
                result["banner"] = ""
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass
        return result
    except (OSError, asyncio.TimeoutError):
        return {"port": port, "state": "closed_or_filtered", "service": SERVICE_NAMES.get(port, "")}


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
            async with client.stream("GET", url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,*/*;q=0.5"}) as streamed:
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
    checks.append(_check("coop", "Cross-Origin-Opener-Policy", bool(headers.get("cross-origin-opener-policy")), headers.get("cross-origin-opener-policy", "Header not present"), "Consider Cross-Origin-Opener-Policy: same-origin for cross-origin isolation.", "low"))
    checks.append(_check("corp", "Cross-Origin-Resource-Policy", bool(headers.get("cross-origin-resource-policy")), headers.get("cross-origin-resource-policy", "Header not present"), "Consider Cross-Origin-Resource-Policy to control which origins may embed resources.", "low"))
    checks.append(_check("cache", "Cache-Control", bool(headers.get("cache-control")), headers.get("cache-control", "Header not present"), "Set an explicit Cache-Control policy, especially for authenticated responses.", "low"))
    if headers.get("server"):
        checks.append(_check("server_banner", "Server banner", False, headers["server"][:180], "Remove or minimize version-specific server banners.", "low"))
    if headers.get("x-powered-by"):
        checks.append(_check("powered_by", "Framework banner", False, headers["x-powered-by"][:180], "Remove X-Powered-By where practical.", "low"))
    if headers.get("x-aspnet-version"):
        checks.append(_check("aspnet_banner", "ASP.NET version banner", False, headers["x-aspnet-version"][:180], "Disable the X-AspNet-Version header in production.", "low"))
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
        "checked_at": _now(),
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


async def dns_lookup(target: str, *, authorized: bool) -> dict:
    if not authorized:
        raise ValueError("Confirm that you own this system or have permission before looking it up.")
    host, port = _host_target(target)
    addresses = await _resolve(host, port or 443)
    records = []
    for address in addresses:
        reverse = ""
        try:
            reverse = (await asyncio.to_thread(socket.gethostbyaddr, address))[0]
        except OSError:
            pass
        records.append({"address": address, "family": "IPv6" if ":" in address else "IPv4", "reverse": reverse})
    return {"host": host, "records": records, "checked_at": _now()}


async def tls_inspect(target: str, *, authorized: bool) -> dict:
    if not authorized:
        raise ValueError("Confirm that you own this system or have permission before inspecting it.")
    host, port = _host_target(target)
    port = port or 443
    await _resolve(host, port)
    try:
        details = await asyncio.to_thread(_certificate_details, host, port)
    except (OSError, ssl.SSLError, ValueError) as exc:
        raise ValueError(f"TLS inspection failed: {type(exc).__name__}: {str(exc)[:200]}") from exc
    return {"host": host, "port": port, "certificate": details, "checked_at": _now()}


async def http_probe(target: str, *, authorized: bool, path: str = "/", method: str = "GET",
                     headers: dict | None = None) -> dict:
    if not authorized:
        raise ValueError("Confirm that you own this system or have permission before sending requests.")
    scheme, host, port, _ = _origin(target)
    safe_path = _safe_path(path)
    verb = str(method or "GET").upper()
    if verb not in ("GET", "HEAD", "OPTIONS"):
        raise ValueError("Only GET, HEAD, and OPTIONS requests are available from this workbench.")
    safe_headers = _safe_headers(headers)
    result = await _fetch(scheme, host, port, safe_path, verb, safe_headers)
    body = result.pop("body")
    result["body_preview"] = body.decode("utf-8", "replace")[:MAX_PREVIEW_CHARS]
    result["body_bytes"] = len(body)
    result["path"] = safe_path
    result["method"] = verb
    result["scope"] = "One user-initiated safe HTTP request. Redirects are not followed; no forms or attack payloads are submitted."
    return result


async def cors_check(target: str, *, authorized: bool, origin: str = "https://example.com") -> dict:
    if not authorized:
        raise ValueError("Confirm that you own this system or have permission before checking CORS.")
    scheme, host, port, _ = _origin(target)
    origin_value = str(origin or "").strip()
    if len(origin_value) > 512 or any(char in origin_value for char in ("\r", "\n", "\x00")):
        raise ValueError("Origin is invalid.")
    if origin_value.lower() == "null":
        origin_header = "null"
    else:
        parsed = urlsplit(origin_value)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Origin must be an http:// or https:// origin, or the literal null.")
        if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
            raise ValueError("Origin must not include a path, query, or fragment.")
        origin_host = parsed.hostname.encode("idna").decode("ascii").lower()
        origin_port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
        origin_header = f"{parsed.scheme.lower()}://{_netloc(origin_host, origin_port, parsed.scheme.lower())}"
    get_result = await _fetch(scheme, host, port, "/", "GET", {"Origin": origin_header})
    preflight = await _fetch(scheme, host, port, "/", "OPTIONS", {
        "Origin": origin_header,
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "content-type",
    })
    headers = get_result["headers"]
    acao = headers.get("access-control-allow-origin", "")
    acac = headers.get("access-control-allow-credentials", "")
    checks = []
    if not acao:
        checks.append(_check("cors-none", "CORS response header", True, "No Access-Control-Allow-Origin header; cross-origin reads are not granted by CORS.", ""))
    elif acao == "*":
        checks.append(_check("cors-wildcard", "Wildcard CORS", True, "Access-Control-Allow-Origin: *", "Use explicit origins when responses contain non-public data."))
        if acac.lower() == "true":
            checks.append(_check("cors-wildcard-credentials", "Wildcard with credentials", False, "ACAO is * while credentials are allowed; browsers reject this combination.", "Reflect a specific trusted origin when credentials are required.", "medium"))
    elif acao == origin_header:
        checks.append(_check("cors-reflects", "Origin reflection", acac.lower() != "true", f"The supplied origin is reflected: {acao}" + (" with credentials" if acac.lower() == "true" else ""), "Confirm the origin is on a strict allowlist; reflecting arbitrary origins with credentials can expose user data.", "high" if acac.lower() == "true" else "low"))
    elif acao == "null":
        checks.append(_check("cors-null", "Null origin allowed", False, "Access-Control-Allow-Origin: null", "Avoid trusting the null origin unless sandboxed documents are an intended use case.", "low"))
    else:
        checks.append(_check("cors-explicit", "Explicit CORS origin", True, f"Access-Control-Allow-Origin: {acao}", ""))
    if get_result["error"]:
        checks.append(_check("cors-request", "CORS probe request", False, get_result["error"], "Check that the origin is reachable.", "high"))
    return {
        "target": get_result["url"],
        "origin_tested": origin_header,
        "status_code": get_result["status_code"],
        "acao": acao,
        "acac": acac,
        "vary": headers.get("vary", ""),
        "preflight": {
            "status_code": preflight["status_code"],
            "allow_origin": preflight["headers"].get("access-control-allow-origin", ""),
            "allow_methods": preflight["headers"].get("access-control-allow-methods", ""),
            "allow_headers": preflight["headers"].get("access-control-allow-headers", ""),
            "max_age": preflight["headers"].get("access-control-max-age", ""),
            "error": preflight["error"],
        },
        "checks": checks,
        "checked_at": _now(),
    }


async def methods_check(target: str, *, authorized: bool) -> dict:
    if not authorized:
        raise ValueError("Confirm that you own this system or have permission before checking methods.")
    scheme, host, port, _ = _origin(target)
    result = await _fetch(scheme, host, port, "/", "OPTIONS", {"Access-Control-Request-Method": "GET"})
    allow_raw = result["headers"].get("allow", "") or result["headers"].get("public", "")
    methods = [item.strip().upper() for item in allow_raw.split(",") if item.strip()]
    risky = [method for method in methods if method in ("PUT", "DELETE", "TRACE", "TRACK", "CONNECT", "PATCH")]
    checks = [
        _check("options", "OPTIONS method", result["status_code"] is not None and result["status_code"] < 400,
               f"HTTP {result['status_code']}" if result["status_code"] is not None else result["error"],
               "Allow OPTIONS only where cross-origin preflight or diagnostics require it.", "low"),
        _check("risky-methods", "Potentially risky methods advertised", not risky,
               "Advertised: " + ", ".join(methods) if methods else "No Allow header returned",
               "Disable methods the application does not use, especially TRACE/TRACK and unrestricted PUT/DELETE.", "medium"),
    ]
    return {
        "target": result["url"], "status_code": result["status_code"],
        "allow": methods, "allow_raw": allow_raw,
        "server": result["headers"].get("server", ""),
        "checks": checks, "error": result["error"], "checked_at": _now(),
    }


def _parse_fields(text: str) -> dict:
    fields = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        name, _, value = stripped.partition(":")
        key = name.strip().lower()
        if not re.fullmatch(r"[a-z0-9-]{1,64}", key):
            continue
        fields.setdefault(key, []).append(value.strip()[:1000])
    return fields


async def security_txt(target: str, *, authorized: bool) -> dict:
    if not authorized:
        raise ValueError("Confirm that you own this system or have permission before fetching security.txt.")
    scheme, host, port, _ = _origin(target)
    result = await _fetch(scheme, host, port, "/.well-known/security.txt", "GET", {"Accept": "text/plain"})
    source = "/.well-known/security.txt"
    if result["status_code"] is None or result["status_code"] >= 400:
        fallback = await _fetch(scheme, host, port, "/security.txt", "GET", {"Accept": "text/plain"})
        if fallback["status_code"] is not None and fallback["status_code"] < 400:
            result, source = fallback, "/security.txt"
    present = result["status_code"] is not None and result["status_code"] < 400
    text = result["body"].decode("utf-8", "replace") if present else ""
    return {
        "target": result["url"], "present": present, "source": source if present else "",
        "status_code": result["status_code"], "fields": _parse_fields(text) if present else {},
        "raw": text[:12000], "error": result["error"], "checked_at": _now(),
    }


async def robots_txt(target: str, *, authorized: bool) -> dict:
    if not authorized:
        raise ValueError("Confirm that you own this system or have permission before fetching robots.txt.")
    scheme, host, port, _ = _origin(target)
    result = await _fetch(scheme, host, port, "/robots.txt", "GET", {"Accept": "text/plain"})
    present = result["status_code"] is not None and result["status_code"] < 400
    text = result["body"].decode("utf-8", "replace") if present else ""
    groups = []
    sitemaps = []
    current = None
    for line in text.splitlines():
        stripped = line.split("#", 1)[0].strip()
        if not stripped or ":" not in stripped:
            continue
        name, _, value = stripped.partition(":")
        key, val = name.strip().lower(), value.strip()
        if key == "user-agent":
            if current is None or current["rules"]:
                current = {"user_agents": [], "rules": []}
                groups.append(current)
            current["user_agents"].append(val[:200])
        elif key in ("allow", "disallow", "crawl-delay") and current is not None:
            current["rules"].append({"directive": key, "path": val[:500]})
        elif key == "sitemap":
            sitemaps.append(val[:1000])
    return {
        "target": result["url"], "present": present, "status_code": result["status_code"],
        "groups": groups[:50], "sitemaps": sitemaps[:50],
        "raw": text[:12000], "error": result["error"], "checked_at": _now(),
    }


TECH_SIGNATURES = (
    ("WordPress", "cms", re.compile(r"wp-(?:content|includes|json)|wordpress", re.I)),
    ("Drupal", "cms", re.compile(r"drupal|/sites/default/", re.I)),
    ("Joomla", "cms", re.compile(r"joomla|/media/system/js/", re.I)),
    ("Ghost", "cms", re.compile(r"ghost(?:\.io|-theme)|content=\"ghost", re.I)),
    ("Next.js", "framework", re.compile(r"__NEXT_DATA__|_next/static", re.I)),
    ("Nuxt", "framework", re.compile(r"__NUXT__|_nuxt/", re.I)),
    ("React", "library", re.compile(r"data-reactroot|react(?:-dom)?(?:\.production)?(?:\.min)?\.js", re.I)),
    ("Angular", "framework", re.compile(r"ng-version|ng-app|angular(?:\.min)?\.js", re.I)),
    ("Vue.js", "framework", re.compile(r"data-v-[a-f0-9]{6,}|vue(?:\.runtime)?(?:\.min)?\.js", re.I)),
    ("jQuery", "library", re.compile(r"jquery(?:-\d|\.min|\.js)", re.I)),
    ("Bootstrap", "library", re.compile(r"bootstrap(?:\.bundle)?(?:\.min)?\.(?:css|js)", re.I)),
    ("Tailwind CSS", "library", re.compile(r"tailwind(?:css)?(?:\.min)?\.(?:css|js)", re.I)),
    ("Laravel", "framework", re.compile(r"laravel_session|laravel", re.I)),
    ("Django", "framework", re.compile(r"csrftoken|django", re.I)),
    ("Ruby on Rails", "framework", re.compile(r"csrf-param|csrf-token|_rails", re.I)),
    ("ASP.NET", "framework", re.compile(r"asp\.net|__viewstate|asp\.net_sessionid", re.I)),
    ("PHP", "language", re.compile(r"phpsessid|x-powered-by:\s*php", re.I)),
    ("Express", "framework", re.compile(r"x-powered-by:\s*express", re.I)),
    ("nginx", "server", re.compile(r"nginx", re.I)),
    ("Apache", "server", re.compile(r"apache", re.I)),
    ("Cloudflare", "cdn", re.compile(r"cloudflare|cf-ray", re.I)),
    ("Amazon CloudFront", "cdn", re.compile(r"cloudfront", re.I)),
    ("Google Cloud", "hosting", re.compile(r"google frontend|gws|gfe", re.I)),
    ("Vercel", "hosting", re.compile(r"vercel", re.I)),
    ("Netlify", "hosting", re.compile(r"netlify", re.I)),
)


async def fingerprint(target: str, *, authorized: bool) -> dict:
    if not authorized:
        raise ValueError("Confirm that you own this system or have permission before fingerprinting it.")
    scheme, host, port, _ = _origin(target)
    result = await _fetch(scheme, host, port, "/", "GET", {"Accept": "text/html,application/xhtml+xml,*/*;q=0.5"})
    if result["status_code"] is None:
        raise ValueError(result["error"] or "The origin did not return an HTTP response.")
    headers = result["headers"]
    body = result["body"].decode("utf-8", "replace")
    haystack = "\n".join(f"{key}: {value}" for key, value in headers.items()) + "\n" + "\n".join(result["set_cookies"]) + "\n" + body[:200000]
    technologies = []
    for name, category, pattern in TECH_SIGNATURES:
        match = pattern.search(haystack)
        if match:
            technologies.append({"name": name, "category": category, "evidence": match.group(0)[:120], "confidence": "medium"})
    generator = re.search(r"<meta[^>]+name=[\"']generator[\"'][^>]+content=[\"']([^\"']+)[\"']", body, re.I)
    if generator:
        technologies.append({"name": generator.group(1)[:120], "category": "generator", "evidence": "meta generator", "confidence": "high"})
    if headers.get("server"):
        technologies.append({"name": headers["server"][:120], "category": "server-header", "evidence": "Server header", "confidence": "high"})
    if headers.get("x-powered-by"):
        technologies.append({"name": headers["x-powered-by"][:120], "category": "powered-by", "evidence": "X-Powered-By header", "confidence": "high"})
    seen = set()
    unique = []
    for item in technologies:
        key = (item["name"].lower(), item["category"])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return {
        "target": result["url"], "status_code": result["status_code"],
        "technologies": unique, "headers": headers,
        "cookies": [cookie.split(";", 1)[0][:200] for cookie in result["set_cookies"]],
        "elapsed_ms": result["elapsed_ms"], "checked_at": _now(),
    }


async def port_scan(target: str, *, authorized: bool, ports=None, banners: bool = False) -> dict:
    if not authorized:
        raise ValueError("Confirm that you own this system or have permission before scanning ports.")
    host, _ = _host_target(target)
    selected = _ports(ports)
    addresses = await _resolve(host, 443)
    semaphore = asyncio.Semaphore(64)

    async def probe(port: int) -> dict:
        async with semaphore:
            return await _port_open(addresses[0], port, banner=bool(banners), timeout=0.9)

    results = await asyncio.gather(*(probe(port) for port in selected))
    open_ports = [item for item in results if item["state"] == "open"]
    return {
        "host": host, "address": addresses[0], "ports": results,
        "open_count": len(open_ports), "checked_count": len(results),
        "banners_requested": bool(banners),
        "scope": "TCP connect probes only. No application payloads are sent; banners are optional passive reads.",
        "checked_at": _now(),
    }


async def ct_subdomains(target: str, *, authorized: bool) -> dict:
    if not authorized:
        raise ValueError("Confirm that you own this system or have permission before querying certificate logs.")
    host, _ = _host_target(target)
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("Certificate-transparency search needs a domain name, not an IP address.")
    domain = host[2:] if host.startswith("*.") else host
    if len(domain) > 253 or not re.fullmatch(r"(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", domain):
        raise ValueError("Enter a valid public domain name for certificate-transparency search.")
    params = {"q": f"%.{domain}", "output": "json"}
    body = bytearray()
    status_code = None
    error = ""
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0), follow_redirects=True, trust_env=False) as client:
            async with client.stream("GET", "https://crt.sh/", params=params, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}) as response:
                status_code = response.status_code
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) >= 2_000_000:
                        break
    except (httpx.HTTPError, OSError) as exc:
        error = f"{type(exc).__name__}: {str(exc)[:240]}"
    names = set()
    if status_code == 200 and body:
        try:
            import json
            records = json.loads(bytes(body).decode("utf-8", "replace"))
            for record in records if isinstance(records, list) else []:
                for name in str(record.get("name_value", "")).splitlines():
                    candidate = name.strip().lower().lstrip("*.")
                    if candidate and (candidate == domain or candidate.endswith("." + domain)) and len(candidate) <= 253:
                        names.add(candidate)
        except (ValueError, AttributeError) as exc:
            error = f"Could not parse certificate-transparency response: {str(exc)[:160]}"
    elif status_code is not None and status_code != 200:
        error = f"crt.sh returned HTTP {status_code}"
    return {
        "domain": domain, "subdomains": sorted(names)[:500], "count": len(names),
        "source": "crt.sh certificate-transparency search", "status_code": status_code,
        "error": error, "checked_at": _now(),
    }


def hash_text(text: str, algorithm: str = "sha256") -> dict:
    algo = str(algorithm or "sha256").lower()
    if algo not in HASH_ALGORITHMS:
        raise ValueError("Unsupported hash algorithm. Choose one of: " + ", ".join(HASH_ALGORITHMS))
    data = str(text or "").encode("utf-8")
    if len(data) > 2_000_000:
        raise ValueError("Hash input is limited to 2 MB of UTF-8 text.")
    digest = hashlib.new(algo, data).digest()
    return {
        "algorithm": algo,
        "hex": digest.hex(),
        "base64": base64.b64encode(digest).decode("ascii"),
        "input_bytes": len(data),
    }