import urllib.parse

API = "https://www.federalregister.gov/api/v1/documents.json"
FIELDS = ["document_number", "title", "type", "abstract", "action", "publication_date", "effective_on",
          "comments_close_on", "agencies", "cfr_references", "docket_ids", "correction_of", "html_url", "raw_text_url"]


def first_url(cursor, types, per_page=100):
    p = [("per_page", per_page), ("order", "oldest"), ("conditions[publication_date][gte]", cursor)]
    p += [("conditions[type][]", t) for t in types]
    p += [("fields[]", f) for f in FIELDS]
    return API + "?" + urllib.parse.urlencode(p)


def iter_documents(client, cursor, types, max_pages=20):
    url, pages = first_url(cursor, types), 0
    while url and pages < max_pages:
        data = client.json(url)
        for d in data.get("results", []):
            yield d
        url, pages = data.get("next_page_url"), pages + 1
