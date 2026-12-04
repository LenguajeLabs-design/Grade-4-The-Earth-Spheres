"""Build classroom PDFs from the same content JSON as the website.

Requires ReportLab. PDFs are committed; serving the website needs no dependencies.
Latin text uses the standard PDF Helvetica fonts. Pass --unicode-font (a TrueType
font with Japanese, Korean and Chinese glyphs) to rebuild the bilingual editions.
"""
from argparse import ArgumentParser
from html import escape
from io import BytesIO
from pathlib import Path
import json
import os
from hashlib import sha256

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'assets' / 'pdf'
SPHERES = ('biosphere', 'hydrosphere', 'geosphere', 'atmosphere')
LANGS = ('en', 'ja', 'ko', 'zh', 'de')
NAMES = {'en': 'English', 'ja': 'Japanese', 'ko': 'Korean', 'zh': 'Chinese', 'de': 'German'}
ACCENTS = {'biosphere': '#37654a', 'hydrosphere': '#25688e', 'geosphere': '#865a26', 'atmosphere': '#306c7b'}
PAGE_W, PAGE_H = A4
MARGIN = 28
GAP = 16
INK = HexColor('#183b45')
MUTED = HexColor('#52636a')
RULE = HexColor('#cbd5d8')


def register_fonts(unicode_font):
    pdfmetrics.registerFont(TTFont('ReaderUnicode', str(unicode_font)))
    pdfmetrics.registerFontFamily('ReaderUnicode', normal='ReaderUnicode', bold='ReaderUnicode')


def load_reader(sphere, step):
    data = json.loads((ROOT / 'content' / f'{sphere}.json').read_text())
    if step == 2:
        extra = json.loads((ROOT / 'content' / 'step2' / f'{sphere}.json').read_text())
        for lang in LANGS:
            for page, additions in zip(data[lang]['pages'], extra[lang]['pages']):
                page['body'] = additions['body']
            data[lang]['questions'] = extra[lang]['questions']
            data[lang]['frame'] = extra[lang]['frame']
    return data


def blocks_for(data):
    """Every passage, callout, diagram key, word, question and frame is retained."""
    blocks = []

    def add(kind, values, **extra):
        blocks.append({'kind': kind, 'values': values, **extra})

    for i, page in enumerate(data['en']['pages']):
        add('heading', {lang: f'{i+1:02d}  {data[lang]["pages"][i]["title"]}' for lang in LANGS}, start=True)
        for j in range(len(page['body'])):
            add('body', {lang: data[lang]['pages'][i]['body'][j] for lang in LANGS})
        if page.get('diagram'):
            for j in range(len(page['diagram'])):
                add('note', {lang: data[lang]['pages'][i]['diagram'][j] for lang in LANGS})
        else:
            add('note', {lang: data[lang]['pages'][i]['callout'] for lang in LANGS})
    add('heading', {lang: data[lang]['vocabTitle'] for lang in LANGS}, start=True)
    for i in range(len(data['en']['vocab'])):
        add('vocab', {lang: data[lang]['vocab'][i] for lang in LANGS})
    add('heading', {lang: data[lang]['checkTitle'] for lang in LANGS}, start=True)
    for i in range(len(data['en']['questions'])):
        add('body', {lang: f'{i+1}. {data[lang]["questions"][i]}' for lang in LANGS})
    add('heading', {lang: data[lang]['talkTitle'] for lang in LANGS}, start=True)
    add('note', {lang: data[lang]['frame'] for lang in LANGS})
    return blocks


def paragraph(block, lang, size):
    kind = block['kind']
    font = 'ReaderUnicode' if lang in ('ja', 'ko', 'zh') else 'Helvetica'
    heading = kind == 'heading'
    if heading and font == 'Helvetica':
        font = 'Helvetica-Bold'
    value = block['values'][lang]
    if kind == 'vocab':
        text = '<b>' + escape(value[0]) + '</b> - ' + escape(value[1])
    else:
        text = escape(value)
    style = ParagraphStyle(
        'pdf', fontName=font, fontSize=size + (1 if heading else 0),
        leading=(size + (1 if heading else 0)) * 1.18,
        textColor=INK if heading else MUTED if kind == 'note' else HexColor('#202d32'),
        alignment=TA_LEFT, wordWrap='CJK' if lang in ('ja', 'ko', 'zh') else None,
        splitLongWords=True, allowWidows=0, allowOrphans=0,
    )
    return Paragraph(text, style)


