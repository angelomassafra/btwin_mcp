"""End-to-end smoke test: starts the BTWIN MCP server as a subprocess and
talks to it over stdio exactly like Claude Desktop does.

Run with:  python -m pytest tests   (or simply: python tests/test_server.py)
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1] / "btwin_mcp.py"


class Client:
    def __init__(self, workdir):
        env = dict(os.environ, BTWIN_WORKDIR=str(workdir))
        self.p = subprocess.Popen(
            [sys.executable, str(SERVER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=env, cwd=str(workdir),
        )
        self.n = 0

    def send(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if not notify:
            self.n += 1
            msg["id"] = self.n
        self.p.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
        self.p.stdin.flush()
        if notify:
            return None
        line = self.p.stdout.readline()
        assert line, "server closed stdout: " + self.p.stderr.read().decode("utf-8", "replace")
        return json.loads(line.decode("utf-8"))

    def call(self, name, args):
        r = self.send("tools/call", {"name": name, "arguments": args})
        return json.loads(r["result"]["content"][0]["text"])

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=10)


def _run_all():
    with tempfile.TemporaryDirectory() as tmp:
        c = Client(tmp)
        try:
            init = c.send("initialize", {"protocolVersion": "2024-11-05",
                                         "clientInfo": {"name": "test", "version": "0"},
                                         "capabilities": {}})
            assert init["result"]["serverInfo"]["name"] == "btwin"
            c.send("notifications/initialized", notify=True)
            assert "result" in c.send("ping")

            tools = c.send("tools/list")["result"]["tools"]
            assert {t["name"] for t in tools} == {"btwin_exec", "btwin_help"}

            h = c.call("btwin_help", {"query": "space"})
            assert h["matches"] > 0

            # Build a model, save to a *relative* path, plot it, use non-ASCII text.
            code = """
nodes = _hierarchy_flatten({"id": "site-1", "type": "bot:Site", "name": "Campus",
  "children": [{"id": "b-1", "type": "bot:Building", "name": "Café building",
    "children": [{"id": "st-1", "type": "bot:Storey", "name": "Floor 1",
      "children": [{"id": f"sp-{j}", "type": "bot:Space", "name": f"Room {j}"} for j in range(3)]}]}]})
doc = Serialization.JSONLODByObjects(objects=nodes, savePath="model.jsonld")
G = _cached_graph(doc)
GraphPlot.NetworkXByMatplotlib(G, savePath="model.png", dpi=50)
print("m² ok")
result = {"objects": len(nodes), "stats": _graph_stats(G)["nodes"], "color": Color.Orange()}
"""
            r = c.call("btwin_exec", {"code": code})
            assert r["ok"], r.get("error")
            assert r["result"]["objects"] == 6
            assert "m² ok" in r["stdout"]
            assert (Path(tmp) / "model.png").exists()
            assert any(Path(tmp).glob("model.json*"))

            # A timed-out script must not break the protocol for later calls.
            r = c.call("btwin_exec", {"code": "import time\nprint('x')\ntime.sleep(5)", "timeout": 1})
            assert r["ok"] is False and "timeout" in r["error"]
            r = c.call("btwin_exec", {"code": "result = 1 + 1"})
            assert r["ok"] and r["result"] == 2

            # A stray print outside btwin_exec must not corrupt the JSON-RPC stream.
            r = c.call("btwin_exec", {"code": "import sys\nsys.__stdout__.flush()\nresult='ok'"})
            assert r["ok"]
        finally:
            c.close()


def test_server_end_to_end():
    _run_all()


if __name__ == "__main__":
    _run_all()
    print("All tests passed.")
