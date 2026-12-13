#!/usr/bin/env python
"""Build index.html, item/<slug>.html, llms.txt and sitemap.xml from catalog.json
(standard library only).

Usage:
  python build.py                      # check, then write index.html, item pages, llms.txt, sitemap.xml
  python build.py --check              # check only, write nothing
  python build.py --catalog X --out Y  # use another catalog / output file
                                       # (sitemap, llms.txt and item/ go next to Y)
Exit code 1 if the catalog fails validation.
"""
import argparse
import datetime
import html
import json
import os
import re
import sys
import urllib.parse

ROOT = os.path.dirname(os.path.abspath(__file__))
BASE_URL = "https://repokr.github.io/doc/"

CATEGORIES = [
    ("own", "Sangyun Lee: presentations and papers"),
    ("court", "Court decisions"),
    ("kftc-decision", "KFTC decisions"),
    ("press", "Press releases and briefings"),
    ("law", "Statutes, bills and guidelines"),
    ("report", "Reports and official documents"),
    ("other", "Other materials"),
]
CATEGORY_IDS = [c for c, _ in CATEGORIES]
REQUIRED_KEYS = [
    "file", "category", "date", "citation", "citation_ko", "title_orig", "lang",
    "official_url", "wayback_url", "slideshare_url", "other_links",
    "note", "verified", "duplicate_of",
]
STRING_KEYS = [k for k in REQUIRED_KEYS if k != "other_links"]
URL_KEYS = ["official_url", "wayback_url", "slideshare_url"]
VERIFIED_VALUES = {"pdf", "pdf-image", "partial"}
DATE_RE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")

TITLE = "Materials — Sangyun Lee (competition law)"  # browser tab, search results, JSON-LD, llms.txt
HEADING = "Materials"  # heading shown on the pages
TAGLINE = ("Documents hosted by Sangyun Lee for citation and reference. "
           "Links to files on this site are permanent. "
           "Korean- and Japanese-language documents also carry a citation in the original language.")
# view buttons: (hash suffix, label, categories or None for all)
VIEWS = [
    ("all", "All", None),
    ("own", "Sangyun Lee\u2019s work", ["own"]),
    ("official", "Official documents", ["court", "kftc-decision", "press", "law", "report"]),
    ("other", "Other materials", ["other"]),
]
# ids the page itself uses (elements and view fragments); entry slugs must not collide with them
FIXED_IDS = (CATEGORY_IDS + ["not-yet-catalogued", "views", "search", "q", "count"]
             + [f"view-{v}" for v, _, _ in VIEWS])
ITEM_DIR = "item"   # one small HTML page per document; the folder is owned by this script
AUTHOR = {"@type": "Person", "name": "Sangyun Lee", "url": "https://sangyunlee.org/",
          "sameAs": ["https://orcid.org/0000-0002-6778-6541"]}
CATEGORY_LABELS = dict(CATEGORIES)
LANG_NAMES = {"ko": "Korean", "en": "English", "ja": "Japanese", "zh": "Chinese"}
CITE_NOTE = ("To cite a document, select and copy its citation; "
             "the PDF link next to it is the permanent address.")


# 익명 방문 집계(2026-12-12, C:/projects/site-stats)
STATS_TAG = '<script defer src="https://site-stats.sangyunl.workers.dev/b.js"></script>'

def pdf_url(name):
    return BASE_URL + urllib.parse.quote(name)


def item_path(slug):
    return f"{ITEM_DIR}/{slug}.html"


def item_url(slug):
    return BASE_URL + urllib.parse.quote(item_path(slug))


def is_pdf(name):
    return name.lower().endswith(".pdf")


def valid_date(s):
    if s == "":
        return True  # unknown date allowed; sorted last
    m = DATE_RE.match(s)
    if not m:
        return False
    y, mo, d = m.groups()
    if int(y) < 1:
        return False  # year 0000
    if d is not None:
        try:
            datetime.date(int(y), int(mo), int(d))  # real calendar date
        except ValueError:
            return False
        return True
    if mo is not None and not 1 <= int(mo) <= 12:
        return False
    return True


