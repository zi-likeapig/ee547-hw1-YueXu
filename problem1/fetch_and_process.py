import sys, json, time, datetime, os, re
from datetime import datetime, timezone
from urllib import request, error

def get_iso_utc_timestamp():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

# get charset from content-type header
def parse_charset(content_type: str) -> str:
    if not content_type:
        return "utf-8"
    parts = content_type.split(";")
    for part in parts[1:]:  # skip the first part (type/subtype)
        if "charset=" in part.lower():
            return part.split("=", 1)[1].strip().strip('"').strip("'")
    return "utf-8"

# use charset to decode bytes and count alphanumeric words
def count_words_from_bytes(content: bytes, content_type: str):
    charset = parse_charset(content_type)
    text = content.decode(charset, errors="replace")
    alphanumeric_char = re.compile(r"[A-Za-z0-9]+")
    return len(alphanumeric_char.findall(text))


def fetch_all_urls(urls,paths):
    start_timestamp = get_iso_utc_timestamp()

    record_responses = []

    errors_log_fd = open(paths["errors"], "a")

    # variables for summary
    success_cnt = 0
    fail_cnt = 0
    total_bytes = 0
    total_response_time_ms = 0.0
    status_cnt = {}

    for url in urls:
        t0 = time.perf_counter()

        # variables for response
        status_code = None
        response_time_ms = 0.0
        content_length = 0
        word_cnt = None
        error_msg = None

        try:
            with request.urlopen(url, timeout=10) as response:
                status_code = response.getcode()
                response_time_ms = (time.perf_counter() - t0) * 1000
                
                content = response.read()
                content_length = len(content)
                content_type = response.getheader('Content-Type', '')
                if 'text' in content_type:
                    word_cnt = count_words_from_bytes(content, content_type)

                success_cnt += 1
                total_bytes += content_length
                total_response_time_ms += response_time_ms
                if status_code not in status_cnt:
                    status_cnt[status_code] = 1
                else:
                    status_cnt[status_code] += 1

        # handle HTTP errors(like 404, 500, etc.)
        except error.HTTPError as e:
            status_code = e.code
            error_msg = str(e)

            fail_cnt += 1
            if status_code not in status_cnt:
                status_cnt[status_code] = 1
            else:
                status_cnt[status_code] += 1

            errors_log_fd.write(f"[{get_iso_utc_timestamp()}] [{url}]: [{error_msg}]\n")

        # handle URL errors(like timeout, Invalid URLs, DNS failure, etc.)
        except error.URLError as e:
            error_msg = str(e)
            fail_cnt += 1
            errors_log_fd.write(f"[{get_iso_utc_timestamp()}] [{url}]: [{error_msg}]\n")

        record_responses.append({
            "url": url,
            "status_code": status_code,
            "response_time_ms": response_time_ms,
            "content_length": content_length,
            "word_count": word_cnt,
            "timestamp": get_iso_utc_timestamp(),
            "error": error_msg,
        })

    errors_log_fd.close()

    end_timestamp = get_iso_utc_timestamp()

    with open(paths["responses"], "w") as f:
        json.dump(record_responses, f, indent=2)

    # write summary to file
    with open(paths["summary"], "w") as f:
        json.dump({
            "total_urls": len(urls),
            "successful_requests": success_cnt,
            "failed_requests": fail_cnt,
            "average_response_time_ms": total_response_time_ms/len(urls),
            "total_bytes_downloaded": total_bytes,
            "status_code_distribution": status_cnt,
            "processing_start": start_timestamp,
            "processing_end": end_timestamp
        }, f, indent=2)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python fetch_and_process.py <input_file> <output_file>")
        sys.exit(1)

    # get input and output file names from command line
    test_urls_file_name, output_dir = sys.argv[1], sys.argv[2]
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    # load urls from test urls file
    urls = []
    with open(test_urls_file_name, "r") as f:
        for line in f:
            url = line.strip()
            if url:
                urls.append(url)

    paths = {
        "responses": os.path.join(output_dir, "responses.json"),
        "summary": os.path.join(output_dir, "summary.json"),
        "errors": os.path.join(output_dir, "errors.log"),
    }

    fetch_all_urls(urls, paths)

                

        