import json
import os
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST)
API_KEY = os.environ.get("DATA_GO_KR_API_KEY", "").strip()
DATA_PATH = "data/gangnam_data.json"
GANGNAM_CODE = "11680"  # 서울특별시 강남구 법정동 코드


def load_existing():
    if os.path.exists(DATA_PATH):
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"updated_at": "", "transactions": [], "news": []}


def fetch_apt_rent(deal_ymd):
    """국토교통부 아파트 전월세 실거래가 조회"""
    if not API_KEY:
        print("API 키가 설정되지 않아 실거래가 수집을 건너뜁니다.")
        return []

    params = urllib.parse.urlencode({
        "serviceKey": API_KEY,
        "LAWD_CD": GANGNAM_CODE,
        "DEAL_YMD": deal_ymd,
        "numOfRows": 1000,
        "pageNo": 1,
    })
    url = f"https://apis.data.go.kr/1613000/RTMSDataSvcAptRent/getRTMSDataSvcAptRent?{params}"

    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        xml_data = resp.read()

    root = ET.fromstring(xml_data)
    items = []
    for item in root.findall(".//item"):
        def get_text(tag):
            el = item.find(tag)
            return el.text.strip() if el is not None and el.text else ""

        deposit_str = get_text("deposit").replace(",", "")
        monthly_str = get_text("monthlyRent").replace(",", "")
        if not deposit_str.isdigit():
            continue

        year = get_text("dealYear")
        month = get_text("dealMonth").zfill(2)
        day = get_text("dealDay").zfill(2)

        items.append({
            "id": f"{year}{month}{day}_{get_text('umdNm')}_{get_text('aptNm')}_{get_text('excluUseAr')}_{get_text('floor')}_{deposit_str}_{monthly_str}",
            "date": f"{year}-{month}-{day}",
            "dong": get_text("umdNm"),
            "apt": get_text("aptNm"),
            "area": float(get_text("excluUseAr") or 0),
            "deposit": int(deposit_str),
            "monthly": int(monthly_str or 0),
            "floor": get_text("floor"),
            "type": "전세" if int(monthly_str or 0) == 0 else "월세",
        })
    return items


def fetch_tax_news():
    """구글 뉴스 RSS로 강남 전세 및 부동산 세금 최신 기사 수집"""
    query = urllib.parse.quote("강남 전세 OR 부동산 세금 개편")
    url = f"https://news.google.com/rss/search?q={query}&hl=ko&gl=KR&ceid=KR:ko"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})

    news_list = []
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            root = ET.fromstring(resp.read())
        for item in root.findall(".//item")[:10]:
            news_list.append({
                "title": item.findtext("title", ""),
                "link": item.findtext("link", ""),
                "pubDate": item.findtext("pubDate", ""),
            })
    except Exception as e:
        print(f"뉴스 수집 중 오류: {e}")
    return news_list


def main():
    os.makedirs("data", exist_ok=True)
    db = load_existing()

    this_month = NOW.strftime("%Y%m")
    prev_month = (NOW.replace(day=1) - timedelta(days=1)).strftime("%Y%m")

    existing_map = {tx["id"]: tx for tx in db.get("transactions", [])}
    for ym in [prev_month, this_month]:
        try:
            fetched = fetch_apt_rent(ym)
            for tx in fetched:
                existing_map[tx["id"]] = tx
            print(f"{ym} 데이터 {len(fetched)}건 확인")
        except Exception as e:
            print(f"{ym} 조회 오류: {e}")

    merged = sorted(existing_map.values(), key=lambda x: x["date"], reverse=True)
    db["updated_at"] = NOW.strftime("%Y-%m-%d %H:%M KST")
    db["transactions"] = merged
    db["news"] = fetch_tax_news()

    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)

    print(f"업데이트 완료: 총 {len(merged)}건 누적됨 ({db['updated_at']})")


if __name__ == "__main__":
    main()