def valid_url(s):
    return s.startswith("https://") or s.startswith("http://")


def root_pdfs(root):
    return sorted(n for n in os.listdir(root)
                  if is_pdf(n) and os.path.isfile(os.path.join(root, n)))


def validate(data, root):
    """Return (errors, warnings)."""
    errors, warnings = [], []
    if not isinstance(data, list):
        return ["top level of catalog must be a JSON array"], warnings
    present = set(os.listdir(root))
    seen = {}
    for i, e in enumerate(data):
        where = f"entry #{i}"
        if not isinstance(e, dict):
            errors.append(f"{where}: not an object")
            continue
        if isinstance(e.get("file"), str):
            where = f"entry #{i} ({e['file']})"
        missing = [k for k in REQUIRED_KEYS if k not in e]
        if missing:
            errors.append(f"{where}: missing keys: {', '.join(missing)}")
        for k in STRING_KEYS:
            if k in e and not isinstance(e[k], str):
                errors.append(f"{where}: '{k}' must be a string")
        f = e.get("file")
        if isinstance(f, str):
            if not f:
                errors.append(f"{where}: 'file' is empty")
            elif f in seen:
                errors.append(f"{where}: duplicate file (also entry #{seen[f]})")
            else:
                seen[f] = i
            if f and not is_pdf(f):
                errors.append(f"{where}: 'file' must end in .pdf (any case)")
            if f and f not in present:
                errors.append(f"{where}: file not found in repository root")
            elif f and not os.path.isfile(os.path.join(root, f)):
                errors.append(f"{where}: 'file' is not a regular file")
        c = e.get("category")
        if isinstance(c, str) and c not in CATEGORY_IDS:
            errors.append(f"{where}: invalid category '{c}' "
                          f"(allowed: {', '.join(CATEGORY_IDS)})")
        d = e.get("date")
        if isinstance(d, str) and not valid_date(d):
            errors.append(f"{where}: invalid date '{d}' (YYYY-MM-DD, YYYY-MM, YYYY or empty)")
        if isinstance(e.get("citation"), str) and not e["citation"].strip():
            errors.append(f"{where}: 'citation' is empty")
        for k in URL_KEYS:
            v = e.get(k)
            if isinstance(v, str) and v and not valid_url(v):
                errors.append(f"{where}: '{k}' must start with https:// or http://")
        ol = e.get("other_links")
        if "other_links" in e:
            if not isinstance(ol, list):
                errors.append(f"{where}: 'other_links' must be an array")
            else:
                for j, link in enumerate(ol):
                    if (not isinstance(link, dict)
                            or not isinstance(link.get("label"), str)
                            or not isinstance(link.get("url"), str)
                            or not link.get("label")):
                        errors.append(f"{where}: other_links[{j}] needs string 'label' and 'url'")
                    elif not valid_url(link["url"]):
                        errors.append(f"{where}: other_links[{j}].url must start with https:// or http://")
        for k in ("summary", "citation_ja"):  # optional keys
            if k in e and not isinstance(e[k], str):
                errors.append(f"{where}: '{k}' must be a string")
        v = e.get("verified")
        if isinstance(v, str) and v not in VERIFIED_VALUES:
            warnings.append(f"{where}: unusual 'verified' value '{v}'")
    # duplicate_of: target must exist in the catalog and must not itself be a duplicate
    by_file = {e["file"]: e for e in data
               if isinstance(e, dict) and isinstance(e.get("file"), str)}
    for i, e in enumerate(data):
        if not isinstance(e, dict):
            continue
        dup = e.get("duplicate_of")
        if not isinstance(dup, str) or not dup:
            continue
        where = f"entry #{i} ({e.get('file')})"
        if dup == e.get("file"):
            errors.append(f"{where}: 'duplicate_of' points to itself")
        elif dup not in by_file:
            errors.append(f"{where}: 'duplicate_of' target '{dup}' is not in the catalog")
        elif by_file[dup].get("duplicate_of"):
            errors.append(f"{where}: 'duplicate_of' target '{dup}' is itself a duplicate")
    return errors, warnings


