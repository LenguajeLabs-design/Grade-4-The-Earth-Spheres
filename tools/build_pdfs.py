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
from functools import lru_cache

from PIL import Image
from reportlab import rl_config
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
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
rl_config.useA85 = False


def visual_paths(sphere):
    return [f'assets/images/{sphere}-{number}.webp' for number in (2, 4, 7 if sphere == 'atmosphere' else 6)]


def source_digest(sphere, step):
    source = (ROOT/'content'/f'{sphere}.json').read_bytes()
    if step == 2:
        source += (ROOT/'content'/'step2'/f'{sphere}.json').read_bytes()
    for path in visual_paths(sphere):
        source += (ROOT/path).read_bytes()
    return sha256(source).hexdigest()


@lru_cache(maxsize=12)
def reader_image(path, diagram):
    """Embed a print-resolution copy; original site images remain unchanged."""
    image = Image.open(ROOT/path).convert('RGB')
    image.thumbnail((1100, 850) if diagram else (600, 400))
    if diagram:
        return ImageReader(image), image.width, image.height
    stream = BytesIO()
    image.save(stream, format='JPEG', quality=76, subsampling=2)
    stream.seek(0)
    return ImageReader(stream), image.width, image.height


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


def blocks_for(data, sphere):
    """Every passage, callout, diagram key, word, question and frame is retained."""
    paths = visual_paths(sphere)
    blocks = [{'kind': 'visual', 'paths': paths[:2],
               'captions': [{lang: data[lang]['pages'][i]['caption'] for lang in LANGS} for i in (0, 2)],
               'diagram': False}]

    def add(kind, values, **extra):
        blocks.append({'kind': kind, 'values': values, **extra})

    for i, page in enumerate(data['en']['pages']):
        add('heading', {lang: f'{i+1:02d}  {data[lang]["pages"][i]["title"]}' for lang in LANGS}, start=True)
        for j in range(len(page['body'])):
            add('body', {lang: data[lang]['pages'][i]['body'][j] for lang in LANGS})
        if not page.get('diagram'):
            add('note', {lang: data[lang]['pages'][i]['callout'] for lang in LANGS})
        if i == 3:
            # Introduce the connection diagram before the final two topics.
            # Keeping its complete bilingual key beside it avoids a page-turn
            # between the picture and its explanation.
            diagram_index = 5 if sphere == 'atmosphere' else 4
            blocks.append({'kind': 'visual', 'paths': paths[2:],
                           'captions': [{lang: data[lang]['pages'][diagram_index]['caption'] for lang in LANGS}],
                           'diagram': True})
            keys = data['en']['pages'][diagram_index].get('diagram', [])
            for j in range(len(keys)):
                add('note', {lang: data[lang]['pages'][diagram_index]['diagram'][j] for lang in LANGS},
                    keep_next=j < len(keys)-1)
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


def measure_visual(block, langs):
    full_width = PAGE_W-2*MARGIN
    cell_width = (full_width-GAP)/2 if len(block['paths']) == 2 else full_width
    images = []
    for path, captions in zip(block['paths'], block['captions']):
        reader, iw, ih = reader_image(path, block['diagram'])
        limit_w, limit_h = (430, 250) if block['diagram'] else (cell_width, 120)
        scale = min(limit_w/iw, limit_h/ih)
        paras = [paragraph({'kind': 'note', 'values': captions}, lang, 8.5) for lang in langs]
        heights = [p.wrap(cell_width, PAGE_H)[1] for p in paras]
        images.append({'reader': reader, 'width': iw*scale, 'height': ih*scale,
                       'paras': paras, 'heights': heights})
    image_height = max(image['height'] for image in images)
    caption_height = max(sum(image['heights'])+2*len(langs) for image in images)
    return {'images': images, 'cell_width': cell_width, 'image_height': image_height,
            'height': image_height+caption_height+10, 'before': 0, 'start': False, 'keep_next': True}


def measure(blocks, langs, width, size):
    rows = []
    for block in blocks:
        if block['kind'] == 'visual':
            rows.append(measure_visual(block, langs))
            continue
        paras = [paragraph(block, lang, size) for lang in langs]
        heights = [p.wrap(width, PAGE_H)[1] for p in paras]
        before = 4 if block['kind'] == 'heading' else 0
        after = 2
        rows.append({'paras': paras, 'heights': heights,
                     'height': max(heights) + before + after, 'before': before,
                     'start': block.get('start', False),
                     'keep_next': block.get('start', False) or block.get('keep_next', False)})
    return rows


