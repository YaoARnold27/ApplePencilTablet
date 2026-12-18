import ctypes
from aiohttp import web, WSMsgType

# 配置：是否传输 Apple Pencil 的鼠标点击
CLICK = True

# iPad 网页中用于映射的区域，坐标均使用 0.0～1.0
TOP_LEFT = (0.0, 0.0)
BOTTOM_RIGHT = (1.0, 1.0)

# --- Win32 SendInput 定义 ---
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_ABSOLUTE = 0x8000

def validate_mapping_region():
    left, top = TOP_LEFT
    right, bottom = BOTTOM_RIGHT
    if not (0.0 <= left < right <= 1.0 and 0.0 <= top < bottom <= 1.0):
        raise ValueError("TOP_LEFT 和 BOTTOM_RIGHT 必须在 0.0～1.0 范围内，且左上角小于右下角")

validate_mapping_region()

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

class INPUT(ctypes.Structure):
    class _INPUT(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT)]
    _anonymous_ = ("_input",)
    _fields_ = [("type", ctypes.c_ulong), ("_input", _INPUT)]

def send_mouse(nx, ny, flags=0):
    left, top = TOP_LEFT
    right, bottom = BOTTOM_RIGHT

    # 将 iPad 页面中的映射区域线性映射到整个电脑屏幕
    screen_x = (nx - left) / (right - left)
    screen_y = (ny - top) / (bottom - top)

    x = int(max(0.0, min(1.0, screen_x)) * 65535)
    y = int(max(0.0, min(1.0, screen_y)) * 65535)
    inp = INPUT(type=0, mi=MOUSEINPUT(x, y, 0, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | flags, 0, None))
    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

# --- 前端页面 ---
HTML = """<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<meta name="apple-mobile-web-app-capable" content="yes">
<style>
  html, body { margin:0; padding:0; width:100vw; height:100vh; overflow:hidden; background:#111; touch-action:none; user-select:none; -webkit-user-select:none; -webkit-touch-callout:none; }
  #pad { width:100%; height:100%; display:flex; align-items:center; justify-content:center; color:#555; font-family:sans-serif; }
</style>
</head>
<body>
<div id="pad">Pen Only Area (Connecting...)</div>
<script>
const pad = document.getElementById('pad');
const ws = new WebSocket(`ws://${location.host}/ws`);
ws.onopen = () => pad.textContent = 'Connected - Use Apple Pencil';
ws.onclose = () => pad.textContent = 'Disconnected';

function send(type, e) {
  if (e.pointerType !== 'pen' || ws.readyState !== 1) return;
  const x = (e.clientX / window.innerWidth).toFixed(4);
  const y = (e.clientY / window.innerHeight).toFixed(4);
  ws.send(`${type},${x},${y},${e.pressure.toFixed(3)}`);
}
pad.addEventListener('pointerdown', e => { e.preventDefault(); send('d', e); });
pad.addEventListener('pointermove', e => { e.preventDefault(); send('m', e); });
pad.addEventListener('pointerup',   e => { e.preventDefault(); send('u', e); });
pad.addEventListener('pointercancel', e => { e.preventDefault(); send('u', e); });
</script>
</body>
</html>"""

async def index(request):
    return web.Response(text=HTML, content_type='text/html')

async def ws_handler(request):
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    mouse_down = False
    last_x, last_y = 0.5, 0.5
    async for msg in ws:
        if msg.type == WSMsgType.TEXT:
            try:
                t, x, y, _pressure = msg.data.split(',')
                nx, ny = float(x), float(y)
            except (ValueError, AttributeError):
                continue

            last_x, last_y = nx, ny
            if t == 'd':
                if CLICK:
                    send_mouse(nx, ny, MOUSEEVENTF_LEFTDOWN)
                    mouse_down = True
            elif t == 'm':
                send_mouse(nx, ny)
            elif t == 'u':
                if CLICK and mouse_down:
                    send_mouse(nx, ny, MOUSEEVENTF_LEFTUP)
                    mouse_down = False

    if mouse_down:
        send_mouse(last_x, last_y, MOUSEEVENTF_LEFTUP)
    return ws

app = web.Application()
app.add_routes([web.get('/', index), web.get('/ws', ws_handler)])
web.run_app(app, host='0.0.0.0', port=8080)