# ---------------------------------------------------------------- rendering

def cite_html(text):
    """Escape, then turn *...* into <i>...</i>."""
    esc = html.escape(text, quote=False)
    return re.sub(r"\*([^*]+)\*", r"<i>\1</i>", esc)


def cite_plain(text):
    return re.sub(r"\*([^*]+)\*", r"\1", text)


def make_slug(name, used):
    stem = name[:-4] if is_pdf(name) else name
    s = re.sub(r"[^\w\-]+", "-", stem, flags=re.UNICODE).strip("-") or "item"
    slug, n = s, 2
    while slug in used:
        slug = f"{s}-{n}"
        n += 1
    used.add(slug)
    return slug


def text_lang(text, fallback):
    if re.search(r"[가-힣ᄀ-ᇿ㄰-㆏]", text):
        return "ko"
    if re.search(r"[぀-ヿ]", text):
        return "ja"
    if re.search(r"[一-鿿]", text):
        primary = (fallback or "").split("+")[0].strip()
        return primary if primary in ("ja", "zh", "ko") else "zh"
    return ""


def a(href, label):
    return f'<a href="{html.escape(href)}">{html.escape(label)}</a>'


def render_entry(e, slug, dups=()):
    url = pdf_url(e["file"])
    ko = e["citation_ko"].strip()
    search = " ".join([cite_plain(e["citation"]), ko, e.get("citation_ja", ""), e["title_orig"], e["file"], e["note"],
                       e.get("summary", "")]
                      + [d["file"] for d in dups]).lower()
    out = [f'<li id="{html.escape(slug)}" data-s="{html.escape(search)}">']
    out.append(f'<div class="cite">{cite_html(e["citation"])}</div>')
    if ko:
        out.append(f'<div class="cite-ko" lang="ko">{html.escape(ko)}</div>')
    ja = e.get("citation_ja", "").strip()
    if ja:
        out.append(f'<div class="cite-ko" lang="ja">{html.escape(ja)}</div>')
    if e["title_orig"] and not ((ko and e["title_orig"] in ko) or (ja and e["title_orig"] in ja)):
        lg = text_lang(e["title_orig"], e["lang"])
        lattr = f' lang="{lg}"' if lg else ""
        out.append(f'<div class="orig"{lattr}>{html.escape(e["title_orig"])}</div>')
    links = [a(url, "PDF")]
    for d in dups:
        links.append(a(pdf_url(d["file"]), "PDF (same file, alternative address)"))
    if e["official_url"]:
        links.append(a(e["official_url"], "Official"))
    if e["wayback_url"]:
        links.append(a(e["wayback_url"], "Wayback"))
    if e["slideshare_url"]:
        links.append(a(e["slideshare_url"], "SlideShare"))
    for link in e["other_links"]:
        links.append(a(link["url"], link["label"]))
    links.append(a(urllib.parse.quote(item_path(slug)), "Details"))
    out.append('<div class="links">' + " · ".join(links) + "</div>")
    if e["note"]:
        out.append(f'<div class="note">{html.escape(e["note"])}</div>')
    out.append("</li>")
    return "".join(out)


def json_ld(obj):
    """A <script type="application/ld+json"> block (safe to embed in HTML)."""
    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f'<script type="application/ld+json">{body}</script>'


def langs(e):
    return [x.strip() for x in e["lang"].split("+") if x.strip()]


