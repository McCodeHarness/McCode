"""Video and launch studio: script-to-video packages rendered locally.

The built-in renderer is intentionally dependable: it produces branded motion-
graphic drafts without a paid Higgsfield/UGC subscription.  Projects retain a
machine-readable storyboard so a user can route individual scenes through a
local or API image/video model later without losing script, timing, captions,
or evidence.  McCode never labels those drafts as photorealistic avatars when
no such backend produced them.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter

from .colorlab import extract_palette, contrast_ratio, luminance, parse_color

ASPECTS = {'9:16': (720, 1280), '1:1': (720, 720), '16:9': (1280, 720), '4:5': (720, 900)}
JOBS = {}
JOBS_LOCK = threading.RLock()
MAX_MEMORY_JOBS = 80
TERMINAL_JOB_STATES = {'completed', 'failed', 'cancelled', 'interrupted'}
STYLE_COLORS = {
    'bold': ('#101024', '#7c3aed', '#f8fafc', '#f0abfc'),
    'minimal': ('#f8fafc', '#111827', '#111827', '#64748b'),
    'neon': ('#050816', '#00e5ff', '#f8fafc', '#ff4ecd'),
    'warm': ('#2b160f', '#f97316', '#fff7ed', '#fdba74'),
    'whiteboard': ('#fbf7ea', '#171717', '#171717', '#2563eb'),
}


from .windows_tools import ensure as ensure_tool

def studio_root(workspace):
    return Path(workspace) / '.mccode' / 'studio'


def ffmpeg_path():
    exe = shutil.which('ffmpeg')
    if exe:
        return exe
    return ensure_tool('ffmpeg')


def _read_json(path):
    try:
        return json.loads(path.read_text('utf-8'))
    except Exception:
        return {}


BRAND_SCAN_EXCLUDES = {'node_modules', '.git', 'dist', 'build', 'backup', '.mccode', '.venv', 'venv', '__pycache__'}


def _workspace_scan_files(root, suffixes, limit):
    found = []
    suffixes = tuple(x.lower() for x in suffixes)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [x for x in dirnames if x not in BRAND_SCAN_EXCLUDES]
        for filename in filenames:
            path = Path(dirpath) / filename
            if path.suffix.lower() in suffixes:
                found.append(path)
                if len(found) >= limit:
                    return found
    return found


def discover_brand_kit(workspace):
    root = Path(workspace)
    colors = {}
    names = []
    fonts = set()
    for manifest in (root / 'package.json', root / 'pyproject.toml', root / 'README.md'):
        if manifest.is_file():
            try:
                if manifest.suffix == '.json':
                    data = json.loads(manifest.read_text('utf-8'))
                    if data.get('name'):
                        names.append(str(data['name']).replace('-', ' ').replace('_', ' ').title())
                else:
                    text = manifest.read_text('utf-8', errors='ignore')[:5000]
                    match = re.search(r'^#\s+(.+)$|^name\s*=\s*["\']([^"\']+)', text, re.M)
                    if match:
                        names.append((match.group(1) or match.group(2) or '').strip())
            except Exception:
                pass
    for path in _workspace_scan_files(root, ('.css',), 80) + _workspace_scan_files(root, ('.svg',), 30):
        try:
            text = path.read_text('utf-8', errors='ignore')[:400000]
        except OSError:
            continue
        for color in re.findall(r'#[0-9a-fA-F]{6}\b', text):
            colors[color.lower()] = colors.get(color.lower(), 0) + 1
        for font in re.findall(r'font-family\s*:\s*([^;}]+)', text, re.I):
            fonts.update(x.strip().strip('"\'') for x in font.split(',') if x.strip())
    ordered = [color for color, _count in sorted(colors.items(), key=lambda kv: kv[1], reverse=True)]
    image_assets = []
    for path in _workspace_scan_files(root, ('.png', '.jpg', '.jpeg', '.webp'), 240):
        try:
            if path.stat().st_size < 4 * 1024 * 1024:
                image_assets.append(str(path))
        except OSError:
            continue
        if len(image_assets) >= 12:
            break
    if image_assets and len(ordered) < 5:
        try:
            for item in extract_palette(image_assets[0], 4)['colors']:
                if item['hex'] not in ordered:
                    ordered.append(item['hex'])
        except Exception:
            pass
    font_files = []
    for path in _workspace_scan_files(root, ('.ttf', '.otf'), 40):
        font_files.append({'path': str(path), 'family': re.sub(r'[-_]+', ' ', path.stem).strip()})
        if len(font_files) >= 12:
            break
    return {'name': next((x for x in names if x), 'Your Product'), 'colors': ordered[:8],
            'fonts': sorted(fonts)[:8], 'font_files': font_files, 'image_assets': image_assets}


def _project_path(workspace, project_id):
    if not re.fullmatch(r'[0-9a-f-]{8,80}', str(project_id or '')):
        raise ValueError('Invalid studio project id')
    return studio_root(workspace) / 'projects' / project_id


def save_project(workspace, project):
    path = _project_path(workspace, project['id'])
    path.mkdir(parents=True, exist_ok=True)
    (path / 'project.json').write_text(json.dumps(project, ensure_ascii=False, indent=2), 'utf-8')
    return path


def load_project(workspace, project_id):
    path = _project_path(workspace, project_id) / 'project.json'
    if not path.is_file():
        raise KeyError('Studio project not found')
    return json.loads(path.read_text('utf-8'))


def list_projects(workspace):
    root = studio_root(workspace) / 'projects'
    rows = []
    if root.is_dir():
        for path in sorted(root.iterdir(), reverse=True):
            meta = path / 'project.json'
            if meta.is_file():
                try:
                    rows.append(json.loads(meta.read_text('utf-8')))
                except Exception:
                    pass
    return rows


def creative_personas(product, audience, brief, *, count=3):
    """Create deterministic fictional UGC creative-direction personas offline.

    These are casting/storyboarding personas, not claims that real people endorsed
    or used the product. They give otherwise templated UGC scenes a consistent
    voice, objection, setting and proof style.
    """
    archetypes = [
        {'name': 'Maya', 'role': 'solo founder', 'voice': 'direct, slightly tired, pleasantly surprised', 'setting': 'kitchen-table desk with a phone propped beside a laptop', 'objection': 'I do not have time for a production pipeline', 'proof_style': 'screen-first before/after'},
        {'name': 'Dev', 'role': 'indie app builder', 'voice': 'curious, fast-talking, practical', 'setting': 'late-night desk with mechanical keyboard and vertical phone tripod', 'objection': 'most promo tools feel fake or overproduced', 'proof_style': 'real workflow capture'},
        {'name': 'Jules', 'role': 'technical creator', 'voice': 'skeptical but fair, concise', 'setting': 'simple home studio corner with natural window light', 'objection': 'I only trust tools when I can inspect the output evidence', 'proof_style': 'receipts and artifact inspection'},
        {'name': 'Rin', 'role': 'small-team operator', 'voice': 'warm, concise, operational', 'setting': 'office corner with notebook, coffee and phone camera', 'objection': 'we cannot justify another subscription for one launch video', 'proof_style': 'cost and time comparison'},
    ]
    seed = hashlib.sha256((product + '|' + audience + '|' + brief).encode('utf-8')).digest()
    rows = []
    for index in range(max(1, count)):
        base = dict(archetypes[seed[index] % len(archetypes)])
        base['id'] = 'persona-' + str(index + 1)
        base['audience_connection'] = audience or 'busy builders'
        base['honesty_label'] = 'fictional creative-direction persona; not a real testimonial'
        rows.append(base)
    return rows


def _scenes_for(kind, product, audience, brief, persona=None):
    audience = audience or 'busy builders'
    brief = brief or f'launch {product}'
    persona = persona or {}
    if kind == 'whiteboard':
        return [
            {'name': 'hook', 'share': .18, 'headline': f'What if {product} explained itself?', 'body': brief, 'narration': f'What if {product} could explain its value in thirty seconds?', 'visual': 'draw-question'},
            {'name': 'idea', 'share': .24, 'headline': 'Start with one simple idea', 'body': 'Show the problem as a quick sketch.', 'narration': 'Every clear explainer starts by making the problem visible.', 'visual': 'draw-lightbulb'},
            {'name': 'steps', 'share': .28, 'headline': 'Three steps, no confusion', 'body': '1. Connect  2. Create  3. Share', 'narration': 'Connect your project, create the story, then share a finished video.', 'visual': 'draw-steps'},
            {'name': 'proof', 'share': .17, 'headline': 'Clear beats complicated', 'body': 'A visual story people remember.', 'narration': 'When people can see the idea, they remember it.', 'visual': 'draw-check'},
            {'name': 'cta', 'share': .13, 'headline': f'Try {product}', 'body': 'Make your explanation impossible to ignore.', 'narration': f'Try {product} and make your explanation impossible to ignore.', 'visual': 'draw-arrow'},
        ]
    if kind == 'ugc':
        pname = persona.get('name', 'the creator')
        objection = persona.get('objection', 'there is no time for a production pipeline')
        proof_style = persona.get('proof_style', 'screen-first proof')
        setting = persona.get('setting', 'a simple desk setup')
        return [
            {'name': 'hook', 'share': .16, 'headline': f'I did not expect {product} to do this…', 'body': f'{pname} cold-open: {objection}.', 'narration': f'I did not expect {product} to do this, because {objection}, but look at what happened.', 'visual': 'creator-closeup', 'shot_note': setting},
            {'name': 'problem', 'share': .18, 'headline': 'The annoying part nobody shows', 'body': f'{audience} lose time here every week.', 'narration': f'If you are one of those {audience}, you know the annoying part nobody shows.', 'visual': 'screen-frustration', 'shot_note': setting},
            {'name': 'demo', 'share': .30, 'headline': 'Here is the exact workflow', 'body': 'Real screen. Real outcome. No production crew.', 'narration': 'Here is the exact workflow. Real screen, real outcome, no production crew.', 'visual': 'product-screen', 'shot_note': proof_style},
            {'name': 'proof', 'share': .20, 'headline': 'The before-and-after is obvious', 'body': f'Proof style: {proof_style}.', 'narration': 'The before and after is obvious, because the result is right here.', 'visual': 'before-after', 'shot_note': proof_style},
            {'name': 'cta', 'share': .16, 'headline': f'I would try {product} now', 'body': 'Direct call to action, clearly fictional creative direction rather than a testimonial.', 'narration': f'If this is your problem, I would try {product} now.', 'visual': 'creator-cta', 'shot_note': setting},
        ]
    return [
        {'name': 'hook', 'share': .17, 'headline': f'Meet {product}', 'body': brief, 'narration': f'Meet {product}.', 'visual': 'hero-product'},
        {'name': 'problem', 'share': .20, 'headline': 'Your workflow should not feel like homework', 'body': f'Built for {audience}.', 'narration': 'Your workflow should not feel like homework.', 'visual': 'pain-points'},
        {'name': 'demo', 'share': .28, 'headline': 'From idea to finished result', 'body': 'A focused path from input to output.', 'narration': 'Go from idea to finished result in one focused flow.', 'visual': 'product-demo'},
        {'name': 'proof', 'share': .20, 'headline': 'Fast. Local. Yours.', 'body': 'Own the pipeline, the assets and the output.', 'narration': 'Fast, local, and yours. Own the pipeline, the assets, and the output.', 'visual': 'proof-badges'},
        {'name': 'cta', 'share': .15, 'headline': f'Build it with {product}', 'body': 'Start today.', 'narration': f'Build it with {product} today.', 'visual': 'cta-card'},
    ]


def create_project(workspace, brief, *, kind='promo', product='', audience='', style='bold', aspect='9:16', duration=15, language='en', assets=None):
    if kind not in ('promo', 'ugc', 'whiteboard'):
        raise ValueError('kind must be promo, ugc or whiteboard')
    if aspect not in ASPECTS:
        raise ValueError('aspect must be one of ' + ', '.join(ASPECTS))
    duration = max(4, min(90, float(duration)))
    brand = discover_brand_kit(workspace)
    product = (product or brand['name'] or 'Your Product').strip()
    if not brief or not str(brief).strip():
        raise ValueError('A product, idea or campaign brief is required')
    project_id = time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:8]
    personas = creative_personas(product, audience or 'busy builders', str(brief).strip()) if kind == 'ugc' else []
    scenes = _scenes_for(kind, product, audience, str(brief).strip(), persona=personas[0] if personas else None)
    clock = 0.0
    for scene in scenes:
        scene['duration'] = round(duration * scene.pop('share'), 2)
        scene['start'] = round(clock, 2)
        clock += scene['duration']
        scene['end'] = round(clock, 2)
    project = {
        'id': project_id, 'version': 1, 'kind': kind, 'brief': str(brief).strip(), 'product': product,
        'audience': audience or 'busy builders', 'style': style if style in STYLE_COLORS else 'bold',
        'aspect': aspect, 'duration': duration, 'language': language, 'created_at': time.time(),
        'brand': brand, 'assets': list(assets or []), 'personas': personas, 'scenes': scenes,
        'external_scene_backends': {'mode': 'storyboard-ready', 'note': 'Attach a local ComfyUI/video-model adapter per scene when available; built-in renderer remains free.'},
    }
    save_project(workspace, project)
    write_script_assets(workspace, project)
    return project


def write_script_assets(workspace, project):
    path = _project_path(workspace, project['id'])
    lines = [f"# {project['product']} — {project['kind']} storyboard", '', f"Brief: {project['brief']}", '']
    for persona in project.get('personas') or []:
        lines += [f"Creative persona: {persona.get('name')} — {persona.get('role')}; voice {persona.get('voice')}; objection: {persona.get('objection')}",
                  'Honesty label: ' + persona.get('honesty_label', 'fictional creative direction'), '']
    for scene in project['scenes']:
        lines += [f"## {scene['name']} ({scene['start']:g}-{scene['end']:g}s)", scene['headline'], '', scene['body'], '', 'Narration: ' + scene['narration'], '']
    (path / 'script.md').write_text('\n'.join(lines), 'utf-8')
    (path / 'voiceover.txt').write_text('\n'.join(scene['narration'] for scene in project['scenes']), 'utf-8')
    (path / 'captions.srt').write_text(make_srt(project['scenes']), 'utf-8')
    return path


def make_srt(scenes):
    def stamp(seconds):
        milliseconds = int(round(seconds * 1000))
        hours, rem = divmod(milliseconds, 3600000)
        minutes, rem = divmod(rem, 60000)
        secs, ms = divmod(rem, 1000)
        return f'{hours:02}:{minutes:02}:{secs:02},{ms:03}'
    rows = []
    for index, scene in enumerate(scenes, 1):
        rows += [str(index), f"{stamp(scene['start'])} --> {stamp(scene['end'])}", scene['narration'], '']
    return '\n'.join(rows)


FONT_PATH_CACHE = {}


def _normalize_font_name(value):
    return re.sub(r'[^a-z0-9]+', '', str(value or '').lower())


def _system_font_files():
    windir = Path(os.environ.get('WINDIR', r'C:\Windows'))
    folder = windir / 'Fonts'
    try:
        return list(folder.glob('*.ttf')) + list(folder.glob('*.otf'))
    except OSError:
        return []


def _find_brand_font(family, bold=False, font_files=None):
    wanted = _normalize_font_name(str(family or '').split(',')[0])
    if not wanted or wanted in {'sansserif', 'serif', 'monospace', 'systemui', 'ui-sans-serif'}:
        return None
    key = (wanted, bool(bold), tuple(str((x or {}).get('path') if isinstance(x, dict) else x) for x in (font_files or [])))
    if key in FONT_PATH_CACHE:
        return FONT_PATH_CACHE[key]
    best = None
    best_score = 0
    local_candidates = []
    for item in font_files or []:
        candidate = Path(str((item or {}).get('path') if isinstance(item, dict) else item))
        if candidate.is_file() and candidate.suffix.lower() in ('.ttf', '.otf'):
            local_candidates.append(candidate)
    for path in local_candidates + _system_font_files():
        stem = _normalize_font_name(path.stem)
        if not stem:
            continue
        score = 0
        if wanted == stem:
            score = 100
        elif wanted in stem or stem in wanted:
            score = 60 + min(len(wanted), len(stem)) // 2
        if score and bold and ('bd' in stem or 'bold' in stem):
            score += 12
        if score and not bold and ('bd' in stem or 'bold' in stem):
            score -= 8
        if score > best_score:
            best, best_score = path, score
    FONT_PATH_CACHE[key] = best
    return best


def _font(size, bold=False, family='', font_files=None):
    candidates = []
    brand_path = _find_brand_font(family, bold, font_files)
    if brand_path:
        candidates.append(brand_path)
    windir = os.environ.get('WINDIR', r'C:\Windows')
    if bold:
        candidates += [Path(windir) / 'Fonts' / 'arialbd.ttf', Path(windir) / 'Fonts' / 'segoeuib.ttf']
    candidates += [Path(windir) / 'Fonts' / 'arial.ttf', Path(windir) / 'Fonts' / 'segoeui.ttf']
    for path in candidates:
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                pass
    return ImageFont.load_default(size=size)


def _wrap(draw, text, font, width):
    words = str(text).split()
    lines = []
    current = ''
    for word in words:
        test = (current + ' ' + word).strip()
        if draw.textbbox((0, 0), test, font=font)[2] <= width or not current:
            current = test
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _hex(value, fallback):
    try:
        value = value.lstrip('#')
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return tuple(int(fallback[i:i + 2], 16) for i in (0, 2, 4))


def _palette(project):
    style = STYLE_COLORS.get(project.get('style'), STYLE_COLORS['bold'])
    brand_colors = []
    for value in project.get('brand', {}).get('colors') or []:
        try:
            rgba = parse_color(value)
            hx = '#%02x%02x%02x' % rgba[:3]
            if hx not in brand_colors:
                brand_colors.append(hx)
        except Exception:
            pass

    def quality(value):
        rgba = parse_color(value)
        r, g, b = [x / 255 for x in rgba[:3]]
        mx, mn = max(r, g, b), min(r, g, b)
        saturation = 0 if mx == 0 else (mx - mn) / mx
        lum = luminance(rgba)
        return saturation, lum

    colorful = []
    neutrals = []
    for color in brand_colors:
        saturation, lum = quality(color)
        (colorful if saturation > .14 and .035 < lum < .88 else neutrals).append(color)
    accent = (colorful or neutrals or [style[1]])[0]
    pop = next((x for x in (colorful + neutrals)[1:] if x != accent), style[3])
    bg = style[0]
    if brand_colors:
        darkest = min(brand_colors, key=lambda x: luminance(parse_color(x)))
        if luminance(parse_color(darkest)) < .32:
            bg = darkest
    fg = '#f8fafc' if contrast_ratio('#f8fafc', bg) >= contrast_ratio('#111827', bg) else '#111827'
    return _hex(bg, '101024'), _hex(accent, '7c3aed'), _hex(fg, 'f8fafc'), _hex(pop, 'f0abfc')


def _load_asset(project, workspace):
    candidates = list(project.get('assets') or []) + list(project.get('brand', {}).get('image_assets') or [])
    root = Path(workspace)
    for value in candidates:
        path = Path(value)
        if not path.is_absolute():
            path = root / value
        if path.is_file() and path.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp'):
            try:
                return Image.open(path).convert('RGB')
            except Exception:
                continue
    return None


def _rounded_asset(asset, size):
    if asset is None:
        return None
    image = asset.copy()
    image.thumbnail(size, Image.Resampling.LANCZOS)
    canvas = Image.new('RGBA', (image.width + 16, image.height + 16), (0, 0, 0, 0))
    mask = Image.new('L', canvas.size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, canvas.width, canvas.height), radius=28, fill=255)
    canvas.paste(image, (8, 8))
    canvas.putalpha(mask)
    return canvas


def _draw_base(draw, width, height, project, scene, progress, asset):
    kind = project.get('kind')
    bg, accent, fg, pop = _palette(project)
    if kind == 'whiteboard':
        draw.rectangle((0, 0, width, height), fill=(251, 247, 234))
        for x in range(0, width, 28):
            draw.line((x, 0, x + height // 5, height), fill=(242, 235, 215), width=1)
        return bg, accent, fg, pop
    for y in range(height):
        t = y / max(1, height)
        color = tuple(int(bg[i] * (1 - t * .35) + accent[i] * t * .35) for i in range(3))
        draw.line((0, y, width, y), fill=color)
    # Soft moving light, deterministic per frame.
    cx = int(width * (.68 + .12 * math.sin(progress * math.tau)))
    cy = int(height * .22)
    for radius in range(int(width * .45), 0, -18):
        alpha = max(0, 20 - radius // 45)
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=tuple(min(255, c + alpha) for c in accent), width=1)
    return bg, accent, fg, pop


def _dense_polyline(points, per_segment=12):
    out = []
    for index, (a, b) in enumerate(zip(points, points[1:])):
        for step in range(per_segment):
            t = step / per_segment
            out.append((a[0] * (1 - t) + b[0] * t, a[1] * (1 - t) + b[1] * t))
    if points:
        out.append(points[-1])
    return out


def _circle_stroke(cx, cy, rx, ry, count=64):
    return [(cx + math.cos(i / count * math.tau) * rx, cy + math.sin(i / count * math.tau) * ry) for i in range(count + 1)]


def _rect_stroke(x, y, w, h):
    return _dense_polyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)], 8)


def _line_stroke(x1, y1, x2, y2, count=24):
    return [(x1 + (x2 - x1) * i / (count - 1), y1 + (y2 - y1) * i / (count - 1)) for i in range(count)]


def _visual_strokes(visual):
    visual = str(visual or '')
    if visual == 'draw-question':
        question = _dense_polyline([( .30, .30), (.34, .13), (.50, .06), (.66, .13), (.70, .28), (.61, .41), (.50, .48), (.50, .60)], 13)
        dot = _circle_stroke(.50, .76, .035, .028, 18)
        return [question, dot]
    if visual == 'draw-lightbulb':
        bulb = _circle_stroke(.50, .39, .18, .22, 72)
        base = [_line_stroke(.40, .62, .60, .62), _line_stroke(.42, .69, .58, .69), _line_stroke(.45, .76, .55, .76)]
        rays = [_line_stroke(.50, .02, .50, .10, 10), _line_stroke(.18, .20, .25, .25, 10), _line_stroke(.82, .20, .75, .25, 10),
                _line_stroke(.16, .48, .25, .48, 10), _line_stroke(.84, .48, .75, .48, 10)]
        return [bulb] + base + rays
    if visual == 'draw-steps':
        first = _rect_stroke(.10, .54, .20, .18)
        second = _rect_stroke(.40, .38, .20, .18)
        third = _rect_stroke(.70, .22, .20, .18)
        arrows = [_dense_polyline([( .31, .60), (.38, .52), (.36, .53), (.38, .52), (.35, .49)], 8),
                  _dense_polyline([( .61, .44), (.68, .36), (.66, .37), (.68, .36), (.65, .33)], 8)]
        return [first, second, third] + arrows
    if visual == 'draw-check':
        circle = _circle_stroke(.50, .43, .27, .27, 76)
        check = _dense_polyline([( .34, .43), (.45, .56), (.69, .27)], 18)
        return [circle, check]
    if visual == 'draw-arrow':
        shaft = _line_stroke(.16, .48, .72, .48, 58)
        head = _dense_polyline([( .57, .32), (.76, .48), (.57, .64)], 16)
        sparks = [_line_stroke(.18, .28, .27, .36, 10), _line_stroke(.18, .68, .27, .60, 10)]
        return [shaft, head] + sparks
    return [[( .08 + .84 * (i / 89), .48 + .16 * math.sin((i / 89) * math.tau * 2.2)) for i in range(90)]]


def _sketch_progress(draw, width, height, scene, progress, accent):
    # Progressive drawing illusion: reveal visual-specific stroke groups in order.
    strokes = _visual_strokes(scene.get('visual'))
    mapped = []
    for stroke in strokes:
        mapped.append([(width * (.16 + x * .68), height * (.27 + y * .50)) for x, y in stroke])
    total = sum(len(x) for x in mapped)
    budget = max(2, int(total * min(1, progress * 1.18)))
    tip = None
    stroke_width = max(3, width // 160)
    for stroke in mapped:
        if budget <= 0:
            break
        visible = min(len(stroke), budget)
        budget -= visible
        if visible >= 2:
            draw.line(stroke[:visible], fill=(23, 23, 23), width=stroke_width, joint='curve')
            tip = stroke[visible - 1]
    if tip and progress < .98:
        x, y = tip
        draw.ellipse((x - 11, y - 11, x + 11, y + 11), fill=accent)
        # simple hand cue
        draw.line((x + 8, y + 12, x + 44, y + 58), fill=(80, 55, 35), width=max(4, width // 130))
        draw.ellipse((x + 34, y + 45, x + 62, y + 76), fill=(232, 190, 150), outline=(80, 55, 35), width=2)
    label = scene.get('visual', 'draw').replace('draw-', '').replace('-', ' ').upper()
    small = _font(max(14, width // 42), True)
    draw.text((width * .08, height * .76), label, font=small, fill=(65, 65, 65))


def draw_frame(project, scene, frame_index, frames_in_scene, width, height, workspace):
    progress = min(1, max(0, frame_index / max(1, frames_in_scene - 1)))
    image = Image.new('RGB', (width, height), (0, 0, 0))
    draw = ImageDraw.Draw(image)
    bg, accent, fg, pop = _draw_base(draw, width, height, project, scene, progress, None)
    kind = project.get('kind')
    scene_visual = None
    if kind != 'whiteboard':
        scene_visual = _load_scene_visual(scene, workspace)
        if scene_visual is not None:
            zoom = 1.04 + progress * .075
            pan_x = .28 + .44 * progress
            pan_y = .45 + .10 * math.sin(progress * math.pi)
            image.paste(_cover_crop(scene_visual, width, height, zoom, pan_x, pan_y), (0, 0))
            overlay = Image.new('RGBA', (width, height), (0, 0, 0, 0))
            od = ImageDraw.Draw(overlay)
            for yy in range(height):
                top_alpha = max(0, 132 - int(yy / max(1, height * .38) * 132))
                bottom_alpha = int(190 * max(0, (yy - height * .42) / max(1, height * .58)) ** 1.35)
                alpha = min(215, max(top_alpha, bottom_alpha))
                if alpha:
                    od.line((0, yy, width, yy), fill=(3, 5, 12, alpha))
            image.paste(overlay, (0, 0), overlay)
            draw = ImageDraw.Draw(image)
    margin = int(width * .075)
    title_size = int(width * (0.072 if width < height else 0.055))
    body_size = int(width * (0.036 if width < height else 0.026))
    brand = project.get('brand', {})
    brand_font = (brand.get('fonts') or [''])[0]
    brand_font_files = brand.get('font_files') or []
    title_font = _font(title_size, True, brand_font, brand_font_files)
    body_font = _font(body_size, False, brand_font, brand_font_files)
    small_font = _font(max(14, int(width * .026)), True, brand_font, brand_font_files)

    if kind == 'whiteboard':
        _sketch_progress(draw, width, height, scene, progress, accent)
        headline_color = (23, 23, 23)
        body_color = (52, 52, 52)
    else:
        asset_image = None if scene_visual is not None else _rounded_asset(_load_asset(project, workspace), (int(width * .52), int(height * .34)))
        card_y = int(height * (.38 if width < height else .34))
        if asset_image:
            x = int((width - asset_image.width) / 2 + math.sin(progress * math.tau) * width * .015)
            y = card_y + int(math.cos(progress * math.tau) * height * .008)
            shadow = Image.new('RGBA', (asset_image.width + 34, asset_image.height + 34), (0, 0, 0, 0))
            sd = ImageDraw.Draw(shadow)
            sd.rounded_rectangle((15, 15, asset_image.width + 22, asset_image.height + 22), 30, fill=(0, 0, 0, 110))
            shadow = shadow.filter(ImageFilter.GaussianBlur(12))
            image.paste(shadow, (x - 17, y - 13), shadow)
            image.paste(asset_image, (x, y), asset_image)
        elif kind == 'ugc' and scene_visual is None:
            # Stylized creator cue rather than a fake photorealistic person.
            cx, cy = width // 2, int(height * .48)
            radius = int(width * .18)
            draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=tuple(min(255, c + 35) for c in accent))
            draw.ellipse((cx - radius // 2, cy - radius // 3, cx + radius // 2, cy + radius // 2), fill=(235, 190, 155))
            draw.rectangle((cx - radius, cy + radius // 2, cx + radius, cy + radius * 2), fill=pop)
            draw.text((margin, int(height * .78)), 'CREATOR-STYLE DRAFT · NO SYNTHETIC PERSON CLAIMED', font=small_font, fill=fg)
        elif scene_visual is None:
            x0, y0, x1, y1 = margin, card_y, width - margin, min(height - int(height * .18), card_y + int(height * .30))
            draw.rounded_rectangle((x0, y0, x1, y1), radius=28, fill=(255, 255, 255), outline=accent, width=max(2, width // 280))
            for i in range(5):
                yy = y0 + int((i + 1) * (y1 - y0) / 6)
                draw.rounded_rectangle((x0 + 30, yy - 9, x1 - 30 - i * 28, yy + 9), radius=9, fill=tuple(max(0, c - 30 + i * 8) for c in accent))
        headline_color, body_color = fg, fg

    # Kinetic headline. It rises slightly and never depends on frames being random.
    rise = int((1 - progress) * height * .025)
    lines = _wrap(draw, scene['headline'], title_font, width - margin * 2)
    y = int(height * (.10 if width < height else .09)) + rise
    for line in lines[:4]:
        draw.text((margin, y), line, font=title_font, fill=headline_color)
        y += int(title_size * 1.08)
    body_lines = _wrap(draw, scene['body'], body_font, width - margin * 2)
    y += int(body_size * .35)
    for line in body_lines[:4]:
        draw.text((margin, y), line, font=body_font, fill=body_color)
        y += int(body_size * 1.35)

    # Caption ribbon follows narration timing.
    caption = scene['narration']
    cap_font = _font(max(15, int(width * .030)), True, brand_font, brand_font_files)
    cap_lines = _wrap(draw, caption, cap_font, width - margin * 2 - 32)[:3]
    ribbon_h = 28 + len(cap_lines) * int(cap_font.size * 1.25)
    y0 = height - ribbon_h - int(height * .035)
    draw.rounded_rectangle((margin, y0, width - margin, y0 + ribbon_h), radius=18, fill=(10, 10, 16) if kind != 'whiteboard' else (255, 255, 255), outline=accent, width=2)
    yy = y0 + 13
    for line in cap_lines:
        draw.text((margin + 16, yy), line, font=cap_font, fill=(250, 250, 250) if kind != 'whiteboard' else (20, 20, 20))
        yy += int(cap_font.size * 1.25)

    # Progress bar.
    total_progress = (scene['start'] + progress * scene['duration']) / max(1, project['duration'])
    draw.rounded_rectangle((margin, height - 10, width - margin, height - 5), radius=3, fill=(80, 80, 90))
    draw.rounded_rectangle((margin, height - 10, margin + int((width - margin * 2) * total_progress), height - 5), radius=3, fill=pop)
    return image


def _jobs_disk_root():
    # Job records are shared across workspaces deliberately: the queue is a
    # per-machine runtime queue while project assets remain workspace-scoped.
    return Path.home() / '.mccode-studio-jobs'


def _job_file(job_id):
    if not re.fullmatch(r'[0-9a-f]{16,64}', str(job_id or '')):
        raise ValueError('Invalid studio job id')
    return _jobs_disk_root() / (str(job_id) + '.json')


def _serializable_job(job):
    return {key: value for key, value in dict(job).items() if key != 'task'}


def _persist_job(job_id):
    try:
        path = _job_file(job_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(_serializable_job(_job(job_id)), ensure_ascii=False, indent=2), 'utf-8')
        tmp.replace(path)
    except Exception:
        pass


def _load_disk_job(job_id):
    try:
        path = _job_file(job_id)
        if path.is_file():
            value = json.loads(path.read_text('utf-8'))
            if value.get('status') in {'queued', 'running', 'paused'}:
                value['status'] = 'interrupted'
                value['message'] = 'McCode restarted before this render finished; start a new render job.'
            return value
    except Exception:
        pass
    return None

def scene_visual_prompt(project, scene):
    """Build a deterministic image-generation prompt for one storyboard scene."""
    kind = project.get('kind', 'promo')
    product = project.get('product', 'the product')
    style = project.get('style', 'bold')
    visual = scene.get('visual', 'product')
    if kind == 'ugc':
        personas = project.get('personas') or [{}]
        persona = personas[0]
        base = ('photorealistic smartphone UGC advertising frame, authentic creator holding or demonstrating '
                f'{product}, natural indoor light, imperfect realistic composition, vertical social advert, '
                f'creative direction persona {persona.get("name", "creator")} as {persona.get("role", "builder")}, '
                f'setting {persona.get("setting", scene.get("shot_note", "simple desk"))}, '
                f'scene concept {visual}, {scene.get("headline", "")}, style {style}')
    elif kind == 'whiteboard':
        base = ('clean hand-drawn whiteboard illustration reference, black marker lines with one blue accent, '
                f'simple explanatory sketch of {visual}, {scene.get("headline", "")}, minimal white paper background')
    else:
        base = ('premium cinematic product advertising keyframe, dramatic branded motion-design still, '
                f'{product}, scene concept {visual}, {scene.get("headline", "")}, style {style}')
    return (base + '. No legible words, letters, logos, captions, watermarks or user interface text inside the image; '
            'leave clean negative space for separately rendered captions.')


def _image_dimensions(aspect, backend):
    if backend == 'openai-images':
        return {'9:16': '1024x1792', '1:1': '1024x1024', '4:5': '1024x1792'}.get(aspect, '1792x1024')
    return {'9:16': (640, 1136), '1:1': (768, 768), '4:5': (768, 960), '16:9': (1152, 648)}.get(aspect, (640, 1136))


async def probe_visual_backends(timeout=2.0):
    """Detect local/free visual generation backends without sending prompts."""
    import httpx
    rows = []
    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            response = await client.get('http://127.0.0.1:7860/sdapi/v1/options')
            rows.append({'id': 'automatic1111', 'available': response.status_code < 500,
                         'endpoint': 'http://127.0.0.1:7860', 'cost': 'local/free after user-installed backend',
                         'note': 'Stable Diffusion WebUI API'})
        except Exception as exc:
            rows.append({'id': 'automatic1111', 'available': False, 'endpoint': 'http://127.0.0.1:7860',
                         'cost': 'local/free after user-installed backend', 'error': str(exc)[:240]})
        try:
            response = await client.get('http://127.0.0.1:8188/system_stats')
            rows.append({'id': 'comfyui-detected', 'available': response.status_code < 500,
                         'endpoint': 'http://127.0.0.1:8188', 'cost': 'local/free after user-installed backend',
                         'note': 'Detected, but automatic workflow generation is intentionally not guessed; use a project-specific adapter.'})
        except Exception as exc:
            rows.append({'id': 'comfyui-detected', 'available': False, 'endpoint': 'http://127.0.0.1:8188',
                         'cost': 'local/free after user-installed backend', 'error': str(exc)[:240]})
    rows.append({'id': 'openai-images', 'available': 'configured-profile', 'endpoint': 'configured provider /images/generations',
                 'cost': 'provider API usage', 'note': 'Explicitly selected by the user; requires a compatible configured image model/profile.'})
    return {'backends': rows}


async def _generate_image_automatic1111(prompt, aspect, negative_prompt):
    import httpx
    width, height = _image_dimensions(aspect, 'automatic1111')
    payload = {'prompt': prompt, 'negative_prompt': negative_prompt, 'width': width, 'height': height,
               'steps': 24, 'cfg_scale': 6.5, 'sampler_name': 'DPM++ 2M Karras', 'batch_size': 1, 'n_iter': 1}
    async with httpx.AsyncClient(timeout=180) as client:
        response = await client.post('http://127.0.0.1:7860/sdapi/v1/txt2img', json=payload)
        if response.status_code >= 400:
            raise RuntimeError('Automatic1111 image generation failed: HTTP ' + str(response.status_code) + ' ' + response.text[:400])
        data = response.json()
    images = data.get('images') or []
    if not images:
        raise RuntimeError('Automatic1111 returned no image')
    return base64.b64decode(images[0]), {'backend': 'automatic1111', 'width': width, 'height': height,
                                          'info': str(data.get('info', ''))[-1200:]}


async def _generate_image_openai(cfg, profile, prompt, aspect):
    import httpx
    from .agent import profile_config
    selected, provider = profile_config(cfg, profile)
    base = str(provider.get('base_url') or '').rstrip('/')
    if not base:
        raise RuntimeError('The selected profile provider has no base_url')
    model = selected.get('image_model') or selected.get('model')
    if not model:
        raise RuntimeError('The selected profile has no image-capable model configured')
    headers = dict(provider.get('headers') or {})
    if provider.get('api_key'):
        headers['Authorization'] = 'Bearer ' + provider['api_key']
    headers.setdefault('Content-Type', 'application/json')
    payload = {'model': model, 'prompt': prompt, 'n': 1, 'size': _image_dimensions(aspect, 'openai-images'),
               'response_format': 'b64_json'}
    async with httpx.AsyncClient(timeout=240) as client:
        response = await client.post(base + '/images/generations', headers=headers, json=payload)
        if response.status_code >= 400:
            raise RuntimeError('Image API failed: HTTP ' + str(response.status_code) + ' ' + response.text[:700])
        data = response.json()
    rows = data.get('data') or []
    if not rows:
        raise RuntimeError('Image API returned no image rows')
    row = rows[0]
    if row.get('b64_json'):
        raw = base64.b64decode(row['b64_json'])
    elif row.get('url'):
        async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
            image_response = await client.get(row['url'])
            image_response.raise_for_status()
            raw = image_response.content
    else:
        raise RuntimeError('Image API response contained neither b64_json nor url')
    return raw, {'backend': 'openai-images', 'model': model, 'size': payload['size'],
                 'revised_prompt': row.get('revised_prompt', '')[:1000]}


async def generate_scene_visuals(cfg, workspace, project_id, *, backend='auto', profile=None, overwrite=False):
    """Generate scene keyframes through an explicit visual backend.

    ``auto`` is conservative: it uses only a detected local/free Automatic1111
    backend. Paid/provider image generation must be selected explicitly so the
    free disruptive path never turns into a surprise API bill.
    """
    workspace = Path(workspace)
    project = load_project(workspace, project_id)
    selected_backend = str(backend or 'auto')
    if selected_backend == 'auto':
        probes = await probe_visual_backends()
        local = next((x for x in probes['backends'] if x['id'] == 'automatic1111' and x.get('available')), None)
        if not local:
            return {'generated': [], 'skipped': [], 'backend': None, 'probes': probes,
                    'error': 'No local Automatic1111 backend is available. Install/start it for free generation, or explicitly choose openai-images with a compatible profile.'}
        selected_backend = 'automatic1111'
    if selected_backend not in ('automatic1111', 'openai-images'):
        raise ValueError('backend must be auto, automatic1111 or openai-images')
    if selected_backend == 'openai-images' and not profile:
        profile = (cfg or {}).get('image_profile') or (cfg or {}).get('default_profile')
    aspect = project.get('aspect', '9:16')
    negative = 'text, letters, words, captions, watermark, logo, distorted hands, extra fingers, uncanny face, low resolution, oversaturated, stock photo frame'
    target_dir = _project_path(workspace, project_id) / 'scene-visuals'
    target_dir.mkdir(parents=True, exist_ok=True)
    generated = []
    skipped = []
    errors = []
    for index, scene in enumerate(project.get('scenes') or [], 1):
        existing = scene.get('generated_image')
        if existing and Path(existing).is_file() and not overwrite:
            skipped.append({'scene': scene.get('name'), 'reason': 'existing visual reused', 'path': existing})
            continue
        prompt = scene_visual_prompt(project, scene)
        try:
            if selected_backend == 'automatic1111':
                raw, meta = await _generate_image_automatic1111(prompt, aspect, negative)
            else:
                raw, meta = await _generate_image_openai(cfg or {}, profile, prompt, aspect)
            path = target_dir / f'scene-{index:02d}-{scene.get("name", "scene")}.png'
            path.write_bytes(raw)
            scene['generated_image'] = str(path)
            scene['visual_prompt'] = prompt
            scene['visual_backend'] = meta
            generated.append({'scene': scene.get('name'), 'path': str(path), 'bytes': len(raw), 'prompt': prompt, 'backend': meta})
        except Exception as exc:
            errors.append({'scene': scene.get('name'), 'error': str(exc)[:1000], 'prompt': prompt})
    save_project(workspace, project)
    write_script_assets(workspace, project)
    report = {'project_id': project_id, 'backend': selected_backend, 'profile': profile if selected_backend == 'openai-images' else '',
              'generated': generated, 'skipped': skipped, 'errors': errors,
              'note': 'Generated keyframes are composited with local motion/captions. They are evidence-backed inputs, not claims of real human footage.'}
    (target_dir / 'visual-generation-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), 'utf-8')
    return report


SCENE_IMAGE_CACHE = {}


def _load_scene_visual(scene, workspace):
    value = scene.get('generated_image') or scene.get('image') or ''
    if not value:
        return None
    path = Path(value)
    if not path.is_absolute():
        path = Path(workspace) / value
    try:
        key = str(path.resolve())
    except Exception:
        key = str(path)
    try:
        stat = path.stat()
    except OSError:
        return None
    cache_key = (key, stat.st_mtime_ns, stat.st_size)
    if cache_key not in SCENE_IMAGE_CACHE:
        try:
            SCENE_IMAGE_CACHE[cache_key] = Image.open(path).convert('RGB').copy()
        except Exception:
            return None
        if len(SCENE_IMAGE_CACHE) > 24:
            SCENE_IMAGE_CACHE.pop(next(iter(SCENE_IMAGE_CACHE)))
    return SCENE_IMAGE_CACHE[cache_key]


def _cover_crop(source, width, height, zoom=1.0, pan_x=.5, pan_y=.5):
    scale = max(width / source.width, height / source.height) * zoom
    size = (max(width, int(source.width * scale + .5)), max(height, int(source.height * scale + .5)))
    resized = source.resize(size, Image.Resampling.LANCZOS)
    max_x = max(0, resized.width - width)
    max_y = max(0, resized.height - height)
    x = int(max_x * min(1, max(0, pan_x)))
    y = int(max_y * min(1, max(0, pan_y)))
    return resized.crop((x, y, x + width, y + height))


def _prune_memory_jobs_locked():
    """Retain active jobs plus a bounded completed-job history in memory.

    Every job is persisted to disk before updates, so evicting an old terminal
    record does not remove the user's render output or its durable metadata.
    """
    if len(JOBS) <= MAX_MEMORY_JOBS:
        return
    removable = sorted(
        (job for job in JOBS.values() if job.get('status') in TERMINAL_JOB_STATES),
        key=lambda job: job.get('updated') or job.get('created') or 0,
    )
    for job in removable:
        if len(JOBS) <= MAX_MEMORY_JOBS:
            break
        JOBS.pop(job.get('id'), None)


def _job(job_id):
    with JOBS_LOCK:
        if job_id not in JOBS:
            disk = _load_disk_job(job_id)
            JOBS[job_id] = disk or {'id': job_id, 'status': 'queued', 'progress': 0, 'created': time.time(), 'events': []}
        _prune_memory_jobs_locked()
        return JOBS[job_id]


def job_status(job_id=None):
    with JOBS_LOCK:
        if job_id:
            return dict(_job(job_id) or {})
        rows = dict(JOBS)
        root = _jobs_disk_root()
        if root.is_dir():
            for path in root.glob('*.json'):
                if path.stem not in rows:
                    value = _load_disk_job(path.stem)
                    if value:
                        rows[path.stem] = value
        return [dict(job) for job in sorted(rows.values(), key=lambda x: x.get('created', 0), reverse=True)]


def _update_job(job_id, **values):
    with JOBS_LOCK:
        job = _job(job_id)
        job.update(values)
        job['updated'] = time.time()
        _persist_job(job_id)


def _log_job(job_id, message):
    with JOBS_LOCK:
        job = _job(job_id)
        job['events'].append({'time': time.time(), 'message': str(message)[:1000]})
        job['events'] = job['events'][-100:]
        _persist_job(job_id)


def render_project(workspace, project_id, *, aspect=None, voice_file='', fps=12, job_id=None, max_frames=None):
    workspace = Path(workspace)
    project = load_project(workspace, project_id)
    aspect = aspect or project['aspect']
    if aspect not in ASPECTS:
        raise ValueError('Unsupported aspect ratio')
    width, height = ASPECTS[aspect]
    fps = max(6, min(30, int(fps)))
    output_dir = studio_root(workspace) / 'renders' / project_id / aspect.replace(':', 'x')
    frames_dir = output_dir / 'frames'
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob('*.png'):
        old.unlink()
    total_frames = int(math.ceil(project['duration'] * fps))
    if max_frames:
        total_frames = min(total_frames, int(max_frames))
    frame_number = 0
    try:
        for scene in project['scenes']:
            scene_frames = max(1, int(round(scene['duration'] * fps)))
            for index in range(scene_frames):
                if frame_number >= total_frames:
                    break
                if job_id:
                    while _job(job_id).get('paused') and not _job(job_id).get('cancelled'):
                        time.sleep(.2)
                    if _job(job_id).get('cancelled'):
                        raise asyncio.CancelledError()
                frame = draw_frame(project, scene, index, scene_frames, width, height, workspace)
                frame.save(frames_dir / f'frame-{frame_number:05d}.png', optimize=False)
                frame_number += 1
                if job_id:
                    _update_job(job_id, progress=round(frame_number / total_frames * 72, 1), message=f'Rendering frame {frame_number}/{total_frames}')
            if frame_number >= total_frames:
                break
        poster = output_dir / 'poster.png'
        if frame_number:
            shutil.copy2(frames_dir / f'frame-{min(frame_number - 1, total_frames - 1):05d}.png', poster)
        write_script_assets(workspace, project)
        metadata = {'project': project, 'aspect': aspect, 'width': width, 'height': height, 'fps': fps,
                    'frames': frame_number, 'voice_file': voice_file, 'renderer': 'mccode-motion-graphics-v1'}
        (output_dir / 'metadata.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2), 'utf-8')
        if job_id:
            _update_job(job_id, progress=78, message='Encoding MP4')
        ffmpeg = ffmpeg_path()
        video = output_dir / f'{project["kind"]}-{aspect.replace(":", "x")}.mp4'
        command = [ffmpeg, '-y', '-hide_banner', '-loglevel', 'error', '-framerate', str(fps), '-i', str(frames_dir / 'frame-%05d.png')]
        if voice_file and Path(voice_file).is_file():
            command += ['-i', str(voice_file)]
        else:
            command += ['-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=stereo']
        duration_seconds = max(0.1, frame_number / fps)
        command += ['-t', f'{duration_seconds:.3f}', '-shortest', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-movflags', '+faststart', str(video)]
        process = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=max(120, total_frames * 2))
        if process.returncode != 0:
            raise RuntimeError('ffmpeg failed: ' + (process.stderr or process.stdout)[-2000:])
        source_manifest = {
            'brief': project['brief'], 'assets': project.get('assets') or [], 'brand': project.get('brand') or {},
            'scenes': [{'name': x['name'], 'start': x['start'], 'end': x['end'], 'visual': x['visual']} for x in project['scenes']],
        }
        source_path = output_dir / 'source-manifest.json'
        source_path.write_text(json.dumps(source_manifest, ensure_ascii=False, indent=2), 'utf-8')
        platform_metadata = {
            'aspect': aspect,
            'recommended_platforms': {
                '9:16': ['tiktok', 'youtube-shorts', 'instagram-reels'],
                '1:1': ['instagram-feed', 'linkedin', 'x'],
                '16:9': ['youtube', 'website-hero', 'product-demo'],
            }.get(aspect, ['web']),
            'duration_seconds': project['duration'], 'caption_file': 'captions.srt',
            'accessibility': 'Captions are supplied separately in SRT; review them before publication.',
        }
        platform_path = output_dir / 'platform-metadata.json'
        platform_path.write_text(json.dumps(platform_metadata, ensure_ascii=False, indent=2), 'utf-8')
        package = {'video': str(video), 'poster': str(poster), 'srt': str(_project_path(workspace, project_id) / 'captions.srt'),
                   'script': str(_project_path(workspace, project_id) / 'script.md'), 'metadata': str(output_dir / 'metadata.json'),
                   'source_manifest': str(source_path), 'platform_metadata': str(platform_path),
                   'frames': frame_number, 'bytes': video.stat().st_size, 'aspect': aspect}
        (output_dir / 'package.json').write_text(json.dumps(package, ensure_ascii=False, indent=2), 'utf-8')
        if job_id:
            _update_job(job_id, progress=100, status='completed', result=package, message='Render complete')
        return package
    except asyncio.CancelledError:
        if job_id:
            _update_job(job_id, status='cancelled', message='Render cancelled')
        raise
    except Exception as exc:
        if job_id:
            _update_job(job_id, status='failed', error=str(exc), message=str(exc))
        raise
    finally:
        # Frames are intermediates. Poster and package remain; removing frames keeps campaigns small.
        if not os.environ.get('MCCODE_STUDIO_KEEP_FRAMES'):
            shutil.rmtree(frames_dir, ignore_errors=True)


async def synthesize_voice(cfg, workspace, project_id):
    project = load_project(workspace, project_id)
    output = _project_path(workspace, project_id) / 'narration.wav'
    if output.is_file():
        return {'path': str(output), 'cached': True}
    from . import voicestudio
    result = await voicestudio.run(cfg, {'action': 'speak', 'text': '\n'.join(scene['narration'] for scene in project['scenes']),
                                         'output': str(output), 'format': 'wav'})
    if result.get('path'):
        return result | {'cached': False}
    return {'error': result.get('error') or 'VoiceStudio did not produce narration', 'fallback': 'silent audio'}


async def render_job(cfg, workspace, project_id, *, aspects=None, voice=False, fps=12, max_frames=None):
    job_id = uuid.uuid4().hex
    _update_job(job_id, status='running', project_id=project_id, workspace=str(workspace))

    async def runner():
        voice_file = ''
        try:
            if voice:
                _update_job(job_id, progress=2, message='Synthesizing narration')
                spoken = await synthesize_voice(cfg, workspace, project_id)
                voice_file = spoken.get('path', '')
                _log_job(job_id, spoken.get('error') or 'Narration ready')
            packages = []
            selected = list(aspects or [load_project(workspace, project_id)['aspect']])
            for index, aspect in enumerate(selected):
                _update_job(job_id, message=f'Rendering {aspect} ({index + 1}/{len(selected)})')
                package = await asyncio.to_thread(render_project, workspace, project_id, aspect=aspect, voice_file=voice_file, fps=fps, job_id=job_id, max_frames=max_frames)
                packages.append(package)
            _update_job(job_id, status='completed', progress=100, result={'packages': packages})
        except asyncio.CancelledError:
            _update_job(job_id, status='cancelled')
        except Exception as exc:
            _update_job(job_id, status='failed', error=str(exc), message=str(exc))
        finally:
            with JOBS_LOCK:
                if job_id in JOBS:
                    JOBS[job_id].pop('task', None)
                _prune_memory_jobs_locked()

    task = asyncio.create_task(runner())
    with JOBS_LOCK:
        _job(job_id)['task'] = task
    return job_status(job_id)


def pause_job(job_id):
    with JOBS_LOCK:
        job = _job(job_id)
        if job.get('status') == 'running':
            job['paused'] = True
            job['status'] = 'paused'
            job['message'] = 'Render paused'
            _persist_job(job_id)
        return dict(job)


def resume_job(job_id):
    with JOBS_LOCK:
        job = _job(job_id)
        if job.get('paused'):
            job['paused'] = False
            job['status'] = 'running'
            job['message'] = 'Render resumed'
            _persist_job(job_id)
        return dict(job)


def cancel_job(job_id):
    with JOBS_LOCK:
        job = _job(job_id)
        job['cancelled'] = True
        task = job.get('task')
        if task and not task.done():
            task.cancel()
        if job.get('status') in ('queued', 'running'):
            job['status'] = 'cancelled'
        _persist_job(job_id)
        return dict(job)


def campaign_brief(project):
    lines = [f"# Campaign package: {project['product']}", '', f"Kind: {project['kind']}", f"Brief: {project['brief']}", '']
    for scene in project['scenes']:
        lines.append(f"- **{scene['name']}** ({scene['duration']:g}s): {scene['headline']}")
    lines += ['', 'Use the generated MP4, poster, captions.srt, voiceover.txt and metadata.json together when publishing.']
    return '\n'.join(lines)
