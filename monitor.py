import json
import os
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

SITE_URL = "https://csirnet.nta.nic.in/"
STATE_FILE = Path("monitor_state.json")

KEYWORDS = (
    "notice", "admit card", "examination", "exam", "schedule",
    "city", "scribe", "application", "result", "answer key",
    "correction", "certificate", "public"
)


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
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
            href = urljoin(SITE_URL, self.current_href)
            searchable = (title + " " + href).lower()
            if title and any(word in searchable for word in KEYWORDS):
                self.links.append({"title": title, "url": href})
            self.current_href = None
            self.current_text = []


def get_current_notices():
    request = urllib.request.Request(
        SITE_URL,
        headers={"User-Agent": "Mozilla/5.0 (compatible; NoticeAlert/1.0)"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        html = response.read().decode("utf-8", errors="replace")

    parser = LinkParser()
    parser.feed(html)

    # Remove duplicate links while preserving their first occurrence.
    unique = {}
    for item in parser.links:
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
        new_items = [
            item for url, item in current.items()
            if url not in previous
        ]
    else:
        previous = {}
        new_items = []

    if new_items:
        for item in new_items:
            message = (
                "🔔 NEW CSIR-UGC NET UPDATE\n\n"
                f"{item['title']}\n\n"
                f"{item['url']}"
            )
            send_telegram(message)
        print(f"Sent {len(new_items)} new update(s).")
    elif not previous:
        print("First run: saved the current notices as a baseline. No old notices sent.")
    else:
        print("No new CSIR-UGC NET updates found.")

    STATE_FILE.write_text(
        json.dumps(current, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


if __name__ == "__main__":
    main()