def entry_ld(e, slug, dups=()):
    """schema.org description of one document."""
    d = {
        "@type": "DigitalDocument",
        "@id": item_url(slug),
        "url": item_url(slug),
        "name": cite_plain(e["citation"]),
        "genre": CATEGORY_LABELS[e["category"]],
        "encodingFormat": "application/pdf",
        "encoding": {"@type": "MediaObject", "contentUrl": pdf_url(e["file"]),
                     "encodingFormat": "application/pdf"},
    }
    if e["title_orig"]:
        d["alternateName"] = e["title_orig"]
    if e.get("summary"):
        d["description"] = e["summary"]
    if e["date"]:
        d["datePublished"] = e["date"]
    lg = langs(e)
    if lg:
        d["inLanguage"] = lg if len(lg) > 1 else lg[0]
    if e["category"] == "own":
        d["author"] = AUTHOR
    same = [u for u in (e["official_url"], e["wayback_url"], e["slideshare_url"]) if u]
    same += [pdf_url(x["file"]) for x in dups]
    if same:
        d["sameAs"] = same
    return d


def render_item(e, slug, dups=()):
    """The small HTML page of one document (item/<slug>.html)."""
    url = pdf_url(e["file"])
    plain = cite_plain(e["citation"])
    title = plain if len(plain) <= 120 else plain[:117].rstrip() + "\u2026"
    summary = e.get("summary", "").strip()
    desc = summary or (plain + ". PDF at a permanent address.")
    ko = e["citation_ko"].strip()
    ja = e.get("citation_ja", "").strip()
    ld = dict(entry_ld(e, slug, dups))
    ld = {"@context": "https://schema.org", **ld,
          "isPartOf": {"@type": "CollectionPage", "@id": BASE_URL, "name": TITLE}}
    p = ["<!doctype html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
         '<meta name="viewport" content="width=device-width, initial-scale=1">',
         f"<title>{html.escape(title)}</title>",
         f'<meta name="description" content="{html.escape(desc)}">',
         f'<link rel="canonical" href="{html.escape(item_url(slug))}">',
         f'<link rel="alternate" type="application/pdf" href="{html.escape(url)}">',
         '<meta property="og:type" content="article">',
         f'<meta property="og:title" content="{html.escape(title)}">',
         f'<meta property="og:description" content="{html.escape(desc)}">',
         f'<meta property="og:url" content="{html.escape(item_url(slug))}">',
         f'<meta name="citation_pdf_url" content="{html.escape(url)}">',
         f"<style>{CSS.strip()}{ITEM_CSS.strip()}</style>", json_ld(ld), STATS_TAG, "</head>", "<body>", "<main>",
         f'<nav><a href="../#{html.escape(slug)}">\u2190 {html.escape(HEADING)}</a></nav>',
         "<article>",
         f'<h1 class="cite">{cite_html(e["citation"])}</h1>']
    if ko:
        p.append(f'<p class="cite-ko" lang="ko">{html.escape(ko)}</p>')
    if ja:
        p.append(f'<p class="cite-ko" lang="ja">{html.escape(ja)}</p>')
    if summary:
        p.append(f'<p class="summary">{html.escape(summary)}</p>')
    p.append(f'<p class="pdf"><a href="{html.escape(url)}">PDF</a> '
             f'<span class="addr">{html.escape(url)}</span></p>')
    rows = []
    if e["title_orig"]:
        lg = text_lang(e["title_orig"], e["lang"])
        lattr = f' lang="{lg}"' if lg else ""
        rows.append(("Original title", f'<span{lattr}>{html.escape(e["title_orig"])}</span>'))
    if e["date"]:
        rows.append(("Date", html.escape(e["date"])))
    rows.append(("Type", html.escape(CATEGORY_LABELS[e["category"]])))
    lg = langs(e)
    if lg:
        rows.append(("Language", html.escape(", ".join(LANG_NAMES.get(x, x) for x in lg))))
    if e["official_url"]:
        rows.append(("Official source", a(e["official_url"], e["official_url"])))
    if e["wayback_url"]:
        rows.append(("Wayback Machine", a(e["wayback_url"], e["wayback_url"])))
    if e["slideshare_url"]:
        rows.append(("SlideShare", a(e["slideshare_url"], e["slideshare_url"])))
    for link in e["other_links"]:
        rows.append((html.escape(link["label"]), a(link["url"], link["url"])))
    for d in dups:
        rows.append(("Same file, alternative address", a(pdf_url(d["file"]), pdf_url(d["file"]))))
    if e["note"]:
        rows.append(("Note", html.escape(e["note"])))
    rows.append(("File", html.escape(e["file"])))
    p.append("<dl>" + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows) + "</dl>")
    p.append("</article>")
    p.append(f'<footer>Part of <a href="../">{html.escape(HEADING)}</a>, hosted by Sangyun Lee. '
             "The PDF address above is permanent.</footer>")
    p += ["</main>", "</body>", "</html>"]
    return "\n".join(p) + "\n"


