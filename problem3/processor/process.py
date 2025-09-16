import sys, json, time, os, re
from datetime import datetime, timezone

def get_iso_utc_timestamp():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

def strip_html(html_content):
    """Remove HTML tags and extract text."""
    # Remove script and style elements
    html_content = re.sub(r'<script[^>]*>.*?</script>', '', html_content, flags=re.DOTALL | re.IGNORECASE)
    html_content = re.sub(r'<style[^>]*>.*?</style>', '', html_content, flags=re.DOTALL | re.IGNORECASE)
    
    # Extract links before removing tags
    links = re.findall(r'href=[\'"]?([^\'" >]+)', html_content, flags=re.IGNORECASE)
    
    # Extract images
    images = re.findall(r'src=[\'"]?([^\'" >]+)', html_content, flags=re.IGNORECASE)
    
    # Remove HTML tags
    text = re.sub(r'<[^>]+>', ' ', html_content)
    
    # Clean whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    
    return text, links, images


def get_html_files(raw_html_dir):
    files = [f for f in os.listdir(raw_html_dir) if f.startswith("page_") and f.endswith(".html")]
    files_sorted = sorted(
        files,
        key=lambda f: int(re.search(r'page_(\d+)\.html', f).group(1))
        if re.search(r'page_(\d+)\.html', f) else 10**9
    )
    raw_html_files = [os.path.join(raw_html_dir, f) for f in files_sorted]
    return raw_html_files

WORD_RE = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*") # word with possible hyphen
SENT_SPLIT_RE = re.compile(r"[.!?]+")    # split sentences
PARA_SPLIT_RE = re.compile(r"<p[^>]*>(.*?)</p>", flags=re.DOTALL | re.IGNORECASE) # split paragraphs

def tokenize_words(text: str):
    return WORD_RE.findall(text)

def split_sentences(text: str):
    sentences = SENT_SPLIT_RE.split(text)
    return [s.strip() for s in sentences if s.strip()]

def split_paragraphs(html_content: str):
    return PARA_SPLIT_RE.findall(html_content)

def one_html_statistics(text, html_content):
    statistics = {}

    words = tokenize_words(text)
    sentences = split_sentences(text)
    paragraphs = split_paragraphs(html_content)
    
    statistics['word_count'] = len(words)
    statistics['sentence_count'] = len(sentences)
    statistics['paragraph_count'] = len(paragraphs)
    statistics['avg_word_length'] = (sum(len(w) for w in words)) / len(words) if words else 0.0

    return statistics


def process_one_html(file_path):
    output_dir = f"/shared/processed"
    file_name = os.path.basename(file_path)
    base = os.path.splitext(file_name)[0]
    output_file = os.path.join(output_dir, f"{base}.json")

    with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
        html_content = f.read()

    text, links, images = strip_html(html_content)
    statistics = one_html_statistics(text, html_content)

    record = {
        "source_file": file_name,
        "text": text,
        "statistics": statistics,
        "links": links,
        "images": images,
        "processed_at": get_iso_utc_timestamp(),
    }

    with open(output_file, "w", encoding="utf-8") as fw:
        json.dump(record, fw, ensure_ascii=False, indent=2)



def main():
    print(f"[{get_iso_utc_timestamp()}] Processor starting", flush=True)
    
    # Wait for fetch_complete file
    fetch_complete = "/shared/status/fetch_complete.json"
    while not os.path.exists(fetch_complete):
        print(f"Waiting for {fetch_complete}...", flush=True)
        time.sleep(2)
    
    # Load fetched html files
    raw_html_dir = "/shared/raw"
    raw_html_files = get_html_files(raw_html_dir)

    # Create output directory
    os.makedirs("/shared/processed", exist_ok=True)
    os.makedirs("/shared/status", exist_ok=True)

    # abstract text, links, images from each HTML
    results = []
    for path in raw_html_files:
        file_name = os.path.basename(path)
        try:
            print(f"Processing {file_name}...", flush=True)
            process_one_html(path)
            results.append({
                "html": file_name,
                "status": "success"
            })
        except Exception as e:
            results.append({
                "html": file_name,
                "error": str(e),
                "status": "failed"
            })
        time.sleep(1)  # Rate limiting
    
    # Write completion status
    status = {
        "timestamp": get_iso_utc_timestamp(),
        "htmls_processed": len(raw_html_files),
        "successful": sum(1 for r in results if r["status"] == "success"),
        "failed": sum(1 for r in results if r["status"] == "failed"),
        "results": results
    }
    
    with open("/shared/status/process_complete.json", 'w', encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)
    
    print(f"[{get_iso_utc_timestamp()}] Processor complete", flush=True)


if __name__ == "__main__":
    main()