from pathlib import Path

from PIL import Image

# Extension -> (Pillow format, save options)
FORMATS = {
    'avif': ('AVIF', {'quality': 55}),
    'webp': ('WEBP', {'quality': 80}),
    'jpg': ('JPEG', {'quality': 85}),
}


def make_variants(src, dest_stem, width):
    """Write <dest_stem>.avif/.webp/.jpg from src, resized to `width` px wide."""
    dest_stem = Path(dest_stem)
    dest_stem.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = im.convert('RGB')
        if im.width != width:
            im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        for ext, (fmt, opts) in FORMATS.items():
            im.save(f'{dest_stem}.{ext}', fmt, **opts)


LOGO_FORMATS = ('webp', 'png')


def make_logo_variants(src, dest_stem, width=300, height=150):
    """Write <dest_stem>.webp/.png: the logo fitted into a transparent width x height box (alpha kept)."""
    dest_stem = Path(dest_stem)
    dest_stem.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = im.convert('RGBA')
        im.thumbnail((width, height), Image.LANCZOS)
        canvas = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        canvas.paste(im, ((width - im.width) // 2, (height - im.height) // 2), im)
    canvas.save(f'{dest_stem}.webp', 'WEBP', quality=85)
    canvas.save(f'{dest_stem}.png', 'PNG', optimize=True)


def remove_variants(dest_stem, exts=tuple(FORMATS)):
    for ext in exts:
        Path(f'{dest_stem}.{ext}').unlink(missing_ok=True)


def variants_exist(dest_stem, exts=tuple(FORMATS)):
    return all(Path(f'{dest_stem}.{ext}').exists() for ext in exts)


AD_FORMATS = ('webp', 'jpg')


def make_ad_variants(src, dest_stem, widths=(640, 1200)):
    """Write <dest_stem>-<w>.webp/.jpg for each width (the source is never enlarged)."""
    dest_stem = Path(dest_stem)
    dest_stem.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im = im.convert('RGB')
        for w in widths:
            out = im if im.width <= w else im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
            out.save(f'{dest_stem}-{w}.webp', 'WEBP', quality=80)
            out.save(f'{dest_stem}-{w}.jpg', 'JPEG', quality=85)
