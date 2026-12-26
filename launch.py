import threading
import time
import webbrowser
from urllib.request import urlopen
import uvicorn

URL = 'http://127.0.0.1:8790'


def alive():
    try:
        with urlopen(URL + '/api/health', timeout=.5) as response:
            return b'DevForge' in response.read(200)
    except OSError:
        return False


def open_tab():
    for _ in range(50):
        if alive():
            webbrowser.open(URL)
            return
        time.sleep(.2)


if __name__ == '__main__':
    if alive():
        webbrowser.open(URL)
    else:
        threading.Thread(target=open_tab, daemon=True).start()
        uvicorn.run('backend.main:app', host='127.0.0.1', port=8790)