ITEM_CSS = """
h1.cite{font-size:1.15rem;font-weight:normal;line-height:1.45}
.summary{margin:1rem 0}
.pdf a{font-weight:bold}
.addr{color:#555;font-size:.9rem;overflow-wrap:anywhere}
dl{margin:1.2rem 0;font-size:.95rem}
dt{color:#555;margin-top:.5rem}
dd{margin:0;overflow-wrap:anywhere}
"""


def render_llms(sections, uncatalogued):
    """llms.txt (https://llmstxt.org): a plain-text map of the collection for language models."""
    out = [f"# {TITLE}", "", f"> {TAGLINE}", "",
           "Each entry gives the citation, the permanent PDF address and a page with details "
           "(original-language citation, official source, archived copy). "
           "Dates are publication or decision dates.", ""]
    for label, entries in sections:
        if not entries:
            continue
        out.append(f"## {label}")
        out.append("")
        for e, slug, _d in entries:
            line = f"- [{cite_plain(e['citation'])}]({pdf_url(e['file'])})"
            tail = []
            if e.get("summary"):
                tail.append(e["summary"].strip())
            ko = e["citation_ko"].strip() or e.get("citation_ja", "").strip()
            if ko:
                tail.append(f"Original-language citation: {ko}")
            tail.append(f"Details: {item_url(slug)}")
            out.append(line + ": " + " ".join(tail))
        out.append("")
    if uncatalogued:
        out.append("## Optional")
        out.append("")
        for n in uncatalogued:
            out.append(f"- [{n}]({pdf_url(n)}): not yet catalogued")
        out.append("")
    return "\n".join(out)


CSS = """
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:#fff;color:#000;font-family:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;font-size:16px;line-height:1.5}
main{max-width:860px;margin:0 auto;padding:16px}
h1{font-size:1.5rem;margin:.5rem 0}
h2{font-size:1.2rem;margin:2rem 0 .5rem;border-bottom:1px solid #ccc;padding-bottom:.2rem}
h2 .n{font-weight:normal;color:#555;font-size:1rem}
p{margin:.4rem 0}
a{color:#00e}
a:visited{color:#551a8b}
:focus-visible{outline:2px solid #00e;outline-offset:2px}
nav{margin:1rem 0}
#views{margin:1rem 0 .5rem;display:flex;flex-wrap:wrap;gap:.4rem}
#views[hidden]{display:none}
#views button{font:inherit;background:#fff;color:#000;border:1px solid #888;border-radius:3px;padding:.25rem .6rem;cursor:pointer}
#views button[aria-pressed="true"]{font-weight:bold;text-decoration:underline}
#q{width:100%;max-width:100%;font:inherit;padding:.4rem .5rem;border:1px solid #888;border-radius:3px}
#count{color:#555;font-size:.9rem}
ul{list-style:none;padding:0;margin:0}
li{padding:.6rem 0;border-bottom:1px solid #eee}
.cite,.cite-ko,.orig,.links,.note,li a{overflow-wrap:anywhere;word-break:break-word}
.orig,.links,.note{font-size:.9rem}
.orig{color:#333}
.cite-ko{word-break:keep-all}
.note{color:#666}
.none{color:#666;font-style:italic}
footer{margin:2rem 0 1rem;color:#666;font-size:.85rem}
"""

