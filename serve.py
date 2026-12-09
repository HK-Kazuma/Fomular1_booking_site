"""開発用のサーバー：web/ を http://localhost:8000 で出す。

  python serve.py          # ポートを変えるときは python serve.py 8080

python -m http.server との違い：
  ・毎回「キャッシュを使わない」と返す。ブラウザが古い JS・JSON・モデルを使い続けて、
    パイプラインで作り直した結果（stands.json・models.json・.glb）や JS の変更が画面に出ない、ということがない
  ・同じポートで別のサーバーが動いていたら起動しない（Windows では2つのサーバーが同じポートで動けてしまい、
    どちらが答えるか分からなくなるため）
"""
import functools
import http.server
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "web"


class NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address = False


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    handler = functools.partial(NoCacheHandler, directory=str(ROOT))
    try:
        httpd = Server(("", port), handler)
    except OSError:
        sys.exit(f"ポート {port} はほかのサーバーが使っています。そのサーバーを止めるか、python serve.py 8080 のように別のポートで")
    print(f"http://localhost:{port}/ で開いてください（{ROOT} を出しています。止めるときは Ctrl+C）")
    with httpd:
        httpd.serve_forever()


if __name__ == "__main__":
    main()
