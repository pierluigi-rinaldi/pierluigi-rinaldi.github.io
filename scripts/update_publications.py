#!/usr/bin/env python3
"""Refresh the first- and second-author lists in publications.html from SciX
(formerly NASA ADS).

Needs a SciX/ADS API token in the ADS_TOKEN environment variable
(https://scixplorer.org/user/settings/token; old ADS tokens work too).
Set ADS_API=https://api.adsabs.harvard.edu/v1/search/query to use the ADS host.

Everything between <!-- PUBS:<NAME>:START ... --> and <!-- PUBS:<NAME>:END -->
is rewritten, for NAME = FIRST and SECOND. Papers already on the page keep
their hand-edited title; new ones get the ADS title. Add bibcodes / arXiv ids
to EXCLUDE to keep a paper off the page.
"""
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request

PAGE = os.path.join(os.path.dirname(__file__), "..", "publications.html")
API = os.environ.get("ADS_API", "https://api.scixplorer.org/v1/search/query")
ABS_URL = "https://scixplorer.org/abs/%s/abstract"
ME = "Rinaldi, Pierluigi"
LISTS = {
    "FIRST": 'author:"^%s"' % ME,
    "SECOND": 'pos(author:"%s",2)' % ME,
}
# ADS also matches other P. Rinaldis (chemistry, engineering): keep my
# astronomy papers only, from the start of my PhD on.
FILTER = " doctype:(article OR eprint) database:astronomy year:2020-"
# LaTeX (and odd characters) that ADS leaves in some titles -> Unicode.
LATEX = {r"$\approx$": "\u2248", r"$\sim$": "\u223c", r"$\simeq$": "\u2243",
         r"$\lesssim$": "\u2272", r"$\gtrsim$": "\u2273", r"$\geq$": "\u2265",
         r"$\leq$": "\u2264", r"$\alpha$": "\u03b1", r"$\beta$": "\u03b2",
         "\u2500": "\u2013"}
EXCLUDE = set()

ITEM_RE = re.compile(r'<a href="https://(?:ui\.adsabs\.harvard\.edu|scixplorer\.org)/abs/([^/"]+)/abstract"[^>]*>(.*?)</a>')


def fetch(token, query):
    params = urllib.parse.urlencode({
        "q": query + FILTER,
        "fl": "bibcode,title,year,identifier,doctype,author",
        "sort": "date desc",
        "rows": 200,
    })
    req = urllib.request.Request(
        API + "?" + params,
        headers={"Authorization": "Bearer " + token},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["response"]["docs"]


def unlatex(t):
    for tex, uni in LATEX.items():
        t = t.replace(tex, uni)
    return t


def clean_title(raw):
    t = unlatex(re.sub(r"<[^>]+>", "", raw))
    return html.escape(html.unescape(t), quote=False).strip()


def short_name(author):
    """'Rinaldi, Pierluigi' -> 'P. Rinaldi', in bold for me."""
    sur, _, given = author.partition(",")
    initials = " ".join(p[0] + "." for p in re.split(r"[\s.]+", given.strip()) if p)
    name = html.escape(("%s %s" % (initials, sur.strip())).strip(), quote=False)
    return "<strong>%s</strong>" % name if author.startswith("Rinaldi, P") else name


def authors_line(authors):
    names = [short_name(a) for a in authors[:2]]
    if len(authors) > 2:
        names.append("et al.")
    return ", ".join(names)


def block_bounds(page, name):
    m = re.search(r"<!-- PUBS:%s:START.*?-->\n" % name, page)
    end = page.find("<!-- PUBS:%s:END -->" % name)
    if not m or end < 0:
        sys.exit("PUBS:%s markers not found in publications.html" % name)
    return m.end(), end


def render(docs, existing):
    lines = []
    for doc in docs:
        ids = set(doc.get("identifier", [])) | {doc["bibcode"]}
        if ids & EXCLUDE:
            continue
        kept = next((existing[i] for i in ids if i in existing), None)
        title = unlatex(kept) if kept else clean_title(doc["title"][0])
        lines.append(
            '      <div class="pub-item-simple"><span class="pub-year">%s</span>'
            '<div><a href="%s" target="_blank" rel="noopener">%s</a>'
            '<div class="pub-authors">%s</div></div></div>\n'
            % (doc["year"], ABS_URL % doc["bibcode"], title,
               authors_line(doc.get("author", [])))
        )
    return lines


def main():
    token = os.environ.get("ADS_TOKEN")
    if not token:
        sys.exit("ADS_TOKEN is not set")

    page = open(PAGE, encoding="utf-8").read()
    # bibcode / arXiv bibcode currently linked -> title text on the page
    existing = {bib: title for bib, title in ITEM_RE.findall(page)}

    new = page
    for name, query in LISTS.items():
        lines = render(fetch(token, query), existing)
        if not lines:
            sys.exit("SciX returned no %s-author papers; leaving the page untouched" % name.lower())
        start, end = block_bounds(new, name)
        new = new[:start] + "".join(lines) + new[end:]
        print("%s author: %d papers" % (name.lower(), len(lines)))

    if new != page:
        open(PAGE, "w", encoding="utf-8").write(new)
        print("publications.html updated")
    else:
        print("no changes")


if __name__ == "__main__":
    main()