JS = r"""
(function(){
  var q=document.getElementById('q'),box=document.getElementById('search'),cnt=document.getElementById('count');
  var vbox=document.getElementById('views'),btns=[].slice.call(vbox.querySelectorAll('button'));
  var secs=[].slice.call(document.querySelectorAll('section.cat'));
  var extra=document.getElementById('not-yet-catalogued');
  var VIEWS={all:null,own:['own'],official:['court','kftc-decision','press','law','report'],other:['other']};
  var view='all';
  box.hidden=false;vbox.hidden=false;
  function inView(id){var v=VIEWS[view];return !v||v.indexOf(id)>-1;}
  function apply(){
    var t=q.value.trim().toLowerCase(),shown=0,total=0;
    secs.forEach(function(s){
      var on=inView(s.id),lis=s.querySelectorAll('li[data-s]'),v=0;
      [].forEach.call(lis,function(li){var ok=on&&(!t||li.getAttribute('data-s').indexOf(t)>-1);li.hidden=!ok;if(ok)v++;});
      if(on)total+=lis.length;shown+=v;
      s.hidden=!on||(!!t&&v===0);
      var n=s.querySelector('h2 .n');if(n)n.textContent='('+(t?v+' of '+lis.length:lis.length)+')';
    });
    if(extra)extra.hidden=view!=='all'||!!t;
    btns.forEach(function(b){b.setAttribute('aria-pressed',b.getAttribute('data-view')===view?'true':'false');});
    cnt.textContent=t?shown+' of '+total+' documents match':'';
  }
  function setView(v,push){
    if(!VIEWS.hasOwnProperty(v))v='all';
    view=v;
    if(push){var h='#view-'+v;if(location.hash!==h)history.pushState(null,'',h);}
    apply();
  }
  function fromHash(){
    var h=location.hash.slice(1);
    if(!h){setView('all',false);return;}
    if(h.indexOf('view-')===0){setView(h.slice(5),false);return;}
    if(h){var el=null;try{el=document.getElementById(decodeURIComponent(h));}catch(e){}
      var sec=el&&el.closest?el.closest('section.cat'):null;
      if(el&&(sec||el.tagName==='LI')){var hid=(sec&&sec.hidden)||el.hidden||(sec&&!inView(sec.id));
        if(hid){if(q.value){q.value='';}if(sec&&!inView(sec.id)){setView('all',false);}else{apply();}el.scrollIntoView();}}}
  }
  btns.forEach(function(b){b.addEventListener('click',function(){setView(b.getAttribute('data-view'),true);});});
  q.addEventListener('input',apply);
  window.addEventListener('hashchange',fromHash);
  window.addEventListener('popstate',fromHash);
  apply();fromHash();
})();
"""


