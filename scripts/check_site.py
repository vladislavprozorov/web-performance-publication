"""Verify the assembled site and assets before handing it to a deploy job."""
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit

SITE = Path("site").resolve()


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.addresses = []

    def handle_starttag(self, tag, attrs):
        self.addresses.extend((tag, key, value) for key, value in attrs if key in {"href", "src"} and value)


metadata = json.loads((SITE / "assets/version.json").read_text())
result_page = (SITE / "results.html").read_text()
assert "Результаты измерений" in result_page, "контрольный заголовок отсутствует"
assert metadata["blocks"] == metadata["summary"][1]["pairs"]
for page in SITE.rglob("*.html"):
    links = Links()
    links.feed(page.read_text())
    for tag, key, address in links.addresses:
        url = urlsplit(address)
        if url.scheme or url.netloc:
            if key == "src" or tag == "link" and url.path.endswith(".css"):
                raise SystemExit(f"Внешняя зависимость: {page.name} {address}")
            continue
        if not url.path:
            continue
        if url.path.startswith("/"):
            raise SystemExit(f"Ссылка от корня ломает подкаталог: {page.name} {address}")
        target = (page.parent / unquote(url.path)).resolve()
        if not target.is_relative_to(SITE) or not target.exists():
            raise SystemExit(f"Ресурс не найден: {page.name} {address}")
print(f"Проверено: HTML, относительные ссылки и локальные ресурсы, данные {metadata['version']}")