def measure(blocks, langs, width, size):
    rows = []
    for block in blocks:
        paras = [paragraph(block, lang, size) for lang in langs]
        heights = [p.wrap(width, PAGE_H)[1] for p in paras]
        before = 4 if block['kind'] == 'heading' else 0
        after = 2
        rows.append({'paras': paras, 'heights': heights,
                     'height': max(heights) + before + after, 'before': before,
                     'start': block.get('start', False)})
    return rows


def split_rows(rows, capacity):
    """Balance two pages/columns without separating a heading from its paragraph."""
    candidates = []
    total = sum(r['height'] for r in rows)
    left = 0
    for i, row in enumerate(rows[:-1], 1):
        left += row['height']
        right = total - left
        if row['start']:
            continue
        if max(left, right) <= capacity:
            # Prefer a complete topic at the break when it fits comfortably.
            penalty = 0 if rows[i]['start'] else 45
            candidates.append((abs(left-right) + penalty, i))
    if not candidates:
        raise ValueError(f'Content cannot fit legibly: {total:.0f}pt for two {capacity:.0f}pt frames')
    _, index = min(candidates)
    return rows[:index], rows[index:]


def draw_rows(c, rows, xs, top, width):
    y = top
    for row in rows:
        y -= row['before']
        for x, para, height in zip(xs, row['paras'], row['heights']):
            para.drawOn(c, x, y - height)
        y -= row['height'] - row['before']
    assert y >= 42, f'Content overlaps the footer: {y}'


def page_header(c, data, sphere, step, lang, pages, number):
    accent = HexColor(ACCENTS[sphere])
    c.setFillColor(accent)
    c.rect(MARGIN, PAGE_H-30, PAGE_W-2*MARGIN, 3, fill=1, stroke=0)
    c.setFillColor(MUTED)
    c.setFont('Helvetica-Bold', 8)
    c.drawString(MARGIN, PAGE_H-47, f'EARTH EXPLORERS  /  GRADE 4  /  STEP {step}')
    title = data['en']['coverTitle'].title()
    c.setFillColor(INK)
    c.setFont('Helvetica-Bold', 21)
    c.drawString(MARGIN, PAGE_H-73, title)
    label = 'English' if lang == 'en' else 'English + ' + NAMES[lang]
    c.setFillColor(MUTED)
    c.setFont('Helvetica', 8)
    c.drawRightString(PAGE_W-MARGIN, PAGE_H-46, f'{label}  |  {number} / {pages}')
    if lang != 'en':
        font = 'ReaderUnicode' if lang in ('ja', 'ko', 'zh') else 'Helvetica-Bold'
        p = Paragraph(escape(data[lang]['coverTitle']), ParagraphStyle('title', fontName=font, fontSize=13, leading=16, textColor=accent))
        w = (PAGE_W-2*MARGIN-GAP)/2
        _, h = p.wrap(w, 100)
        p.drawOn(c, PAGE_W-MARGIN-w, PAGE_H-73-h+12)
    c.setFont('Helvetica', 8)
    c.drawString(MARGIN, PAGE_H-87, 'Name: ____________________________    Date: ____________________')
    if lang != 'en':
        c.setFont('Helvetica-Bold', 8)
        c.drawString(MARGIN, PAGE_H-102, 'ENGLISH')
        c.drawString((PAGE_W+GAP)/2, PAGE_H-102, NAMES[lang].upper())
        top = PAGE_H-110
    else:
        top = PAGE_H-102
    c.setStrokeColor(RULE)
    c.line(MARGIN, 32, PAGE_W-MARGIN, 32)
    c.setFont('Helvetica', 7)
    c.setFillColor(MUTED)
    c.drawString(MARGIN, 20, 'Full reading text, vocabulary and questions. Classroom text edition.')
    c.linkURL(f'https://lenguajelabs-design.github.io/Grade-4-The-Earth-Spheres/{sphere}{"-step-2" if step == 2 else ""}.html', (MARGIN, 15, PAGE_W-MARGIN, 29), relative=0)
    c.drawRightString(PAGE_W-MARGIN, 20, 'Earth Explorers | Read online')
    return top