def render_page(data, uncatalogued):
    # entries with duplicate_of are not drawn; they are linked from their primary entry
    dups = {}
    for e in data:
        if e["duplicate_of"]:
            dups.setdefault(e["duplicate_of"], []).append(e)
    for lst in dups.values():
        lst.sort(key=lambda e: e["file"])
    drawn = [e for e in data if not e["duplicate_of"]]
    total = len(drawn)
    by_cat = {c: [] for c in CATEGORY_IDS}
    for e in drawn:
        by_cat[e["category"]].append(e)
    for c in by_cat:
        # file ascending, then (stable) date descending; empty date last
        by_cat[c].sort(key=lambda e: e["file"])
        by_cat[c].sort(key=lambda e: (e["date"] != "", e["date"]), reverse=True)

    desc = TAGLINE
    used = set(FIXED_IDS)
    sections = []  # (label, [(entry, slug, dups)]) in page order; reused for item pages and llms.txt
    for c, t in CATEGORIES:
        sections.append((t, [(e, make_slug(e["file"], used), dups.get(e["file"], ()))
                             for e in by_cat[c]]))
    page_ld = {
        "@context": "https://schema.org", "@type": "CollectionPage", "@id": BASE_URL,
        "url": BASE_URL, "name": TITLE, "description": TAGLINE, "inLanguage": "en",
        "author": AUTHOR,
        "mainEntity": {"@type": "ItemList", "numberOfItems": total, "itemListElement": [
            {"@type": "ListItem", "position": n + 1, "item": entry_ld(e, slug, dd)}
            for n, (e, slug, dd) in enumerate(x for _t, lst in sections for x in lst)]},
    }
    parts = []
    parts.append("<!doctype html>")
    parts.append('<html lang="en">')
    parts.append("<head>")
    parts.append('<meta charset="utf-8">')
    parts.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
    parts.append(f"<title>{html.escape(TITLE)}</title>")
    parts.append(f'<meta name="description" content="{html.escape(desc)}">')
    parts.append(f'<link rel="canonical" href="{BASE_URL}">')
    parts.append('<meta property="og:type" content="website">')
    parts.append(f'<meta property="og:title" content="{html.escape(TITLE)}">')
    parts.append(f'<meta property="og:description" content="{html.escape(desc)}">')
    parts.append(f'<meta property="og:url" content="{BASE_URL}">')
    parts.append('<link rel="alternate" type="text/plain" href="llms.txt" title="llms.txt">')
    parts.append(f"<style>{CSS.strip()}</style>")
    parts.append(json_ld(page_ld))
    parts.append(STATS_TAG)
    parts.append("</head>")
    parts.append("<body>")
    parts.append("<main>")
    parts.append("<header>")
    parts.append(f"<h1>{html.escape(HEADING)}</h1>")
    parts.append(f"<p>{html.escape(TAGLINE)}</p>")
    parts.append(f"<p>{html.escape(CITE_NOTE)}</p>")
    parts.append('<p>About the host: <a href="https://sangyunlee.org/" rel="author">Sangyun Lee — curriculum vitae</a>.</p>')
    parts.append("</header>")
    nav = [f'<a href="#{c}">{html.escape(t)}</a> ({len(by_cat[c])})' for c, t in CATEGORIES]
    if uncatalogued:
        nav.append(f'<a href="#not-yet-catalogued">Not yet catalogued</a> ({len(uncatalogued)})')
    parts.append('<nav aria-label="Sections">' + " · ".join(nav) + "</nav>")
    parts.append('<div id="views" role="group" aria-label="View" hidden>'
                 + "".join(f'<button type="button" data-view="{v}" aria-pressed="{"true" if v == "all" else "false"}">'
                           f'{html.escape(label)}</button>' for v, label, _ in VIEWS)
                 + "</div>")
    parts.append('<div id="search" role="search" hidden>'
                 f'<label for="q">Search {total} documents</label> '
                 '<input id="q" type="search" placeholder="Search citations, original titles, file names, notes" autocomplete="off">'
                 '<div id="count" aria-live="polite"></div></div>')
    for (c, t), (_t, items) in zip(CATEGORIES, sections):
        parts.append(f'<section class="cat" id="{c}">')
        parts.append(f'<h2>{html.escape(t)} <span class="n">({len(items)})</span></h2>')
        if items:
            parts.append("<ul>")
            for e, slug, dd in items:
                parts.append(render_entry(e, slug, dd))
            parts.append("</ul>")
        else:
            parts.append('<p class="none">No documents yet.</p>')
        parts.append("</section>")
    if uncatalogued:
        parts.append('<section id="not-yet-catalogued">')
        parts.append(f'<h2>Not yet catalogued <span class="n">({len(uncatalogued)})</span></h2>')
        parts.append("<ul>")
        for n in uncatalogued:
            parts.append(f'<li id="{html.escape(make_slug(n, used))}">{a(pdf_url(n), n)}</li>')
        parts.append("</ul>")
        parts.append("</section>")
    parts.append(f'<footer>Base address: <a href="{BASE_URL}">{BASE_URL}</a></footer>')
    parts.append("</main>")
    parts.append(f"<script>{JS.strip()}</script>")
    parts.append("</body>")
    parts.append("</html>")
    return "\n".join(parts) + "\n", sections


