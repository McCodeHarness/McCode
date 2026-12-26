"""Color and design-system utilities for McCode²."""
from __future__ import annotations

import colorsys
import json
import math
import re
import time
from pathlib import Path

from PIL import Image

HEX_RE = re.compile(r'#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b')
RGB_RE = re.compile(r'rgba?\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)(?:\s*,\s*([\d.]+)\s*)?\)', re.I)


def clamp(value, lo=0, hi=255):
    return max(lo, min(hi, value))


def parse_color(value):
    """Parse #rgb/#rrggbb/#rrggbbaa or rgb()/rgba() into RGBA 0-255 ints."""
    if isinstance(value, (tuple, list)) and len(value) in (3, 4):
        rgb = [int(clamp(round(float(x)))) for x in value[:3]]
        alpha = value[3] if len(value) == 4 else 255
        alpha = int(round(float(alpha) * 255)) if isinstance(alpha, float) and alpha <= 1 else int(clamp(round(float(alpha))))
        return (*rgb, clamp(alpha))
    text = str(value or '').strip()
    if HEX_RE.fullmatch(text):
        h = text.lstrip('#')
        if len(h) in (3, 4):
            h = ''.join(c * 2 for c in h)
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        a = int(h[6:8], 16) if len(h) == 8 else 255
        return r, g, b, a
    match = RGB_RE.fullmatch(text)
    if match:
        r, g, b = [int(clamp(round(float(match.group(i))))) for i in (1, 2, 3)]
        alpha = match.group(4)
        a = int(round(float(alpha) * 255)) if alpha is not None and float(alpha) <= 1 else int(clamp(round(float(alpha or 255))))
        return r, g, b, a
    raise ValueError('Color must be hex (#rgb/#rrggbb/#rrggbbaa) or rgb()/rgba()')


def hex_color(rgba, include_alpha=False):
    r, g, b, a = rgba
    if include_alpha and a != 255:
        return f'#{r:02x}{g:02x}{b:02x}{a:02x}'
    return f'#{r:02x}{g:02x}{b:02x}'


def _linear(channel):
    c = channel / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgba):
    r, g, b, _ = rgba
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def contrast_ratio(foreground, background):
    first = luminance(parse_color(foreground))
    second = luminance(parse_color(background))
    light, dark = max(first, second), min(first, second)
    return round((light + 0.05) / (dark + 0.05), 3)


def _oklch(rgba):
    # Björn Ottosson OKLab/OKLCH matrices. This is a practical conversion, not
    # a color-managed rendering pipeline.
    r, g, b, _ = rgba
    r, g, b = _linear(r), _linear(g), _linear(b)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = math.copysign(abs(l) ** (1 / 3), l), math.copysign(abs(m) ** (1 / 3), m), math.copysign(abs(s) ** (1 / 3), s)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    A = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    B = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    C = math.sqrt(A * A + B * B)
    H = math.degrees(math.atan2(B, A)) % 360
    return round(L, 4), round(C, 4), round(H, 2)


def convert(value):
    rgba = parse_color(value)
    r, g, b, a = rgba
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    hv, sv, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    ol, oc, oh = _oklch(rgba)
    return {
        'input': str(value), 'hex': hex_color(rgba), 'hex_alpha': hex_color(rgba, True),
        'rgb': {'r': r, 'g': g, 'b': b, 'a': a},
        'css_rgb': f'rgb({r} {g} {b}' + (f' / {a / 255:.3f}' if a != 255 else '') + ')',
        'hsl': {'h': round(h * 360, 2), 's': round(s * 100, 2), 'l': round(l * 100, 2)},
        'css_hsl': f'hsl({h * 360:.2f} {s * 100:.2f}% {l * 100:.2f}%)',
        'hsv': {'h': round(hv * 360, 2), 's': round(sv * 100, 2), 'v': round(v * 100, 2)},
        'oklch': {'l': ol, 'c': oc, 'h': oh},
        'css_oklch': f'oklch({ol} {oc} {oh})',
        'luminance': round(luminance(rgba), 6),
    }


