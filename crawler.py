import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, urldefrag

HEADERS = {
    "User-Agent": "SiteAuditBot/1.0"
}


def normalize_url(url: str) -> str:
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"

    if path != "/" and path.endswith("/"):
        path = path[:-1]

    return f"{scheme}://{netloc}{path}"


def is_internal_url(base_netloc: str, url: str) -> bool:
    try:
        return urlparse(url).netloc.lower() == base_netloc.lower()
    except Exception:
        return False


def extract_emails(text: str):
    return re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)


def extract_phones(text: str):
    pattern = r"(\+?\d[\d\-\s\(\)]{7,}\d)"
    return re.findall(pattern, text)


def get_page_data(url: str, base_netloc: str, depth_level: int = 0):
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        content_type = response.headers.get("Content-Type", "")
        html = response.text if "text/html" in content_type.lower() else ""

        page = {
            "url": url,
            "status": response.status_code,
            "content_type": content_type,
            "response_time_ms": round(response.elapsed.total_seconds() * 1000, 2),
            "content_length": len(response.content),
            "depth_level": depth_level,
            "title": "",
            "h1": "",
            "meta_description": "",
            "text": "",
            "text_length": 0,
            "has_table": False,
            "has_list": False,
            "images_count": 0,
            "images_without_alt": 0,
            "documents_count": 0,
            "internal_links_count": 0,
            "external_links_count": 0,
            "emails": [],
            "phones": [],
            "favicon": False,
            "menu_items": [],
            "internal_links": [],
            "links": [],
            "page_type": "generic",
            "has_orcid": False,
            "has_scholar": False,
            "has_address": False,
            "has_update_date": False
        }

        if response.status_code != 200 or "text/html" not in content_type.lower():
            return page

        soup = BeautifulSoup(html, "html.parser")

        page["title"] = soup.title.get_text(strip=True) if soup.title else ""

        h1_tag = soup.find("h1")
        page["h1"] = h1_tag.get_text(strip=True) if h1_tag else ""

        meta_desc = soup.find("meta", attrs={"name": "description"})
        if meta_desc and meta_desc.get("content"):
            page["meta_description"] = meta_desc["content"].strip()

        text = soup.get_text(" ", strip=True)
        page["text"] = text
        page["text_length"] = len(text)

        page["has_table"] = soup.find("table") is not None
        page["has_list"] = soup.find(["ul", "ol"]) is not None

        images = soup.find_all("img")
        page["images_count"] = len(images)
        page["images_without_alt"] = sum(1 for img in images if not img.get("alt", "").strip())

        links = []
        internal_links = []
        docs = 0
        menu_items = []

        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            full_url = urljoin(url, href)
            full_url, _ = urldefrag(full_url)

            if full_url.startswith(("mailto:", "tel:", "javascript:")):
                continue

            if not full_url.startswith(("http://", "https://")):
                continue

            links.append(full_url)

            text_link = a.get_text(" ", strip=True)
            if text_link:
                menu_items.append(text_link)

            if is_internal_url(base_netloc, full_url):
                internal_links.append(full_url)

            if re.search(r"\.(pdf|doc|docx|xls|xlsx|ppt|pptx)$", full_url, re.I):
                docs += 1

        page["links"] = list(dict.fromkeys(links))
        page["internal_links"] = list(dict.fromkeys(internal_links))
        page["internal_links_count"] = len(page["internal_links"])
        page["external_links_count"] = len([u for u in links if not is_internal_url(base_netloc, u)])
        page["documents_count"] = docs
        page["emails"] = list(dict.fromkeys(extract_emails(text + " " + html)))
        page["phones"] = list(dict.fromkeys(extract_phones(text)))
        page["favicon"] = soup.find("link", rel=lambda x: x and "icon" in str(x).lower()) is not None

        nav = soup.find("nav")
        if nav:
            page["menu_items"] = [a.get_text(" ", strip=True) for a in nav.find_all("a") if a.get_text(strip=True)]
        else:
            page["menu_items"] = list(dict.fromkeys(menu_items[:30]))

        lower_text = text.lower()
        lower_url = url.lower()
        title_h1_text = f"{page['title']} {page['h1']}".lower()
        all_links_text = " ".join(page["links"]).lower() if page.get("links") else ""

        # ORCID / Scholar
        page["has_orcid"] = "orcid.org" in html.lower() or "orcid" in lower_text or "orcid.org" in all_links_text
        page["has_scholar"] = (
            "scholar.google" in html.lower()
            or "google scholar" in lower_text
            or "scholar.google" in all_links_text
        )

        # Адреса
        address_keywords = [
            "адрес", "адреса", "місцезнаходження", "location",
            "вул.", "улица", "street", "просп.", "площа"
        ]
        page["has_address"] = any(word in lower_text for word in address_keywords)

        # Дата оновлення
        date_patterns = [
            r"\b\d{2}\.\d{2}\.\d{4}\b",
            r"\b\d{4}-\d{2}-\d{2}\b",
            r"\b\d{2}/\d{2}/\d{4}\b",
        ]
        page["has_update_date"] = any(re.search(pattern, text) for pattern in date_patterns)

        # Визначення типу сторінки
        if any(word in title_h1_text or word in lower_url for word in ["контакти", "контакты", "contacts"]):
            page["page_type"] = "contacts"
        elif any(word in title_h1_text or word in lower_url for word in ["розклад", "расписание", "schedule"]):
            page["page_type"] = "schedule"
        elif any(word in title_h1_text or word in lower_url for word in ["освітня програма", "образовательная программа", "program"]):
            page["page_type"] = "education_program"
        elif any(word in title_h1_text or word in lower_url for word in ["викладач", "преподаватель", "teacher", "staff", "персональна сторінка"]):
            page["page_type"] = "teacher_profile"
        else:
            page["page_type"] = "generic"

        return page

    except Exception:
        return {
            "url": url,
            "status": 0,
            "content_type": "",
            "response_time_ms": None,
            "content_length": 0,
            "depth_level": depth_level,
            "title": "",
            "h1": "",
            "meta_description": "",
            "text": "",
            "text_length": 0,
            "has_table": False,
            "has_list": False,
            "images_count": 0,
            "images_without_alt": 0,
            "documents_count": 0,
            "internal_links_count": 0,
            "external_links_count": 0,
            "emails": [],
            "phones": [],
            "favicon": False,
            "menu_items": [],
            "internal_links": [],
            "links": [],
            "page_type": "generic",
            "has_orcid": False,
            "has_scholar": False,
            "has_address": False,
            "has_update_date": False
        }


def crawl_site(base_url: str, max_pages: int = 20, max_depth: int = 1):
    base_url = normalize_url(base_url)
    base_netloc = urlparse(base_url).netloc

    visited = set()
    queue = [(base_url, 0)]
    pages = []

    while queue and len(pages) < max_pages:
        current_url, depth = queue.pop(0)
        current_url = normalize_url(current_url)

        if current_url in visited or depth > max_depth:
            continue

        visited.add(current_url)
        page = get_page_data(current_url, base_netloc, depth)
        pages.append(page)

        if page.get("status") == 200 and "text/html" in page.get("content_type", "").lower():
            for link in page.get("internal_links", [])[:20]:
                normalized = normalize_url(link)
                if normalized not in visited:
                    queue.append((normalized, depth + 1))

    return pages