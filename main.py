from flask import Flask, render_template, jsonify
from pymavlink import mavutil
import glob
import threading
import time

app = Flask(__name__)
BAUD = 115200
FALLBACK_PORT = '/dev/ttyACM1'

lock = threading.Lock()
data = {
    "port": None, "mode": None, "armed": None,
    "voltage": None, "battery": None, "sats": None,
    "altitude": None, "groundspeed": None, "climb": None, "heading": None,
    "pitch": None, "roll": None, "yaw": None,
}
last_heartbeat = 0.0


def find_port():
    # Nama by-id tidak berubah walaupun nomor ttyACM berubah
    ports = sorted(glob.glob('/dev/serial/by-id/*if00*'))
    return ports[0] if ports else FALLBACK_PORT


def update(**values):
    with lock:
        data.update(values)


def handle(msg):
    global last_heartbeat
    kind = msg.get_type()

    if kind == 'HEARTBEAT':
        last_heartbeat = time.time()
        update(mode=mavutil.mode_string_v10(msg),
               armed=bool(msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED))
    elif kind == 'SYS_STATUS':
        update(voltage=None if msg.voltage_battery == 65535 else msg.voltage_battery / 1000,
               battery=None if msg.battery_remaining < 0 else msg.battery_remaining)
    elif kind == 'GPS_RAW_INT':
        update(sats=None if msg.satellites_visible == 255 else msg.satellites_visible)
    elif kind == 'GLOBAL_POSITION_INT':
        update(altitude=msg.relative_alt / 1000)
    elif kind == 'VFR_HUD':
        update(groundspeed=msg.groundspeed, climb=msg.climb, heading=msg.heading)
    elif kind == 'ATTITUDE':
        deg = 57.29578
        update(pitch=msg.pitch * deg, roll=msg.roll * deg, yaw=(msg.yaw * deg) % 360)


def read_mavlink():
    while True:
        master = None
        try:
            port = find_port()
            print(f"Mencoba {port} @ {BAUD}...")
            master = mavutil.mavlink_connection(port, baud=BAUD)
            if not master.wait_heartbeat(timeout=10):
                raise TimeoutError("Tidak ada heartbeat")
            print("anjay konek, Paks")
            update(port=port)

            master.mav.request_data_stream_send(
                master.target_system, master.target_component,
                mavutil.mavlink.MAV_DATA_STREAM_ALL, 10, 1)

            last_message = time.time()
            while True:
                msg = master.recv_match(blocking=True, timeout=1)
                if msg and msg.get_srcSystem() == master.target_system \
                        and msg.get_srcComponent() == 1:
                    last_message = time.time()
                    handle(msg)
                elif time.time() - last_message > 5:
                    raise TimeoutError("Data berhenti")
        except Exception as e:
            print(f"Error MAVLink: {e}")
            if master:
                master.close()
            time.sleep(2)


def pi_status():
    try:
        with open('/sys/class/thermal/thermal_zone0/temp') as f:
            temp = int(f.read()) / 1000
        with open('/proc/meminfo') as f:
            mem = {line.split(':')[0]: int(line.split()[1]) for line in f}
        return temp, round(100 * (1 - mem['MemAvailable'] / mem['MemTotal']))
    except (OSError, KeyError, ValueError):
        return None, None


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/data')
def get_data():
    with lock:
        result = dict(data)
    result["connected"] = time.time() - last_heartbeat < 3
    result["cpu_temp"], result["ram"] = pi_status()
    return jsonify(result)


if __name__ == '__main__':
    threading.Thread(target=read_mavlink, daemon=True).start()
    app.run(host='0.0.0.0', port=5000, debug=False)