def contrast(foreground, background):
    ratio = contrast_ratio(foreground, background)
    return {'ratio': ratio, 'aa_normal': ratio >= 4.5, 'aaa_normal': ratio >= 7,
            'aa_large': ratio >= 3, 'aaa_large': ratio >= 4.5,
            'foreground': convert(foreground), 'background': convert(background)}


def mix(a, b, amount):
    ca, cb = parse_color(a), parse_color(b)
    return tuple(int(clamp(round(ca[i] * (1 - amount) + cb[i] * amount))) for i in range(4))


def scale(seed, steps=9):
    rgba = parse_color(seed)
    rows = []
    for index in range(steps):
        t = index / (steps - 1) if steps > 1 else 0
        if t < .5:
            color = mix('#ffffff', rgba, t * 2)
        else:
            color = mix(rgba, '#000000', (t - .5) * 2)
        rows.append({'step': index + 1, 'hex': hex_color(color), 'contrast_white': contrast_ratio(color, '#ffffff'),
                     'contrast_black': contrast_ratio(color, '#000000')})
    return rows


def gradient(seed, steps=7, target='#000000'):
    seed = parse_color(seed)
    return [hex_color(mix(seed, target, i / max(1, steps - 1))) for i in range(steps)]


def extract_palette(image_path, count=6):
    path = Path(image_path)
    if not path.is_file():
        raise ValueError('Image file does not exist')
    count = max(1, min(16, int(count)))
    with Image.open(path) as image:
        image = image.convert('RGB')
        image.thumbnail((320, 320))
        quantized = image.quantize(colors=min(256, max(16, count * 4)), method=Image.Quantize.MEDIANCUT)
        palette = quantized.getpalette() or []
        counts = sorted(quantized.getcolors() or [], reverse=True)
    rows = []
    total = sum(n for n, _ in counts) or 1
    for frequency, index in counts:
        base = int(index) * 3
        rgb = tuple(palette[base:base + 3])
        if len(rgb) < 3:
            continue
        rgba = (*rgb, 255)
        item = {'hex': hex_color(rgba), 'rgb': {'r': rgb[0], 'g': rgb[1], 'b': rgb[2]},
                'share': round(frequency / total, 4), 'luminance': round(luminance(rgba), 4)}
        if all(sum((rgb[i] - parse_color(existing['hex'])[i]) ** 2 for i in range(3)) > 24 ** 2 for existing in rows):
            rows.append(item)
        if len(rows) >= count:
            break
    return {'image': str(path), 'colors': rows}


def export_tokens(colors, fmt='css', prefix='mc'):
    values = []
    for index, item in enumerate(colors, 1):
        color = item.get('hex') if isinstance(item, dict) else str(item)
        parse_color(color)
        values.append((f'{prefix}-{index}', hex_color(parse_color(color))))
    if fmt == 'css':
        return ':root {\n' + '\n'.join(f'  --{name}: {color};' for name, color in values) + '\n}'
    if fmt == 'scss':
        return '\n'.join(f'${name}: {color};' for name, color in values)
    if fmt == 'tailwind':
        return 'module.exports = {theme: {extend: {colors: ' + json.dumps({name: color for name, color in values}, indent=2) + '}}}'
    if fmt == 'json':
        return json.dumps({name: color for name, color in values}, indent=2)
    raise ValueError('fmt must be css, scss, tailwind or json')


def _distance(a, b):
    ca, cb = parse_color(a), parse_color(b)
    return math.sqrt(sum((ca[i] - cb[i]) ** 2 for i in range(3)))


