import multiprocessing
import re
import logging
from urllib.parse import urljoin
import requests
import os
from dotenv import load_dotenv
from pymongo import MongoClient
from pyquery import PyQuery as pq

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)

# Load environment variables from .env file
load_dotenv()
MONGO_URI = os.getenv("MONGO_URI")

# Base URL for scraping
BASE_URL = "https://ssr1.scrape.center/"
TOTAL_PAGES = 10


def scrape_page(url):
    logging.info(f"Scraping URL: {url}")
    try:
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            return response.text
        logging.error(f"Failed to retrieve {url}: Status code {response.status_code}")
    except requests.RequestException as e:
        logging.error(f"Request failed for {url}", exc_info=True)
        return None


def scrape_index(page):
    index_url = f"{BASE_URL}page/{page}"
    return scrape_page(index_url)


def scrape_detail(url):
    return scrape_page(url)


def parse_index(html):
    doc = pq(html)
    links = doc(".el-card .name")
    for link in links.items():
        href = link.attr("href")
        detail_url = urljoin(BASE_URL, href)
        yield detail_url


def parse_detail(html):
    doc = pq(html)
    cover = doc("img.cover").attr("src")
    name = doc("a > h2").text()
    categories = [item.text() for item in doc(".categories button span").items()]
    drama = doc(".drama p").text()
    score = doc("p.score").text()
    score = float(score) if score else None
    publish_at = doc(".info span:contains('上映')").text()
    match = re.search(r"(\d{4}-\d{2}-\d{2})", publish_at) if publish_at else None
    publish_at = match.group(1) if match else None

    return {
        "cover": cover,
        "name": name,
        "categories": categories,
        "drama": drama,
        "score": score,
        "publish_at": publish_at,
    }


def save_to_mongodb(data):
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=3000)
    db = client["movies"]
    collection = db["movies_collection"]
    result = collection.update_one(
        {"name": data["name"]},
        {"$set": data},
        upsert=True,
    )
    if result.upserted_id:
        logging.info(f"Inserted: {data['name']}")
    elif result.modified_count:
        logging.info(f"Updated: {data['name']}")
    else:
        logging.info(f"No changes: {data['name']}")
    client.close()


def main(page):
    html = scrape_index(page)
    detail_urls = list(parse_index(html))
    for detail_url in detail_urls:
        detail_html = scrape_detail(detail_url)
        if detail_html:
            data = parse_detail(detail_html)
            data["url"] = detail_url
            save_to_mongodb(data)


if __name__ == "__main__":
    pool = multiprocessing.Pool()
    pages = range(1, TOTAL_PAGES + 1)
    pool.map(main, pages)
    pool.close()
    pool.join()
