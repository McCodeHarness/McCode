# CyberSecurity workbench

**Tool id:** `cybersecurity`  
**Open it:** use `open_panel` with `panel="cybersecurity"`, or choose **Security review** in the McCode sidebar.

## What it is

CyberSecurity is McCode's authorized security-review workbench. It combines low-impact website checks, network inspection, local source review, encoding and hashing utilities, payload reference material, external security-tool detection, command drafting, and exportable assessment reports.

Use it only for systems the user owns or has explicit permission to test. The target confirmation checkbox is required before network actions. Private, loopback, link-local, cloud-metadata, and reserved network targets are rejected by the built-in network checks.

## Main areas

- **Overview:** quick actions, local security-tool inventory, and recent assessments.
- **Web:** homepage baseline, security headers, cookies, TLS summary, CORS, HTTP methods, security.txt, robots.txt, technology fingerprint, and one user-initiated HTTP request.
- **Network:** DNS lookup, TLS certificate details, connection-only TCP port checks, optional passive banners, and certificate-transparency subdomain search.
- **Source audit:** read-only heuristic scan of the selected project. It does not execute project code. Treat matches as leads and inspect the surrounding source before calling something a vulnerability.
- **Crypto & encoding:** local encoder/decoder, hashes, HMAC, JWT decode/verification, password-strength estimate, token generation, and hash-format identification.
- **Payloads:** copy-only reference strings for manual authorized testing. McCode does not fire these at a target.
- **External tools:** detects tools already on `PATH`, drafts reviewable commands, and can run a command only after the user confirms it in the UI. McCode does not install or silently invoke these tools.
- **Reports:** exports session results as JSON, Markdown, or HTML and keeps a small local assessment history.

## How to help the user use it

1. Open the panel and inspect the visible state before acting.
2. Ask for the exact target and confirm the user is authorized to test it. Do not invent a target.
3. Enter the target in **Target URL or host** and tick the ownership/permission box only when the user has clearly confirmed it.
4. Prefer the least invasive useful check first: Web baseline, DNS, TLS, or source audit.
5. Read the result panel before reporting. Quote the actual counts, evidence, and errors instead of assuming success.
6. For source audit, review findings in context. Static pattern matches can be false positives and a clean result is not a security certification.
7. For external tools, build the command first, inspect it with the user, and only then use the UI's explicit run confirmation if the user wants it executed.
8. Before exporting or copying a report, check that it does not include private local paths, secret values, or information the user does not want shared.

## Boundaries

- Built-in web checks do not crawl, log in, submit forms, brute force, exploit, or follow redirects.
- Port checks establish TCP connections only; they are not service exploitation or vulnerability verification.
- Payload reference entries and professional-tool commands are not proof of exploitability and must not be used outside the user's authorized scope.
- Do not use the workbench to attack third-party systems, evade controls, steal data, or hide activity. Defensive review, administration, and authorized testing only.
