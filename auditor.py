import json
import requests
from urllib.parse import urljoin, urlparse


def load_template():
    with open("template.json", "r", encoding="utf-8") as f:
        return json.load(f)


def calculate_group_score(checks):
    if not checks:
        return 0

    total = 0
    for check in checks:
        status = check.get("status", "fail")
        if status == "pass":
            total += 100
        elif status == "warning":
            total += 60
        else:
            total += 0

    return round(total / len(checks), 2)


def contains_any(text, variants):
    text = (text or "").lower()
    for variant in variants:
        if (variant or "").lower() in text:
            return True
    return False


def check_structure(pages):
    template = load_template()
    checks = []

    found_titles = " ".join(
        f"{p.get('title', '')} {p.get('h1', '')} {' '.join(p.get('menu_items', []))} {p.get('url', '')}"
        for p in pages
    ).lower()

    for section in template.get("sections", []):
        variants = [section.get("title", "")] + section.get("aliases", [])
        found = contains_any(found_titles, variants)

        checks.append({
            "code": section.get("code", ""),
            "rule": section.get("title", ""),
            "status": "pass" if found else "fail",
            "message": "Знайдено" if found else "Не знайдено"
        })

    return checks


def check_content(pages):
    checks = []

    total_pages = len(pages)
    if total_pages == 0:
        return [{
            "rule": "content",
            "status": "fail",
            "message": "Сторінки не знайдено"
        }]

    # Рахуємо загальні показники
    pages_without_h1 = sum(1 for p in pages if not p.get("h1"))
    pages_without_meta = sum(1 for p in pages if not p.get("meta_description"))
    pages_with_low_text = sum(1 for p in pages if p.get("text_length", 0) < 300)
    images_without_alt = sum(p.get("images_without_alt", 0) for p in pages)

    pages_with_list = sum(1 for p in pages if p.get("has_list"))
    pages_with_table = sum(1 for p in pages if p.get("has_table"))
    pages_with_images = sum(1 for p in pages if p.get("images_count", 0) > 0)
    pages_with_documents = sum(1 for p in pages if p.get("documents_count", 0) > 0)

    # Контакти
    all_emails = set()
    all_phones = set()

    for p in pages:
        all_emails.update(p.get("emails", []))
        all_phones.update(p.get("phones", []))


    checks.append({
        "rule": "H1",
        "status": "pass" if pages_without_h1 == 0 else "warning",
        "message": f"Без H1: {pages_without_h1}"
    })

    checks.append({
        "rule": "Meta description",
        "status": "pass" if pages_without_meta == 0 else "warning",
        "message": f"Без meta: {pages_without_meta}"
    })

    checks.append({
        "rule": "Текст",
        "status": "pass" if pages_with_low_text == 0 else "warning",
        "message": "Тексту достатньо" if pages_with_low_text == 0 else f"Мало тексту: {pages_with_low_text}"
    })

    checks.append({
        "rule": "Email",
        "status": "pass" if all_emails else "fail",
        "message": ", ".join(all_emails) if all_emails else "Не знайдено"
    })

    checks.append({
        "rule": "Телефон",
        "status": "pass" if all_phones else "warning",
        "message": ", ".join(all_phones) if all_phones else "Не знайдено"
    })

    checks.append({
        "rule": "Списки",
        "status": "pass" if pages_with_list > 0 else "warning",
        "message": f"Є на {pages_with_list} сторінках"
    })

    checks.append({
        "rule": "Таблиці",
        "status": "pass" if pages_with_table > 0 else "warning",
        "message": f"Є на {pages_with_table} сторінках"
    })

    checks.append({
        "rule": "Зображення",
        "status": "pass" if pages_with_images > 0 else "warning",
        "message": f"Є на {pages_with_images} сторінках"
    })

    checks.append({
        "rule": "Документи",
        "status": "pass" if pages_with_documents > 0 else "warning",
        "message": f"Є на {pages_with_documents} сторінках"
    })

    checks.append({
        "rule": "Alt у зображень",
        "status": "pass" if images_without_alt == 0 else "warning",
        "message": f"Без alt: {images_without_alt}"
    })

    return checks