def scan_css_drift(workspace, threshold=18):
    root = Path(workspace)
    rows = []
    for path in root.rglob('*'):
        if path.is_dir() or path.suffix.lower() not in ('.css', '.scss', '.sass', '.less') or any(part in {'node_modules', '.git', 'dist', 'build', 'backup'} for part in path.parts):
            continue
        try:
            text = path.read_text('utf-8', errors='ignore')
        except OSError:
            continue
        for line, match in enumerate(HEX_RE.finditer(text), 0):
            pass
        for match in HEX_RE.finditer(text):
            line = text.count('\n', 0, match.start()) + 1
            try:
                rows.append({'file': str(path.relative_to(root)), 'line': line, 'color': hex_color(parse_color(match.group(0)))})
            except ValueError:
                pass
    clusters = []
    for row in rows:
        for cluster in clusters:
            if _distance(row['color'], cluster['canonical']) <= threshold:
                cluster['colors'].setdefault(row['color'], []).append(row)
                break
        else:
            clusters.append({'canonical': row['color'], 'colors': {row['color']: [row]}})
    drift = []
    for cluster in clusters:
        if len(cluster['colors']) > 1:
            drift.append({'canonical': cluster['canonical'],
                          'variants': [{'color': color, 'uses': uses[:20], 'count': len(uses)} for color, uses in sorted(cluster['colors'].items())],
                          'suggestion': f'Consolidate near-duplicate colors toward {cluster["canonical"]}.'})
    unique = sorted({row['color'] for row in rows})
    return {'files': len({row['file'] for row in rows}), 'uses': len(rows), 'unique_colors': unique,
            'near_duplicate_clusters': drift}


def history_path(workspace):
    return Path(workspace) / '.mccode' / 'color-history.json'


def remember_color(workspace, color, source='eyedropper'):
    path = history_path(workspace)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        rows = json.loads(path.read_text('utf-8'))
    except Exception:
        rows = []
    converted = convert(color)
    rows.insert(0, {'color': converted['hex'], 'source': str(source)[:120], 'time': time.time(), 'conversions': converted})
    deduped = []
    seen = set()
    for row in rows:
        key = (row.get('color'), row.get('source'))
        if key not in seen:
            seen.add(key)
            deduped.append(row)
    path.write_text(json.dumps(deduped[:100], indent=2), 'utf-8')
    return deduped[:100]


def color_history(workspace):
    try:
        return json.loads(history_path(workspace).read_text('utf-8'))
    except Exception:
        return []


def grab_pixel(x, y):
    from PIL import ImageGrab
    x, y = int(x), int(y)
    image = ImageGrab.grab(bbox=(x, y, x + 1, y + 1), all_screens=True)
    rgba = image.convert('RGBA').getpixel((0, 0))
    return {'x': x, 'y': y, **convert(rgba)}


def grab_magnifier(x, y, radius=12, scale=8):
    from PIL import ImageGrab
    x, y, radius, scale = int(x), int(y), max(2, int(radius)), max(2, int(scale))
    box = (x - radius, y - radius, x + radius + 1, y + radius + 1)
    image = ImageGrab.grab(bbox=box, all_screens=True).convert('RGB')
    image = image.resize((image.width * scale, image.height * scale), Image.Resampling.NEAREST)
    center_color = image.getpixel((radius * scale, radius * scale))
    return {'x': x, 'y': y, 'image': image, 'center': hex_color((*center_color, 255))}


def cursor_position():
    """Read the global Windows cursor position without requiring focus."""
    import ctypes
    class POINT(ctypes.Structure):
        _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]
    point = POINT()
    if not ctypes.windll.user32.GetCursorPos(ctypes.byref(point)):
        raise RuntimeError('Windows could not read the cursor position')
    return int(point.x), int(point.y)


def grab_cursor_pixel():
    x, y = cursor_position()
    return grab_pixel(x, y)


def magnifier_payload(x, y, radius=12, scale=10):
    import base64
    import io
    result = grab_magnifier(x, y, radius, scale)
    image = result.pop('image')
    buf = io.BytesIO()
    image.save(buf, 'PNG')
    radius = max(2, int(radius))
    x, y = int(x), int(y)
    swatch = []
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            try:
                pixel = grab_pixel(x + dx, y + dy)
                swatch.append({'dx': dx, 'dy': dy, 'hex': pixel['hex']})
            except Exception:
                pass
    result['image_data_url'] = 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')
    result['center_pixel'] = grab_pixel(x, y)
    result['neighborhood'] = swatch
    return result


