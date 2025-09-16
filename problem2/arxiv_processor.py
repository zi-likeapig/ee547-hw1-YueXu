import sys, json, time, os, re
from datetime import datetime, timezone
from urllib import request, error
from xml.etree import ElementTree as ET

STOPWORDS = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
             'of', 'with', 'by', 'from', 'up', 'about', 'into', 'through', 'during',
             'is', 'are', 'was', 'were', 'be', 'been', 'being', 'have', 'has', 'had',
             'do', 'does', 'did', 'will', 'would', 'could', 'should', 'may', 'might',
             'can', 'this', 'that', 'these', 'those', 'i', 'you', 'he', 'she', 'it',
             'we', 'they', 'what', 'which', 'who', 'when', 'where', 'why', 'how',
             'all', 'each', 'every', 'both', 'few', 'more', 'most', 'other', 'some',
             'such', 'as', 'also', 'very', 'too', 'only', 'so', 'than', 'not'}

ARXIV_ENDPOINT = "http://export.arxiv.org/api/query"

def get_iso_utc_timestamp():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

def write_log(log_fd, message):
    timestamp = get_iso_utc_timestamp()
    log_fd.write(f"[{timestamp}] {message}\n")
    log_fd.flush()

# fetch XML from arXiv API with retry on rate limiting
def fetch_arxiv_xml(url: str, max_retries: int = 3, sleep_secs: int = 3):
    while True:
        try:
            with request.urlopen(url, timeout=10) as response:
                content = response.read()   # bytes
                xml_content = content.decode('utf-8')
                # print(xml_content) 
                return xml_content
        
        # handle rate limiting (HTTP 429)
        except error.HTTPError as e:
            if max_retries == 0:
                raise

            if e.code == 429:
                max_retries -= 1
                time.sleep(sleep_secs)
                continue
        
        except Exception as e:
            raise 
                
# parse XML and extract entries
def parse_arxiv_response(xml_content: str, log_fd):
    entries = []
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as e:
        write_log(log_fd, f"ERROR Invalid XML: {e}")
        return entries
    
    ns = {'atom': 'http://www.w3.org/2005/Atom'}

    for entry in root.findall('atom:entry', ns):
        try:
            paper = {}
        
            # paper ID
            id_elem = entry.find('atom:id', ns)
            if id_elem is None:
                write_log(log_fd, "WARNING Missing <id>, skipping entry")
                continue
            paper['id'] = id_elem.text.split('/')[-1]    # extract just the ID portion after the last ‘/’
            
            # title
            title_elem = entry.find('atom:title', ns)
            if title_elem is None:
                write_log(log_fd, f"WARNING Missing <title> for {paper['id']}, skipping entry")
                continue
            paper['title'] = ' '.join(title_elem.text.split())
            
            # authors
            authors = []
            for author in entry.findall('atom:author', ns):
                name_elem = author.find('atom:name', ns)
                if name_elem is not None and name_elem.text:
                    authors.append(name_elem.text.strip())
            if authors is None:
                write_log(log_fd, f"WARNING Missing <authors> for {paper['id']}, skipping entry")
                continue
            paper['authors'] = authors

            # abstract
            abstract_elem = entry.find('atom:summary', ns)
            if abstract_elem is None:
                write_log(log_fd, f"WARNING Missing <summary> for {paper['id']}, skipping entry")
                continue
            paper['abstract'] = ' '.join(abstract_elem.text.split())

            # categories
            categories = []
            for cat in entry.findall('atom:category', ns):
                term = cat.get('term')
                if term is not None:
                    categories.append(term)
            if not categories:
                write_log(log_fd, f"WARNING Missing <category> for {paper['id']}, skipping entry")
                continue
            paper['categories'] = categories

            # published data
            published_elem = entry.find('atom:published', ns)
            if published_elem is None:
                write_log(log_fd, f"WARNING Missing <published> for {paper['id']}, skipping entry")
                continue
            paper['published'] = published_elem.text

            # updated date
            updated_elem = entry.find('atom:updated', ns)
            if updated_elem is None:
                write_log(log_fd, f"WARNING Missing <updated> for {paper['id']}, skipping entry")
                continue
            paper['updated'] = updated_elem.text
            
            entries.append(paper)
        
        except Exception as e:
            write_log(log_fd, f"ERROR Exception paresing entry: {e}")
            continue
    
    return entries


WORD_RE = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*") # word with possible hyphen
SENT_SPLIT_RE = re.compile(r"[.!?]+")    # split sentences

def tokenize_words(text: str):
    return WORD_RE.findall(text)

def split_sentences(text: str):
    sentences = SENT_SPLIT_RE.split(text)
    return [s.strip() for s in sentences if s.strip()]


def analyze_one_abstract(abstract: str):
    abstract_stats = {}

    abs_words = tokenize_words(abstract)
    abs_sentences = split_sentences(abstract)

    abstract_stats['total_words'] = len(abs_words)
    abstract_stats['unique_words'] = len(set(w.lower() for w in abs_words))
    abstract_stats['avg_word_length'] = sum(len(w) for w in abs_words) / len(abs_words) if abs_words else 0.0
    
    abstract_stats['total_sentences'] = len(abs_sentences)
    abstract_stats['avg_words_per_sentence'] = sum(len(tokenize_words(s)) for s in abs_sentences) / len(abs_sentences) if abs_sentences else 0.0
    
    return abstract_stats, abs_words