def get_content_page_details(pages):
    details = []

    for p in pages:
        page_url = p.get("url", "")

        page_checks = []

        # H1
        has_h1 = bool(p.get("h1"))
        page_checks.append({
            "rule": "H1",
            "status": "pass" if has_h1 else "warning",
            "message": p.get("h1", "") if has_h1 else "Немає H1"
        })

        # Meta description
        has_meta = bool(p.get("meta_description"))
        page_checks.append({
            "rule": "Meta description",
            "status": "pass" if has_meta else "warning",
            "message": p.get("meta_description", "") if has_meta else "Немає meta description"
        })

        # Текст
        text_length = p.get("text_length", 0)
        page_checks.append({
            "rule": "Текст",
            "status": "pass" if text_length >= 300 else "warning",
            "message": f"Обсяг тексту: {text_length}"
        })

        # Списки
        has_list = bool(p.get("has_list"))
        page_checks.append({
            "rule": "Список",
            "status": "pass" if has_list else "warning",
            "message": "Є список" if has_list else "Немає списку"
        })

        # Таблиці
        has_table = bool(p.get("has_table"))
        page_checks.append({
            "rule": "Таблиця",
            "status": "pass" if has_table else "warning",
            "message": "Є таблиця" if has_table else "Немає таблиці"
        })

        # Зображення
        images_count = p.get("images_count", 0)
        page_checks.append({
            "rule": "Зображення",
            "status": "pass" if images_count > 0 else "warning",
            "message": f"Кількість зображень: {images_count}"
        })

        # Документи
        documents_count = p.get("documents_count", 0)
        page_checks.append({
            "rule": "Документи",
            "status": "pass" if documents_count > 0 else "warning",
            "message": f"Кількість документів: {documents_count}"
        })

        # Alt
        images_without_alt = p.get("images_without_alt", 0)
        page_checks.append({
            "rule": "Alt у зображень",
            "status": "pass" if images_without_alt == 0 else "warning",
            "message": "У всіх зображень є alt" if images_without_alt == 0 else f"Без alt: {images_without_alt}"
        })

        # Email
        emails = p.get("emails", [])
        page_checks.append({
            "rule": "Email",
            "status": "pass" if emails else "warning",
            "message": ", ".join(emails) if emails else "Email не знайдено"
        })

        # Телефон
        phones = p.get("phones", [])
        page_checks.append({
            "rule": "Телефон",
            "status": "pass" if phones else "warning",
            "message": ", ".join(phones) if phones else "Телефон не знайдено"
        })

        # Дата оновлення
        has_update_date = bool(p.get("has_update_date"))
        page_checks.append({
            "rule": "Дата оновлення",
            "status": "pass" if has_update_date else "warning",
            "message": "Дата оновлення знайдена" if has_update_date else "Дата оновлення не знайдена"
        })

        # ORCID
        if p.get("page_type") == "teacher_profile":
            has_orcid = bool(p.get("has_orcid"))
            page_checks.append({
                "rule": "ORCID",
                "status": "pass" if has_orcid else "warning",
                "message": "ORCID знайдено" if has_orcid else "ORCID не знайдено"
            })

            has_scholar = bool(p.get("has_scholar"))
            page_checks.append({
                "rule": "Google Scholar",
                "status": "pass" if has_scholar else "warning",
                "message": "Scholar знайдено" if has_scholar else "Scholar не знайдено"
            })

        # Адреса для контактів
        if p.get("page_type") == "contacts":
            has_address = bool(p.get("has_address"))
            page_checks.append({
                "rule": "Адреса",
                "status": "pass" if has_address else "warning",
                "message": "Адресу знайдено" if has_address else "Адресу не знайдено"
            })

        details.append({
            "url": page_url,
            "title": p.get("title", ""),
            "h1": p.get("h1", ""),
            "page_type": p.get("page_type", "other"),
            "checks": page_checks
        })

    return details