def simulate_theme(colors, workspace=None, *, name='theme'):
    """Derive light/dark UI roles from a palette and write a live preview.

    This is a deterministic design-system simulation, not a screenshot renderer:
    foregrounds are selected by measured WCAG contrast and every role reports
    its ratio so weak palette choices remain visible.
    """
    values = [x.get('hex') if isinstance(x, dict) else str(x) for x in list(colors or [])]
    if not values:
        raise ValueError('At least one color is required')
    values = [hex_color(parse_color(x)) for x in values]
    primary = values[0]
    accent = values[1] if len(values) > 1 else values[0]
    pop = values[2] if len(values) > 2 else accent

    def best_text(bg):
        return '#ffffff' if contrast_ratio('#ffffff', bg) >= contrast_ratio('#000000', bg) else '#000000'

    def roles(bg, surface):
        text = best_text(bg)
        muted = mix(text, bg, .32)
        return {
            'background': bg, 'surface': hex_color(parse_color(surface)), 'text': text,
            'muted': hex_color(muted), 'primary': primary, 'accent': accent, 'pop': pop,
            'on_primary': best_text(primary), 'on_accent': best_text(accent),
        }

    def audit(theme):
        rows = []
        pairs = [('text/background', theme['text'], theme['background']), ('text/surface', theme['text'], theme['surface']),
                 ('on-primary/primary', theme['on_primary'], theme['primary']), ('on-accent/accent', theme['on_accent'], theme['accent'])]
        for label, fg, bg in pairs:
            ratio = contrast_ratio(fg, bg)
            rows.append({'pair': label, 'ratio': ratio, 'aa_normal': ratio >= 4.5, 'aa_large': ratio >= 3})
        return rows

    light = roles('#f8fafc', '#ffffff')
    dark = roles('#0f172a', '#1e293b')
    themes = {'light': light, 'dark': dark}
    report = {'input': values, 'themes': themes, 'contrast': {key: audit(value) for key, value in themes.items()}}

    def swatch(label, color):
        return f'<div class="swatch" style="background:{color};color:{best_text(color)}"><b>{label}</b><span>{color}</span></div>'

    sections = []
    for key, theme in themes.items():
        weak = [x for x in report['contrast'][key] if not x['aa_large']]
        sections.append(f'''<section style="background:{theme['background']};color:{theme['text']}">
<h2>{key.title()} theme</h2><div class="card" style="background:{theme['surface']};color:{theme['text']}">
<p style="color:{theme['muted']}">Surface, text, actions and accent roles are derived from measured contrast.</p>
<button style="background:{theme['primary']};color:{theme['on_primary']}">Primary action</button>
<button style="background:{theme['accent']};color:{theme['on_accent']}">Accent action</button>
<strong style="color:{theme['pop']}">Pop highlight</strong></div>
<div class="grid">{''.join(swatch(k, v) for k, v in theme.items() if not k.startswith('on_'))}</div>
<p class="weak">{'Contrast warnings: ' + ', '.join(x['pair'] for x in weak) if weak else 'All primary role pairs pass AA large contrast.'}</p></section>''')
    html_doc = '''<!doctype html><meta charset="utf-8"><title>McCode theme simulation</title>
<style>body{margin:0;font-family:Inter,Segoe UI,sans-serif;background:#111}section{min-height:45vh;padding:34px}.card{max-width:760px;border-radius:18px;padding:22px;box-shadow:0 20px 70px #0007}button{border:0;border-radius:10px;padding:10px 14px;margin:0 8px 8px 0;font-weight:700}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(115px,1fr));gap:8px;max-width:900px}.swatch{border-radius:10px;padding:10px;min-height:62px}.swatch b,.swatch span{display:block}.weak{font-weight:700}.swatch span{font:11px ui-monospace,monospace}</style>''' + ''.join(sections)
    report['html'] = html_doc
    if workspace:
        out = Path(workspace) / '.mccode' / 'color' / ((re.sub(r'[^a-z0-9-]+', '-', str(name).lower()).strip('-') or 'theme') + '-preview.html')
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html_doc, 'utf-8')
        report['preview_path'] = str(out)
    return report