def render_sitemap(pdfs, slugs=()):
    from xml.sax.saxutils import escape
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
             f"  <url><loc>{escape(BASE_URL)}</loc></url>"]
    for s in slugs:
        lines.append(f"  <url><loc>{escape(item_url(s))}</loc></url>")
    for n in pdfs:
        lines.append(f"  <url><loc>{escape(pdf_url(n))}</loc></url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def write_text(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="validate only; write nothing")
    ap.add_argument("--catalog", default=os.path.join(ROOT, "catalog.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "index.html"))
    ap.add_argument("--sitemap", default=None, help="sitemap path (default: sitemap.xml next to --out)")
    ap.add_argument("--root", default=ROOT, help="folder holding the PDFs (default: this script's folder)")
    args = ap.parse_args(argv)

    try:
        with open(args.catalog, "r", encoding="utf-8") as fh:
            raw = fh.read()
    except OSError as ex:
        print(f"ERROR: cannot read catalog: {ex}")
        return 1
    if raw.startswith("﻿"):
        print("ERROR: catalog has a UTF-8 BOM; save it without BOM")
        return 1
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as ex:
        print(f"ERROR: catalog is not valid JSON: {ex}")
        return 1

    errors, warnings = validate(data, args.root)
    for w in warnings:
        print(f"WARNING: {w}")
    if errors:
        for err in errors:
            print(f"ERROR: {err}")
        print(f"FAILED: {len(errors)} error(s) in {args.catalog}")
        return 1

    pdfs = root_pdfs(args.root)
    listed = {e["file"] for e in data}
    uncatalogued = [n for n in pdfs if n not in listed]
    for n in uncatalogued:
        print(f"WARNING: not in catalog (listed under 'Not yet catalogued'): {n}")
    print(f"OK: {len(data)} catalogued, {len(uncatalogued)} not yet catalogued, {len(pdfs)} PDFs in root")

    if args.check:
        return 0
    out_dir = os.path.dirname(os.path.abspath(args.out))
    sitemap = args.sitemap or os.path.join(out_dir, "sitemap.xml")
    page, sections = render_page(data, uncatalogued)
    entries = [x for _t, lst in sections for x in lst]
    write_text(args.out, page)
    # item pages: write all, then drop pages of entries that no longer exist
    item_dir = os.path.join(out_dir, ITEM_DIR)
    os.makedirs(item_dir, exist_ok=True)
    keep = set()
    for e, slug, dd in entries:
        name = slug + ".html"
        keep.add(name)
        write_text(os.path.join(item_dir, name), render_item(e, slug, dd))
    for name in os.listdir(item_dir):
        if name.endswith(".html") and name not in keep:
            os.remove(os.path.join(item_dir, name))
    write_text(os.path.join(out_dir, "llms.txt"), render_llms(sections, uncatalogued))
    write_text(sitemap, render_sitemap(pdfs, [slug for _e, slug, _d in entries]))
    print(f"Wrote {args.out}")
    print(f"Wrote {len(entries)} pages in {item_dir}")
    print(f"Wrote {os.path.join(out_dir, 'llms.txt')}")
    print(f"Wrote {sitemap}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