def check_technical(base_url, pages):
    checks = []

    parsed = urlparse(base_url)

    checks.append({
        "rule": "HTTPS",
        "status": "pass" if parsed.scheme == "https" else "fail",
        "message": "HTTPS" if parsed.scheme == "https" else "Без HTTPS"
    })

    try:
        response = requests.get(base_url, timeout=10)
        site_available = response.status_code == 200
    except Exception:
        site_available = False

    checks.append({
        "rule": "Доступність",
        "status": "pass" if site_available else "fail",
        "message": "OK" if site_available else "ERROR"
    })

    try:
        robots_url = urljoin(base_url.rstrip("/") + "/", "robots.txt")
        robots_resp = requests.get(robots_url, timeout=10)
        has_robots = robots_resp.status_code == 200
    except Exception:
        has_robots = False

    checks.append({
        "rule": "robots.txt",
        "status": "pass" if has_robots else "warning",
        "message": "Знайдено" if has_robots else "Не знайдено"
    })

    try:
        sitemap_url = urljoin(base_url.rstrip("/") + "/", "sitemap.xml")
        sitemap_resp = requests.get(sitemap_url, timeout=10)
        has_sitemap = sitemap_resp.status_code == 200
    except Exception:
        has_sitemap = False

    checks.append({
        "rule": "sitemap.xml",
        "status": "pass" if has_sitemap else "warning",
        "message": "Знайдено" if has_sitemap else "Не знайдено"
    })

    has_favicon = any(p.get("favicon") for p in pages)
    checks.append({
        "rule": "Favicon",
        "status": "pass" if has_favicon else "warning",
        "message": "Знайдено" if has_favicon else "Не знайдено"
    })

    bad_pages = [p for p in pages if p.get("status") != 200]
    checks.append({
        "rule": "Коди відповіді",
        "status": "pass" if len(bad_pages) == 0 else "warning",
        "message": "Усі 200" if len(bad_pages) == 0 else f"Помилок: {len(bad_pages)}"
    })

    return checks


def check_performance(pages):
    avg_response = [p.get("response_time_ms") for p in pages if p.get("response_time_ms") is not None]
    avg_response_time = round(sum(avg_response) / len(avg_response), 2) if avg_response else 0

    total_weight = sum(p.get("content_length", 0) for p in pages)
    total_resources = sum(
        p.get("internal_links_count", 0) + p.get("external_links_count", 0) + p.get("images_count", 0)
        for p in pages
    )

    return [
        {
            "rule": "Середній час відповіді",
            "status": "pass" if avg_response_time <= 2000 else "warning",
            "message": f"{avg_response_time} мс"
        },
        {
            "rule": "Сумарний розмір сторінок",
            "status": "pass" if total_weight <= 5000000 else "warning",
            "message": f"{total_weight} байт"
        },
        {
            "rule": "Кількість ресурсів",
            "status": "pass" if total_resources <= 500 else "warning",
            "message": f"{total_resources}"
        }
    ]


def audit_site(base_url, pages):
    structure_checks = check_structure(pages)
    content_checks = check_content(pages)
    technical_checks = check_technical(base_url, pages)
    performance_checks = check_performance(pages)
    content_page_details = get_content_page_details(pages)

    score_structure = calculate_group_score(structure_checks)
    score_content = calculate_group_score(content_checks)
    score_technical = calculate_group_score(technical_checks)
    score_performance = calculate_group_score(performance_checks)

    score_total = round(
        score_structure * 0.40 +
        score_content * 0.30 +
        score_technical * 0.20 +
        score_performance * 0.10,
        2
    )

    if score_total >= 90:
        level = "високий"
    elif score_total >= 75:
        level = "хороший"
    elif score_total >= 50:
        level = "середній"
    else:
        level = "низький"

    issues = []
    for group in [structure_checks, content_checks, technical_checks, performance_checks]:
        for item in group:
            if item["status"] in ["fail", "warning"]:
                issues.append(item["message"])

    return {
        "url": base_url,
        "template_name": load_template().get("template_name", "Шаблон"),
        "pages_scanned": len(pages),
        "score_total": score_total,
        "score_structure": score_structure,
        "score_content": score_content,
        "score_technical": score_technical,
        "score_performance": score_performance,
        "summary": {"level": level},
        "issues": issues,
        "structure_checks": structure_checks,
        "content_checks": content_checks,
        "technical_checks": technical_checks,
        "performance_checks": performance_checks,
        "content_page_details": content_page_details,
        "pages": pages
    }