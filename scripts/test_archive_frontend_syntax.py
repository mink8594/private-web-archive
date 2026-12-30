#!/usr/bin/env python3
"""Check inline JavaScript syntax and duplicate HTML IDs in archive pages."""
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
PAGES=("index.html","replay.html","compare.html")

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=[]
        self.scripts=[]
        self.current=None
        self.external=False
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if "id" in attrs:self.ids.append(attrs["id"])
        if tag.lower()=="script":
            self.current=[]
            self.external=bool(attrs.get("src"))
    def handle_data(self,data):
        if self.current is not None and not self.external:self.current.append(data)
    def handle_endtag(self,tag):
        if tag.lower()=="script" and self.current is not None:
            if not self.external:self.scripts.append("".join(self.current))
            self.current=None
            self.external=False

def main():
    errors=[]
    with tempfile.TemporaryDirectory() as tmp:
        for page in PAGES:
            parser=PageParser()
            parser.feed((ROOT/page).read_text(encoding="utf-8"))
            duplicates=sorted({x for x in parser.ids if parser.ids.count(x)>1})
            if duplicates:errors.append(f"{page}: duplicate IDs: {duplicates}")
            for n,code in enumerate(parser.scripts,1):
                target=Path(tmp)/f"{page.replace('.','_')}_{n}.js"
                target.write_text(code,encoding="utf-8")
                result=subprocess.run(["node","--check",str(target)],capture_output=True,text=True)
                if result.returncode:
                    errors.append(f"{page} inline script {n}: {result.stderr.strip()}")
    if errors:
        raise SystemExit(chr(10).join(errors))
    print(f"Frontend syntax and IDs OK: {', '.join(PAGES)}")

if __name__=="__main__":
    main()