def analyze_all_abstracts(all_abs_words):
    corpus_stats = {}
    technical_terms = {}

    corpus_stats['total_abstracts'] = len(all_abs_words)
    corpus_stats['total_words'] = sum(len(words) for words in all_abs_words)

    total_words = 0
    total_unique_words = set()
    longest_abstract = 0
    shortest_abstract = float('inf')
    upper_words = set()
    numeric_words = set()
    hyphenated_words = set()

    for words in all_abs_words:
        total_words += len(words)
        unique_words = set(w.lower() for w in words)
        total_unique_words.update(unique_words)

        longest_abstract = max(longest_abstract, len(words))
        shortest_abstract = min(shortest_abstract, len(words))

        for w in words:
            if any(c.isupper() for c in w): 
                upper_words.add(w)
            if any(c.isdigit() for c in w): 
                numeric_words.add(w)
            if '-' in w:
                hyphenated_words.add(w)

    corpus_stats['unique_words_global'] = len(total_unique_words)
    corpus_stats['avg_abstract_length'] = total_words / len(all_abs_words) if all_abs_words else 0.0
    corpus_stats['longest_abstract_words'] = longest_abstract
    corpus_stats['shortest_abstract_words'] = shortest_abstract if shortest_abstract != float('inf') else 0
    
    technical_terms['uppercase_terms'] = sorted(upper_words)
    technical_terms['numeric_terms'] = sorted(numeric_words)
    technical_terms['hyphenated_terms'] = sorted(hyphenated_words)

    return corpus_stats, technical_terms

def cat_frequency(papers):
    cat_freq = {}
    for paper in papers:
        for cat in paper['categories']:
            cat_freq[cat] = cat_freq.get(cat, 0) + 1
    return cat_freq

def top_n_frequent_words(all_abs_words, n=50):
    word_freq = {}
    word_doc_freq = {}

    for words in all_abs_words:
        seen = set()
        for w in words:
            lw = w.lower()
            if lw in STOPWORDS:
                continue
            word_freq[lw] = word_freq.get(lw, 0) + 1
            if lw not in seen:
                word_doc_freq[lw] = word_doc_freq.get(lw, 0) + 1
                seen.add(lw)

    top_n_sorted_words = sorted(word_freq.items(), key=lambda kv: (-kv[1], kv[0]))[:n] 
    top_n_pack = [{"word": w, "frequency": c, "documents": word_doc_freq.get(w, 0)} for w, c in top_n_sorted_words]
    
    return top_n_pack


def analyze_corpus(entries, search_query, log_fd):
    papers = []
    all_abs_words = []
    all_abs_categories = []
    
    for entry in entries:
        write_log(log_fd, f"Processing paper {entry['id']}")
        abs_stats, one_abs_words = analyze_one_abstract(entry['abstract'])
        all_abs_words.append(one_abs_words)
        all_abs_categories.extend(entry['categories'])

        papers.append({
            "arxiv_id": entry['id'],
            "title": entry['title'],
            "authors": entry['authors'],
            "abstract": entry['abstract'],
            "categories": entry['categories'],
            "published": entry['published'],
            "updated": entry['updated'],
            "abstract_stats": {
                "total_words": abs_stats['total_words'],
                "unique_words": abs_stats['unique_words'],
                "total_sentences": abs_stats['total_sentences'],
                "avg_words_per_sentence": abs_stats['avg_words_per_sentence'],
                "avg_word_length": abs_stats['avg_word_length'],
            }
        })

    cat_freq = cat_frequency(papers)
    corpus_stats, technical_terms = analyze_all_abstracts(all_abs_words)
    top_50_words = top_n_frequent_words(all_abs_words, n=50)

    corpus_analysis = {
        "query": search_query,
        "papers_processed": len(entries),
        "processing_timestamp": get_iso_utc_timestamp(),
        "corpus_stats": corpus_stats,
        "top_50_words": top_50_words,
        "technical_terms": technical_terms,
        "category_distribution": cat_freq,
    }

    return papers, corpus_analysis


def main():
    if len(sys.argv) != 4:
        print("Usage: python arxiv_processor.py <search_query> <max_results> <output_dir>")
        sys.exit(1)

    search_query = sys.argv[1]
    try:
        max_results = int(sys.argv[2])
        assert 1<=max_results<=100
    except Exception:
        print("Error: max_results must be an integer in [1, 100]")
        sys.exit(2)

    output_dir = sys.argv[3]
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    paths = {
        "papers": os.path.join(output_dir, "papers.json"),
        "corpus_analysis": os.path.join(output_dir, "corpus_analysis.json"),
        "processing": os.path.join(output_dir, "processing.log"),
    }
    
    with open(paths["processing"], "w") as log_fd:
        t0 = time.time()

        write_log(log_fd, f"Starting arXiv processing for query: '[{search_query}]'")

        api_url = f"{ARXIV_ENDPOINT}?search_query={request.quote(search_query)}&start=0&max_results={max_results}"
    
        try:
            xml_content = fetch_arxiv_xml(api_url)
        except Exception as e:
            write_log(log_fd, f"ERROR Network/HTTP error: {e}")
            sys.exit(1)

        entries = parse_arxiv_response(xml_content, log_fd)
        write_log(log_fd, f"Fetched {len(entries)} results from ArXiv API")

        papers, corpus_analysis = analyze_corpus(entries, search_query, log_fd)

        with open(paths["papers"], "w", encoding="utf-8") as f:
            json.dump(papers, f, indent=2)
        
        with open(paths["corpus_analysis"], "w", encoding="utf-8") as f:
            json.dump(corpus_analysis, f, indent=2)

        t1 = time.time()
        write_log(log_fd, f"Completed processing: [{len(entries)}] papers in [{(t1-t0):.2f}] seconds")


if __name__ == "__main__":
    main()