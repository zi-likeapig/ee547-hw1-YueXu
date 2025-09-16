import sys, json, time, os, re
from datetime import datetime, timezone

def get_iso_utc_timestamp():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

WORD_RE = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*") # word with possible hyphen
SENT_SPLIT_RE = re.compile(r"[.!?]+")    # split sentences

def tokenize_words(text: str):
    return WORD_RE.findall(text)

def split_sentences(text: str):
    sentences = SENT_SPLIT_RE.split(text)
    return [s.strip() for s in sentences if s.strip()]

def jaccard_similarity(doc1_words, doc2_words):
    """Calculate Jaccard similarity between two documents."""
    set1 = set(doc1_words)
    set2 = set(doc2_words)
    intersection = set1.intersection(set2)
    union = set1.union(set2)
    return len(intersection) / len(union) if union else 0.0

def get_processed_files(processed_dir):
    files = [f for f in os.listdir(processed_dir) if f.startswith("page_") and f.endswith(".json")]
    files_sorted = sorted(
        files,
        key=lambda f: int(re.search(r'page_(\d+)\.json', f).group(1))
        if re.search(r'page_(\d+)\.json', f) else 10**9
    )
    processed_files = [os.path.join(processed_dir, f) for f in files_sorted]
    return processed_files

# abstract N-gram
def get_ngrams(seq, n):
    if n <= 0:
        return []
    return [tuple(seq[i:i+n]) for i in range(0, len(seq)-n+1)]
    
def top_n_bigrams(all_bigram, n):
    bigram_cnt = {}
    for bigram in all_bigram:
        w = " ".join(bigram)
        bigram_cnt[w] = bigram_cnt.get(w, 0) + 1

    top_n_sorted_bigram = sorted(bigram_cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:n] 
    top_n_pack = [{"bigram": w, "count": cnt} for w, cnt in top_n_sorted_bigram]
    return top_n_pack

def top_n_frequent_words(all_docs_words, total_words_cnt, n):
    word_cnt = {}
    for words in all_docs_words:
        for w in words:
            word_cnt[w] = word_cnt.get(w, 0) + 1

    top_n_sorted_words = sorted(word_cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:n] 
    top_n_pack = [{"word": w, "count": cnt, "frequency": (cnt / total_words_cnt)} for w, cnt in top_n_sorted_words]
    return top_n_pack

def get_docs_similarity_matrix(all_docs_words_lower, all_docs_names):
    similarities = []
    n = len(all_docs_words_lower)
    for i in range(n):
        for j in range(i+1, n):
            similarity = jaccard_similarity(all_docs_words_lower[i], all_docs_words_lower[j])
            similarities.append({
                "doc1": all_docs_names[i],
                "doc2": all_docs_names[j],
                "similarity": similarity,
            })
    return similarities


def compute_global_statistics(processed_files):
    report = {
        "processing_timestamp": get_iso_utc_timestamp(),
        "documents_processed": 0,
        "total_words": 0,
        "unique_words": 0,
        "top_100_words": [],
        "document_similarity": [],
        "top_bigrams": [],
        "top_trigrams": [],
        "readability": {
            "avg_sentence_length": 0.0,
            "avg_word_length": 0.0,
            "complexity_score": 0.0
        }
    }
     
    if not processed_files:
        return report
    
    all_docs_words = []
    all_docs_words_lower = []
    all_docs_sentences = []
    all_docs_names = []
    all_bigram = []
    total_unique_words = set()

    total_words_cnt = 0
    total_sentences_cnt = 0
    total_chars_cnt = 0

    for path in processed_files:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            data = json.load(f)
        text = data.get("text", "")
        file_name = os.path.basename(path)
        all_docs_names.append(file_name)

        words = tokenize_words(text)
        words_lower = [w.lower() for w in words]
        sentences = split_sentences(text)

        all_docs_words.append(words)
        all_docs_words_lower.append(words_lower)
        all_docs_sentences.append(sentences)

        total_unique_words.update(words_lower)
        all_bigram.extend(get_ngrams(words_lower, 2))
        
        total_words_cnt += len(words)
        total_sentences_cnt += len(sentences)
        total_chars_cnt += sum(len(w) for w in words)

    avg_sentence_length = (total_words_cnt / total_sentences_cnt) if total_sentences_cnt else 0.0
    avg_word_length = (total_chars_cnt / total_words_cnt) if total_words_cnt else 0.0
    complexity_score = avg_sentence_length * avg_word_length
    top_100_words = top_n_frequent_words(all_docs_words_lower, total_words_cnt, 100)
    document_similarity = get_docs_similarity_matrix(all_docs_words_lower, all_docs_names)
    top_bigrams = top_n_bigrams(all_bigram, 100)

    report['documents_processed'] = len(processed_files)
    report['total_words'] = total_words_cnt
    report['unique_words'] = len(total_unique_words)
    report['top_100_words'] = top_100_words
    report['document_similarity'] = document_similarity
    report['top_bigrams'] = top_bigrams
    report['readability']['avg_sentence_length'] = avg_sentence_length
    report['readability']['avg_word_length'] = avg_word_length
    report['readability']['complexity_score'] = complexity_score

    return report


def main():
    print(f"[{get_iso_utc_timestamp()}] Analyzer starting", flush=True)
    
    # Wait for process_complete file
    process_complete = "/shared/status/process_complete.json"
    while not os.path.exists(process_complete):
        print(f"Waiting for {process_complete}...", flush=True)
        time.sleep(2)
    
    # Load processed files
    processed_dir = "/shared/processed"
    processed_files = get_processed_files(processed_dir)

    # Compute global statistics
    report = compute_global_statistics(processed_files)
    
    # Create output directory
    os.makedirs("/shared/analysis", exist_ok=True)
    with open("/shared/analysis/final_report.json", 'w', encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    if not processed_files:
        print(f"[{get_iso_utc_timestamp()}] Analyzer complete (no documents)", flush=True)
    else:
        print(f"[{get_iso_utc_timestamp()}] Analyzer complete: {len(processed_files)} docs", flush=True)


if __name__ == "__main__":
    main()