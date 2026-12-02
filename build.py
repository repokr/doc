#!/usr/bin/env python
"""Build index.html and sitemap.xml from catalog.json (standard library only).

Usage:
  python build.py                      # check, then write index.html + sitemap.xml
  python build.py --check              # check only, write nothing
  python build.py --catalog X --out Y  # use another catalog / output file
                                       # (sitemap goes next to Y unless --sitemap is given)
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

TITLE = "Competition law materials"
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
CITE_NOTE = ("To cite a document, select and copy its citation; "
             "the PDF link next to it is the permanent address.")


def pdf_url(name):
    return BASE_URL + urllib.parse.quote(name)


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
    search = " ".join([cite_plain(e["citation"]), ko, e.get("citation_ja", ""), e["title_orig"], e["file"], e["note"]]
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
    out.append('<div class="links">' + " · ".join(links) + "</div>")
    if e["note"]:
        out.append(f'<div class="note">{html.escape(e["note"])}</div>')
    out.append("</li>")
    return "".join(out)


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
    parts.append(f"<style>{CSS.strip()}</style>")
    parts.append("</head>")
    parts.append("<body>")
    parts.append("<main>")
    parts.append("<header>")
    parts.append(f"<h1>{html.escape(TITLE)}</h1>")
    parts.append(f"<p>{html.escape(TAGLINE)}</p>")
    parts.append(f"<p>{html.escape(CITE_NOTE)}</p>")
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
    for c, t in CATEGORIES:
        items = by_cat[c]
        parts.append(f'<section class="cat" id="{c}">')
        parts.append(f'<h2>{html.escape(t)} <span class="n">({len(items)})</span></h2>')
        if items:
            parts.append("<ul>")
            for e in items:
                parts.append(render_entry(e, make_slug(e["file"], used), dups.get(e["file"], ())))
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
    return "\n".join(parts) + "\n"


def render_sitemap(pdfs):
    from xml.sax.saxutils import escape
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
             f"  <url><loc>{escape(BASE_URL)}</loc></url>"]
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
    sitemap = args.sitemap or os.path.join(os.path.dirname(os.path.abspath(args.out)), "sitemap.xml")
    write_text(args.out, render_page(data, uncatalogued))
    write_text(sitemap, render_sitemap(pdfs))
    print(f"Wrote {args.out}")
    print(f"Wrote {sitemap}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