def build_pdf(data, sphere, step, lang, pages):
    blocks = blocks_for(data)
    bilingual = lang != 'en'
    columns = bilingual or pages == 1
    width = (PAGE_W-2*MARGIN-GAP)/2 if columns else PAGE_W-2*MARGIN
    langs = ('en', lang) if bilingual else ('en',)
    top = PAGE_H-(110 if bilingual else 102)
    capacity = top-45
    sizes = (12, 11.75, 11.5, 11.25, 11, 10.75, 10.5) if bilingual or pages == 1 else (14, 13.5, 13, 12.5, 12)
    for size in sizes:
        rows = measure(blocks, langs, width, size)
        try:
            frames = split_rows(rows, capacity)
            break
        except ValueError:
            if size == sizes[-1]:
                raise ValueError(f'{sphere} Step {step}, {lang}, {pages} pages does not fit')
    output = BytesIO()
    c = canvas.Canvas(output, pagesize=A4, invariant=1, pageCompression=1)
    c.setTitle(f'{data["en"]["coverTitle"].title()} - Step {step} - {"English + " if bilingual else ""}{NAMES[lang]} - {pages} page{"s" if pages == 2 else ""}')
    c.setAuthor('Earth Explorers')
    c.setSubject('Grade 4 classroom reader; full passages, vocabulary, questions and sentence frame')
    if pages == 1:
        top = page_header(c, data, sphere, step, lang, pages, 1)
        draw_rows(c, frames[0], [MARGIN], top, width)
        draw_rows(c, frames[1], [MARGIN+width+GAP], top, width)
        c.showPage()
    else:
        for number, frame in enumerate(frames, 1):
            top = page_header(c, data, sphere, step, lang, pages, number)
            xs = [MARGIN, MARGIN+width+GAP] if bilingual else [MARGIN]
            draw_rows(c, frame, xs, top, width)
            c.showPage()
    c.save()
    stem = f'{sphere}-step-{step}-{lang}-{pages}-page{"s" if pages == 2 else ""}.pdf'
    (OUT/stem).write_bytes(output.getvalue())
    return stem, size


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--unicode-font', type=Path, default=os.environ.get('EARTH_PDF_UNICODE_FONT', '/Library/Fonts/Arial Unicode.ttf'))
    args = parser.parse_args()
    if not args.unicode_font.is_file():
        parser.error('Pass --unicode-font with a TrueType font covering Japanese, Korean and Chinese. See tools/README.md.')
    register_fonts(args.unicode_font)
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {'version': 1, 'readers': {}}
    for sphere in SPHERES:
        for step in (1, 2):
            data = load_reader(sphere, step)
            source = (ROOT/'content'/f'{sphere}.json').read_bytes()
            if step == 2:
                source += (ROOT/'content'/'step2'/f'{sphere}.json').read_bytes()
            record = {'source_sha256': sha256(source).hexdigest(), 'files': []}
            for lang, pages in [('en', 1), *[(lang, 2) for lang in LANGS]]:
                name, size = build_pdf(data, sphere, step, lang, pages)
                record['files'].append({'path': name, 'language': lang, 'pages': pages,
                                        'sha256': sha256((OUT/name).read_bytes()).hexdigest(), 'body_size': size})
                print(f'{name}: {pages} page(s), {size:g}pt body text')
            manifest['readers'][f'{sphere}-step-{step}'] = record
    (OUT/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')


if __name__ == '__main__':
    main()
