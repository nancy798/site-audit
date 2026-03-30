import json
import os
from datetime import datetime
from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from openpyxl import Workbook
from crawler import crawl_site
from auditor import audit_site

app = FastAPI()

SITES_FILE = "sites.json"
RUNS_FILE = "runs.json"
EXPORTS_DIR = "exports"

os.makedirs(EXPORTS_DIR, exist_ok=True)


def load_json_list(filepath):
    if not os.path.exists(filepath):
        return []

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_json_list(filepath, data):
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_sites():
    return load_json_list(SITES_FILE)


def save_sites(sites):
    save_json_list(SITES_FILE, sites)


def load_runs():
    return load_json_list(RUNS_FILE)


def save_runs(runs):
    save_json_list(RUNS_FILE, runs)


def export_report_to_excel(report):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"audit_report_{timestamp}.xlsx"
    filepath = os.path.join(EXPORTS_DIR, filename)

    wb = Workbook()

    ws = wb.active
    ws.title = "Summary"
    ws.append(["Параметр", "Значення"])
    ws.append(["URL", report.get("url", "")])
    ws.append(["Шаблон", report.get("template_name", "")])
    ws.append(["Перевірено сторінок", report.get("pages_scanned", 0)])
    ws.append(["Загальний бал", report.get("score_total", 0)])
    ws.append(["Структура", report.get("score_structure", 0)])
    ws.append(["Контент", report.get("score_content", 0)])
    ws.append(["Технічний стан", report.get("score_technical", 0)])
    ws.append(["Продуктивність", report.get("score_performance", 0)])
    ws.append(["Рівень", report.get("summary", {}).get("level", "")])

    ws2 = wb.create_sheet("Structure checks")
    ws2.append(["Правило", "Статус", "Повідомлення"])
    for item in report.get("structure_checks", []):
        ws2.append([item.get("rule", item.get("code", "")), item.get("status", ""), item.get("message", "")])

    ws3 = wb.create_sheet("Content checks")
    ws3.append(["Правило", "Статус", "Повідомлення"])
    for item in report.get("content_checks", []):
        ws3.append([item.get("rule", item.get("code", "")), item.get("status", ""), item.get("message", "")])

    ws4 = wb.create_sheet("Technical checks")
    ws4.append(["Правило", "Статус", "Повідомлення"])
    for item in report.get("technical_checks", []):
        ws4.append([item.get("rule", item.get("code", "")), item.get("status", ""), item.get("message", "")])

    ws5 = wb.create_sheet("Performance checks")
    ws5.append(["Правило", "Статус", "Повідомлення"])
    for item in report.get("performance_checks", []):
        ws5.append([item.get("rule", item.get("code", "")), item.get("status", ""), item.get("message", "")])

    ws6 = wb.create_sheet("Discovered pages")
    ws6.append(["URL", "Статус", "Title", "H1", "Meta description", "Text length"])
    for page in report.get("pages", []):
        ws6.append([
            page.get("url", ""),
            page.get("status", ""),
            page.get("title", ""),
            page.get("h1", ""),
            page.get("meta_description", ""),
            page.get("text_length", 0)
        ])

    ws7 = wb.create_sheet("Issues")
    ws7.append(["Проблеми та попередження"])
    for issue in report.get("issues", []):
        ws7.append([issue])

    ws8 = wb.create_sheet("Runs history")
    ws8.append(["Дата", "URL", "Статус", "Сторінки", "Загальний бал", "Рівень", "Проблем"])
    for run in load_runs():
        ws8.append([
            run.get("started_at", ""),
            run.get("url", ""),
            run.get("status", ""),
            run.get("pages_scanned", 0),
            run.get("score_total", 0),
            run.get("level", ""),
            run.get("issues_count", 0)
        ])

    wb.save(filepath)
    return filepath, filename


sites = load_sites()


class Site(BaseModel):
    name: str
    url: str


@app.get("/")
def root():
    return {"status": "Site Audit API"}


@app.get("/site")
def site_page():
    return FileResponse("index.html")


@app.post("/add-site")
def add_site(site: Site):
    global sites

    new_site = {
        "name": site.name.strip(),
        "url": site.url.strip()
    }

    if not new_site["name"] or not new_site["url"]:
        return {"error": "Назва і URL обов'язкові"}

    for existing in sites:
        if existing["url"].strip().lower() == new_site["url"].lower():
            return {"error": "Такий сайт уже є у списку"}

    sites.append(new_site)
    save_sites(sites)

    return {"message": "Site added", "site": new_site}


@app.get("/sites")
def get_sites():
    return load_sites()


@app.delete("/delete-site")
def delete_site(url: str = Query(...)):
    global sites

    sites = load_sites()
    original_count = len(sites)

    sites = [site for site in sites if site.get("url", "").strip().lower() != url.strip().lower()]

    if len(sites) == original_count:
        return {"error": "Сайт не знайдено"}

    save_sites(sites)
    return {"message": "Site deleted"}


@app.get("/runs")
def get_runs():
    runs = load_runs()
    runs.sort(key=lambda x: x.get("started_at", ""), reverse=True)
    return runs


@app.get("/runs/{run_id}")
def get_run_detail(run_id: str):
    runs = load_runs()

    for run in runs:
        if run.get("id") == run_id:
            if "full_report" in run:
                return run["full_report"]
            return {"error": "Для цього запуску немає повного звіту"}

    return {"error": "Запуск не знайдено"}


@app.post("/audit")
def run_audit(url: str = Query(...)):
    started_at = datetime.now().isoformat(timespec="seconds")
    run_id = datetime.now().strftime("%Y%m%d%H%M%S%f")

    try:
        pages = crawl_site(url, max_pages=10, max_depth=1)
        report = audit_site(url, pages)

        run_record = {
            "id": run_id,
            "url": url,
            "started_at": started_at,
            "status": "completed",
            "pages_scanned": report.get("pages_scanned", 0),
            "score_total": report.get("score_total", 0),
            "score_structure": report.get("score_structure", 0),
            "score_content": report.get("score_content", 0),
            "score_technical": report.get("score_technical", 0),
            "score_performance": report.get("score_performance", 0),
            "level": report.get("summary", {}).get("level", "-"),
            "issues_count": len(report.get("issues", [])),
            "full_report": report
        }

        runs = load_runs()
        runs.append(run_record)
        save_runs(runs)

        return report

    except Exception as e:
        error_result = {"error": str(e)}

        run_record = {
            "id": run_id,
            "url": url,
            "started_at": started_at,
            "status": "failed",
            "pages_scanned": 0,
            "score_total": 0,
            "score_structure": 0,
            "score_content": 0,
            "score_technical": 0,
            "score_performance": 0,
            "level": "помилка",
            "issues_count": 1,
            "full_report": error_result
        }

        runs = load_runs()
        runs.append(run_record)
        save_runs(runs)

        return error_result


@app.post("/export-excel")
def export_excel(url: str = Query(...)):
    try:
        pages = crawl_site(url, max_pages=10, max_depth=1)
        report = audit_site(url, pages)
        filepath, filename = export_report_to_excel(report)
        return {
            "message": "Excel файл створено",
            "filename": filename,
            "download_url": f"/download-export?filename={filename}"
        }
    except Exception as e:
        return {"error": str(e)}


@app.get("/download-export")
def download_export(filename: str = Query(...)):
    filepath = os.path.join(EXPORTS_DIR, filename)

    if not os.path.exists(filepath):
        return {"error": "Файл не знайдено"}

    return FileResponse(
        path=filepath,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )