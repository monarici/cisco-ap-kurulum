import time
import socket
import select


def _strip_telnet_iac(data):
    out = bytearray()
    i = 0
    while i < len(data):
        if data[i] == 255:  # IAC
            if i + 2 < len(data):
                i += 3
            else:
                break
        else:
            out.append(data[i])
            i += 1
    return bytes(out)


class TelnetAP:
    def __init__(self, host="10.0.0.1", port=23, retries=20):
        for attempt in range(retries):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(4.0)
            try:
                s.connect((host, port))
                self.sock = s
                return
            except Exception:
                s.close()
                if attempt == retries - 1:
                    raise
                time.sleep(2.0)

    def read_until(self, wait=1.2):
        buf = b""
        end = time.time() + wait
        while time.time() < end:
            r, _, _ = select.select([self.sock], [], [], 0.2)
            if r:
                chunk = self.sock.recv(4096)
                if not chunk:
                    break
                i = 0
                while i + 2 < len(chunk):
                    if chunk[i] == 255 and chunk[i + 1] in (251, 252, 253, 254):
                        cmd = chunk[i + 1]
                        opt = chunk[i + 2]
                        if cmd == 253:
                            self.sock.sendall(bytes([255, 252, opt]))
                        elif cmd == 251:
                            self.sock.sendall(bytes([255, 254, opt]))
                        i += 3
                    else:
                        i += 1
                buf += _strip_telnet_iac(chunk)
        return buf.decode("utf-8", errors="replace")

    def send_cmd(self, cmd, wait=0.6):
        self.sock.sendall((cmd + "\r\n").encode("utf-8"))
        return self.read_until(wait)

    def close(self):
        self.sock.close()


def is_telnet_reachable(host="10.0.0.1", port=23, timeout=2.0):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((host, port))
        s.close()
        return True
    except Exception:
        s.close()
        return False


def configure_ap_telnet(
    ssid,
    password,
    ch24="least-congested",
    ch5="least-congested",
    hostname="AP-OKUL-1",
    host="10.0.0.1",
    enable_secret="Cisco",
    on_log=None,
):
    """
    Autonomous Cisco AP'ye Telnet ile bağlanıp SSID, WPA2 parola, kanal ve köprü ayarlarını uygular.
    """
    log = on_log or (lambda msg: None)
    log(f"{host}:23 üzerinden Telnet bağlantısı kuruluyor...")
    tn = TelnetAP(host, 23)
    banner = tn.read_until(1.5)

    out = ""
    if "Username:" in banner:
        out = tn.send_cmd("Cisco", 1.0)
        if "Password:" in out:
            out = tn.send_cmd("Cisco", 1.0)
    elif "Password:" in banner:
        out = tn.send_cmd("Cisco", 1.0)
    else:
        out = tn.send_cmd("", 1.0)

    if ">" in out:
        out = tn.send_cmd("enable", 1.0)
        if "Password:" in out:
            out = tn.send_cmd(enable_secret, 1.0)

    tn.send_cmd("terminal length 0", 0.5)

    commands = [
        "configure terminal",
        f"hostname {hostname}",
        f"enable secret {enable_secret}",
        f"dot11 ssid {ssid}",
        "authentication open",
        "authentication key-management wpa version 2",
        "guest-mode",
        f"wpa-psk ascii 0 {password}",
        "exit",
        "interface Dot11Radio0",
        "no ip address",
        "encryption mode ciphers aes-ccm",
        f"ssid {ssid}",
        f"channel {ch24}",
        "bridge-group 1",
        "no shutdown",
        "exit",
        "interface Dot11Radio1",
        "no ip address",
        "encryption mode ciphers aes-ccm",
        f"ssid {ssid}",
        f"channel {ch5}",
        "bridge-group 1",
        "no shutdown",
        "exit",
        "interface GigabitEthernet0",
        "bridge-group 1",
        "no shutdown",
        "exit",
        "end",
        "write memory",
    ]

    for cmd in commands:
        wait_t = 4.0 if cmd == "write memory" else 0.5
        res = tn.send_cmd(cmd, wait_t)
        if cmd == "write memory":
            log(f"Hafızaya kayıt sonucu: {res.strip()}")

    brief = tn.send_cmd("show ip interface brief", 1.5)
    running = tn.send_cmd("show running-config | include hostname|ssid|channel|encryption", 1.5)
    tn.close()

    return {
        "hostname": hostname,
        "ssid": ssid,
        "ch24": ch24,
        "ch5": ch5,
        "brief": brief.strip(),
        "running": running.strip(),
    }
