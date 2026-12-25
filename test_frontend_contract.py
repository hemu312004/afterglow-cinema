"""Run a simulated DOM/media-event harness with real HTTP and SQLite."""
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from cinema import Store
from server import Server
class FrontendContract(unittest.TestCase):
    def test_actual_frontend_script_against_live_api(self):
        with tempfile.TemporaryDirectory() as d:
            server=Server(("127.0.0.1",0),Store(Path(d)/"browser-contract.sqlite"))
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                result=subprocess.run(["node","verify_frontend.cjs",f"http://127.0.0.1:{server.server_address[1]}"],capture_output=True,text=True,timeout=35)
                print(result.stdout,end="")
                self.assertEqual(result.returncode,0,result.stderr)
            finally:server.shutdown();server.server_close();thread.join(3)
if __name__=="__main__":unittest.main()
