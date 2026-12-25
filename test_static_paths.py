"""Audit actual project-subpath static hosting using a standard temporary HTTP server."""
import contextlib,functools,http.server,json,pathlib,re,shutil,tempfile,threading,unittest,urllib.request,urllib.parse
from html.parser import HTMLParser
ROOT=pathlib.Path(__file__).resolve().parent
class Parser(HTMLParser):
    def __init__(self):super().__init__();self.paths=[]
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if k in ('src','href') and v and tag in ('script','link','img','video','source','track'):self.paths.append(v)
class StaticPaths(unittest.TestCase):
    def test_project_path_assets(self):
        parser=Parser();html=(ROOT/'index.html').read_text();parser.feed(html)
        self.assertIn('NETFLIX CLONE',html);self.assertIn('Unofficial independent portfolio demo. Not affiliated with Netflix.',html);self.assertNotIn('AFTERGLOW CINEMA',html)
        self.assertNotIn('type="password"',html)
        paths=parser.paths[:]
        for css in ('style.css','player.css'):
            paths.extend(x.strip("'\"") for x in re.findall(r"url\(([^)]+)\)",(ROOT/css).read_text()) if x and not x.startswith('data:'))
        catalog=json.loads((ROOT/'catalog.json').read_text())
        self.assertEqual(len(catalog),24);self.assertEqual(len({t['id'] for t in catalog}),24)
        for t in catalog:
            self.assertEqual(t['duration'],8)
            paths.extend('./assets/'+t[k] for k in ('poster','backdrop','clip'))
        paths.extend(['./catalog.json','./references.json'])
        for p in paths:
            self.assertFalse(p.startswith(('/','http:','https:','//')),p)
            self.assertTrue((ROOT/urllib.parse.urlsplit(p).path).is_file(),p)
        self.assertIn("return window.BrowserCinema.request(path,body);",(ROOT/'app.js').read_text())
        self.assertIn("fetch('./'+path+'?v=final25')",(ROOT/'browser-store.js').read_text())
        class Handler(http.server.SimpleHTTPRequestHandler):
            def log_message(self,*args):pass
        with tempfile.TemporaryDirectory() as tmp:
            dest=pathlib.Path(tmp)/'afterglow-cinema';dest.mkdir()
            for p in set(paths):
                local=urllib.parse.urlsplit(p).path;target=dest/local;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/local,target)
            shutil.copy2(ROOT/'index.html',dest/'index.html')
            server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=tmp))
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                base=f'http://127.0.0.1:{server.server_address[1]}/afterglow-cinema/'
                for p in ['']+sorted(set(paths)):
                    with urllib.request.urlopen(urllib.request.Request(urllib.parse.urljoin(base,p),method='HEAD'),timeout=4) as r:self.assertEqual(r.status,200,p)
                print(f'PASS: project-level URL and {len(set(paths))} unique asset/script/CSS/catalog paths returned HTTP 200.')
            finally:
                server.shutdown();server.server_close();thread.join()
if __name__=='__main__':unittest.main()