def split_rows(rows, capacity, pages):
    """Balance fixed page counts, keeping captions, diagrams and headings together."""
    prefix = [0]
    for row in rows:
        prefix.append(prefix[-1]+row['height'])
    target = prefix[-1]/pages
    states = {(0, 0): (0, [])}
    for page in range(1, pages+1):
        for end in range(1, len(rows)+1):
            if end < len(rows) and rows[end-1]['keep_next']:
                continue
            candidates = []
            for start in range(end):
                previous = states.get((page-1, start))
                height = prefix[end]-prefix[start]
                if previous is None or height > capacity:
                    continue
                penalty = 0 if end == len(rows) or rows[end]['start'] else 900
                candidates.append((previous[0]+(height-target)**2+penalty, previous[1]+[end]))
            if candidates:
                states[(page, end)] = min(candidates)
    result = states.get((pages, len(rows)))
    if not result:
        raise ValueError('Content and visuals do not fit at this font size')
    boundaries = [0]+result[1]
    return [rows[a:b] for a, b in zip(boundaries, boundaries[1:])]


def draw_rows(c, rows, xs, top, width):
    y = top
    for row in rows:
        if 'images' in row:
            for index, image in enumerate(row['images']):
                left = MARGIN+index*(row['cell_width']+GAP)
                x = left+(row['cell_width']-image['width'])/2
                c.drawImage(image['reader'], x, y-image['height'], width=image['width'], height=image['height'])
                caption_y = y-row['image_height']-3
                for para, height in zip(image['paras'], image['heights']):
                    para.drawOn(c, left, caption_y-height)
                    caption_y -= height+2
            y -= row['height']
            continue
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
    c.drawString(MARGIN, 20, 'Full reader with original site illustrations and diagrams.')
    c.linkURL(f'https://lenguajelabs-design.github.io/Grade-4-The-Earth-Spheres/{sphere}{"-step-2" if step == 2 else ""}.html', (MARGIN, 15, PAGE_W-MARGIN, 29), relative=0)
    c.drawRightString(PAGE_W-MARGIN, 20, 'Earth Explorers | Read online')
    return top


def build_pdf(data, sphere, step, lang, pages):
    blocks = blocks_for(data, sphere)
    bilingual = lang != 'en'
    columns = bilingual
    width = (PAGE_W-2*MARGIN-GAP)/2 if columns else PAGE_W-2*MARGIN
    langs = ('en', lang) if bilingual else ('en',)
    top = PAGE_H-(110 if bilingual else 102)
    capacity = top-45
    sizes = (12, 11.75, 11.5, 11.25, 11, 10.75, 10.5) if bilingual else (14, 13.5, 13, 12.5, 12, 11.5)
    for size in sizes:
        rows = measure(blocks, langs, width, size)
        try:
            frames = split_rows(rows, capacity, pages)
            break
        except ValueError:
            if size == sizes[-1]:
                raise ValueError(f'{sphere} Step {step}, {lang}, {pages} pages does not fit')
    output = BytesIO()
    c = canvas.Canvas(output, pagesize=A4, invariant=1, pageCompression=1)
    c.setTitle(f'{data["en"]["coverTitle"].title()} - Step {step} - {"English + " if bilingual else ""}{NAMES[lang]} - {pages} page{"s" if pages == 2 else ""}')
    c.setAuthor('Earth Explorers')
    c.setSubject('Grade 4 classroom reader; full passages, vocabulary, questions and sentence frame')
    for number, frame in enumerate(frames, 1):
        top = page_header(c, data, sphere, step, lang, pages, number)
        xs = [MARGIN, MARGIN+width+GAP] if bilingual else [MARGIN]
        draw_rows(c, frame, xs, top, width)
        c.showPage()
    c.save()
    stem = f'{sphere}-step-{step}-{lang}-{pages}-pages-illustrated.pdf'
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
    manifest = {'version': 2, 'readers': {}}
    for sphere in SPHERES:
        for step in (1, 2):
            data = load_reader(sphere, step)
            record = {'source_sha256': source_digest(sphere, step), 'visuals': visual_paths(sphere), 'files': []}
            for lang, pages in [(lang, 2 if lang == 'en' and step == 1 else 3) for lang in LANGS]:
                name, size = build_pdf(data, sphere, step, lang, pages)
                record['files'].append({'path': name, 'language': lang, 'pages': pages,
                                        'sha256': sha256((OUT/name).read_bytes()).hexdigest(), 'body_size': size})
                print(f'{name}: {pages} page(s), {size:g}pt body text')
            manifest['readers'][f'{sphere}-step-{step}'] = record
    (OUT/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')


if __name__ == '__main__':
    main()
