"""Screenshot a web page with headless Edge through the DevTools protocol, optionally
running JavaScript first (e.g. close a pop-up or switch a toggle).

python docs/tools/capture_cdp.py NAME URL [--js "code"] [--wait 8]
"""
import argparse
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket

EDGE = next(p for p in [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"] if os.path.exists(p))
OUT = Path(__file__).resolve().parents[1] / "screenshots"
PORT = 9333


class Tab:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=180)
        self.n = 0

    def call(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.n:
                return msg.get("result", {})

    def js(self, code):
        r = self.call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        return r.get("result", {}).get("value")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("url")
    ap.add_argument("--js", action="append", default=[], help="JavaScript to run (repeatable)")
    ap.add_argument("--wait", type=float, default=8)
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--height", type=int, default=860)
    ap.add_argument("--type", action="append", default=[],
                    help="text typed into the first textarea and sent with Enter (repeatable, e.g. a chat question)")
    ap.add_argument("--until", default="", help="after typing, wait until the page text contains this")
    ap.add_argument("--until-count", type=int, default=1, help="... at least this many times")
    ap.add_argument("--timeout", type=float, default=240)
    a = ap.parse_args()

    prof = tempfile.mkdtemp(prefix="edge-cdp-")
    edge = subprocess.Popen([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                             "--no-first-run", f"--user-data-dir={prof}",
                             f"--remote-debugging-port={PORT}",
                             f"--window-size={a.width},{a.height}", "about:blank"])
    try:
        for _ in range(60):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                page = next(t for t in tabs if t["type"] == "page")
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.5)
        t = Tab(page["webSocketDebuggerUrl"])
        t.call("Emulation.setDeviceMetricsOverride", width=a.width, height=a.height,
               deviceScaleFactor=1, mobile=False)
        t.call("Page.navigate", url=a.url)
        time.sleep(a.wait)
        for text in a.type:
            t.js("(() => { const e = document.querySelector('textarea'); e.focus(); return !!e; })()")
            t.call("Input.insertText", text=text)
            time.sleep(0.5)
            print("typed:", t.js("document.querySelector('textarea').value"))
            t.call("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", text="\r",
                   windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
            t.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter",
                   windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
            time.sleep(1)
            if t.js("document.querySelector('textarea').value"):      # Enter not taken: click send
                t.js("document.querySelector('[data-testid=\"stChatInputSubmitButton\"]').click()")
            if a.until:
                end = time.time() + a.timeout
                while time.time() < end:
                    n = t.js("document.body.innerText.split(%s).length - 1" % json.dumps(a.until)) or 0
                    if n >= a.until_count and not t.js("document.body.innerText.includes('Running...')"):
                        break
                    time.sleep(2)
                else:
                    print("timeout waiting for", repr(a.until))
            time.sleep(2)
        for code in a.js:
            print("js ->", t.js(code))
            time.sleep(2)
        png = base64.b64decode(t.call("Page.captureScreenshot", format="png")["data"])
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"{a.name}.png").write_bytes(png)
        print(OUT / f"{a.name}.png")
    finally:
        edge.terminate()
        try:
            edge.wait(10)
        except subprocess.TimeoutExpired:
            edge.kill()
        shutil.rmtree(prof, ignore_errors=True)


if __name__ == "__main__":
    main()
