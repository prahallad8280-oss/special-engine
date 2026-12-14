import json
import os
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

STATE_FILE = Path("monitor_state.json")

SITES = [
    {
        "name": "CSIR-UGC NET",
        "pages": ["https://csirnet.nta.nic.in/"],
        "keywords": (
            "notice", "admit card", "examination", "exam", "schedule",
            "city", "scribe", "application", "result", "answer key",
            "correction", "certificate", "public"
        ),
    },
    {
        "name": "GATE 2027",
        "pages": [
            "https://gate2027.iitm.ac.in/",
            "https://gate2027.iitm.ac.in/notifications",
        ],
        "keywords": (
            "notification", "notice", "mock test", "admit card", "city",
            "examination", "exam", "result", "answer key", "response sheet",
            "schedule", "syllabus", "application", "correction", "rectification",
            "important dates", "information brochure", "score card"
        ),
    },
    {
        "name": "InPhD PhD Admissions",
        "pages": [
            "https://inphd.com/",
        ],
        "keywords": (
            "admission", "admissions", "apply", "application",
            "registration", "notification", "last date", "eligibility",
            "phd admission", "ph.d admission", "doctoral admission"
        ),
    },
    {
        "name": "MCC UG Medical Counselling",
        "pages": [
            "https://mcc.nic.in/ug-medical-counselling/",
            "https://mcc.nic.in/current-events-ug/",
            "https://mcc.nic.in/news-events-ug-medical/",
            "https://mcc.nic.in/eservices-schedule-ug/",
        ],
        "keywords": (
            "notice", "result", "schedule", "vacancy", "allotment",
            "counselling", "counseling", "neet", "mbbs", "bds",
            "nursing", "seat", "round", "registration", "choice",
            "eligible", "merit", "advisory", "document", "pdf"
        ),
    },
]


class LinkParser(HTMLParser):
    def __init__(self, page_url, keywords):
        super().__init__()
        self.page_url = page_url
        self.keywords = keywords
        self.links = []
        self.current_href = None
        self.current_text = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.current_href = dict(attrs).get("href")
            self.current_text = []

    def handle_data(self, data):
        if self.current_href is not None:
            self.current_text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.current_href is not None:
            title = " ".join(" ".join(self.current_text).split())
            href = urljoin(self.page_url, self.current_href)
            searchable = (title + " " + href).lower()
            is_phd_admission = (
                "phd" in searchable or "ph.d" in searchable or "doctoral" in searchable
            ) and any(word in searchable for word in self.keywords)
            if title and (
                (self.page_url.startswith("https://inphd.com/") and is_phd_admission)
                or (
                    not self.page_url.startswith("https://inphd.com/")
                    and any(word in searchable for word in self.keywords)
                )
            ):
                self.links.append({"title": title, "url": href})
            self.current_href = None
            self.current_text = []


def fetch_page(page_url):
    request = urllib.request.Request(
        page_url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; NoticeAlert/1.0)"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def get_current_notices():
    unique = {}
    for site in SITES:
        for page_url in site["pages"]:
            html = fetch_page(page_url)
            parser = LinkParser(page_url, site["keywords"])
            parser.feed(html)
            for item in parser.links:
                item["source"] = site["name"]
                unique[item["url"]] = item
    return unique


def send_telegram(text):
    import urllib.parse

    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": "true"
    }).encode()
    request = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode())
    if not result.get("ok"):
        raise RuntimeError(f"Telegram API error: {result}")


def main():
    current = get_current_notices()

    if STATE_FILE.exists():
        previous = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    else:
        previous = None

    if previous is None:
        print("First run: saved current notices as baseline. No old notices sent.")
    else:
        new_items = []
        initialized_sources = set()
        for old_url, old_item in previous.items():
            old_source = old_item.get("source")
            if old_source:
                initialized_sources.add(old_source)
            elif "csirnet.nta.nic.in" in old_url:
                initialized_sources.add("CSIR-UGC NET")
            elif "mcc.nic.in" in old_url:
                initialized_sources.add("MCC UG Medical Counselling")
            elif "gate2027.iitm.ac.in" in old_url:
                initialized_sources.add("GATE 2027")
            elif "inphd.com" in old_url:
                initialized_sources.add("InPhD PhD Admissions")

        for url, item in current.items():
            old_item = previous.get(url)
            if old_item is None:
                if item["source"] in initialized_sources:
                    new_items.append(item)
            elif old_item.get("title") != item["title"]:
                new_items.append(item)

        for item in new_items:
            message = (
                f"🔔 NEW {item['source']} UPDATE\n\n"
                f"{item['title']}\n\n"
                f"{item['url']}"
            )
            send_telegram(message)

        if new_items:
            print(f"Sent {len(new_items)} new or updated notice(s).")
        else:
            print("No new or updated notices found.")

    STATE_FILE.write_text(
        json.dumps(current, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


if __name__ == "__main__":
    main()
