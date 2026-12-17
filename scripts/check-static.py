"""Verify generated static routes, local links and assets (href, src, srcset). No dependencies."""
from pathlib import Path
from html.parser import HTMLParser
import os
import re

root = Path(os.environ.get('BUILD_DIR', 'dist'))
base = os.environ.get('BASE_PATH', '/').rstrip('/')
not_found = root / '404.html'
errors = []

class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.path = path
        self.is_not_found = path == not_found
        self.lang = None
        self.h1_count = 0
        self.a_hrefs = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        if tag == 'html':
            self.lang = attr_map.get('lang')
        elif tag == 'h1':
            self.h1_count += 1
        elif tag == 'a' and attr_map.get('href'):
            self.a_hrefs.append(attr_map['href'])
        for key, raw in attrs:
            if key not in ('href', 'src', 'srcset') or not raw:
                continue
            values = [c.strip().split()[0] for c in raw.split(',') if c.strip()] if key == 'srcset' else [raw.strip()]
            for value in values:
                self.check(value)

    def check(self, value):
        if self.is_not_found:
            if value.startswith(('https://', 'mailto:', '#')):
                return
            if not value.startswith('/') or value.startswith('//'):
                errors.append(f'{self.path}: relative or disallowed URL on 404 page: {value}')
                return
        elif not value.startswith('/'):
            return
        if base and not value.startswith(base + '/'):
            errors.append(f'{self.path}: escapes deployment base: {value}')
            return
        relative = value[len(base):].split('#')[0].split('?')[0].lstrip('/')
        target = root / relative
        if target.is_dir(): target = target / 'index.html'
        if not target.is_file(): errors.append(f'{self.path}: missing {value}')

pages = list(root.rglob('*.html'))
parsed = {}
for path in pages:
    page = Page(path)
    page.feed(path.read_text())
    parsed[path] = page

if not not_found.is_file():
    errors.append(f'{not_found}: missing 404.html')
if len(pages) != 22:
    errors.append(f'Expected 22 routes, got {len(pages)}')

# Menu: sete entradas; apenas rotas internas têm uma entrada marcada como página atual.
for path in pages:
    html = path.read_text()
    items = re.findall(r'class="menu-item[^"]*"[^>]*data-section="([a-z]+)"', html)
    if path == not_found:
        if items or re.search(r'class="[^"]*\bmenu-item\b', html):
            errors.append(f'{path}: 404 page must not contain menu-item entries')
        if 'aria-current' in html:
            errors.append(f'{path}: 404 page must not contain aria-current')
        nf = parsed[path]
        if nf.lang != 'pt-BR':
            errors.append(f'{path}: expected lang="pt-BR", got {nf.lang!r}')
        if nf.h1_count != 1:
            errors.append(f'{path}: expected exactly 1 h1, got {nf.h1_count}')
        menu_href = f'{base}/'
        contato_href = f'{base}/contato/'
        non_fragment_links = [h for h in nf.a_hrefs if not h.startswith('#')]
        if menu_href not in non_fragment_links:
            errors.append(f'{path}: missing menu link {menu_href}')
        if contato_href not in non_fragment_links:
            errors.append(f'{path}: missing Contato link {contato_href}')
        extra_links = [h for h in non_fragment_links if h not in (menu_href, contato_href)]
        if extra_links:
            errors.append(f'{path}: unexpected links on 404 page: {extra_links}')
        continue
    if not items: continue
    if len(items) != 7 or 'interesses' not in items:
        errors.append(f'{path}: menu has {len(items)} entries {items}')
    expected_current = 0 if path == root / 'index.html' else 1
    if html.count('aria-current="page"') != expected_current:
        errors.append(f'{path}: expected {expected_current} current menu entries')
    if not expected_current and ('class="dial"' in html or 'class="edition"' in html or html.count('class="preview-seal"') != 1):
        errors.append(f'{path}: expected only the preview seal on the home page')

if errors: raise SystemExit('\n'.join(errors))
print(f'PASS: {len(pages)} static pages (including 404.html); local href/src targets exist; menus have 7 entries; base {base or "/"}.')
