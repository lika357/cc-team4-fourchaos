"""Запуск демонстрации на ноутбуке и в общей сети."""
import os
import socket
from app import app, initialize, import_flow, ROOT, connect
from contextlib import closing

if __name__ == "__main__":
    initialize()
    source = ROOT / "local-data/historical-flow.csv"
    if source.exists():
        import_flow(source)
    else:
        import_flow(ROOT / "sample-flow.csv", sample=True)
    with closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as sock:
        try:
            sock.connect(("192.0.2.1", 80))
            address = sock.getsockname()[0]
        except OSError:
            address = socket.gethostbyname(socket.gethostname())
    os.environ.setdefault("ISKRA_BASE_URL", f"http://{address}:5050")
    print("QR для телефона:", os.environ["ISKRA_BASE_URL"] + "/poster")
    print("Панель на ноутбуке: http://127.0.0.1:5050/staff")
    app.run(host="0.0.0.0", port=5050)
