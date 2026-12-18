"""Start the private QA dashboard from the repository root."""
import argparse
import os
import signal
import webbrowser

from ..cli import DEFAULT_HOME, ROOT, load
from .inputs import sdk_paths
from .server import App, Server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", default=DEFAULT_HOME)
    parser.add_argument("--config", default=ROOT / "harness.example.json")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    os.environ["PATH"] = os.pathsep.join([os.environ.get("PATH", os.defpath)] + sdk_paths())
    try:
        app = App(args.home, load(args.config))
    except BlockingIOError:
        parser.error("Dashboard đang chạy trong thư mục này. Dùng lại liên kết đã mở.")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    try:
        with Server(args.port, app) as server:
            url = f"http://127.0.0.1:{server.server_port}/#key={app.key}"
            print("Mở liên kết riêng trên máy này, không chia sẻ đường dẫn.\n" + url, flush=True)
            signal.signal(signal.SIGTERM, signal.default_int_handler)
            if not args.no_open:
                webbrowser.open(url)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except OSError as exc:
        parser.error(f"{exc}. Thử --port 8081")
    finally:
        app.close()


if __name__ == "__main__":
    main()
