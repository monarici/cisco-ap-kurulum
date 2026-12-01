import os
import socket
import struct
import threading

OP_RRQ = 1
OP_WRQ = 2
OP_DATA = 3
OP_ACK = 4
OP_ERROR = 5
OP_OACK = 6


def _parse_rrq(data):
    parts = data[2:].split(b"\x00")
    filename = parts[0].decode("utf-8", errors="replace")
    mode = parts[1].decode("utf-8", errors="replace").lower() if len(parts) > 1 else "octet"
    options = {}
    i = 2
    while i + 1 < len(parts) and parts[i]:
        opt_name = parts[i].decode("utf-8", errors="replace").lower()
        opt_val = parts[i + 1].decode("utf-8", errors="replace")
        options[opt_name] = opt_val
        i += 2
    return filename, mode, options


class TFTPServer:
    """Cisco IOS uyumlu (blksize/tsize/timeout destekli) TFTP sunucusu."""

    def __init__(self, tftp_dir, bind_ip="0.0.0.0", port=69, on_event=None):
        self.tftp_dir = tftp_dir
        self.bind_ip = bind_ip
        self.port = port
        self.on_event = on_event or (lambda event, data: None)
        self._stop_event = threading.Event()
        self._sock = None
        self._thread = None

    def start(self):
        os.makedirs(self.tftp_dir, exist_ok=True)
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.settimeout(1.0)
        self._sock.bind((self.bind_ip, self.port))
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)
        self._thread.start()
        self.on_event("listening", {"ip": self.bind_ip, "port": self.port})

    def stop(self):
        self._stop_event.set()
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass
        if self._thread:
            self._thread.join(timeout=2.0)

    def _serve_loop(self):
        while not self._stop_event.is_set():
            try:
                packet, client_addr = self._sock.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                break

            if len(packet) >= 4:
                opcode = struct.unpack("!H", packet[:2])[0]
                if opcode == OP_RRQ:
                    self._handle_client(client_addr, packet)

    def _handle_client(self, client_addr, packet):
        filename, _, options = _parse_rrq(packet)
        clean_name = os.path.basename(filename.lstrip("/\\"))
        filepath = os.path.join(self.tftp_dir, clean_name)

        self.on_event("request", {"client": client_addr, "filename": clean_name})

        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(3.0)

        if not os.path.isfile(filepath):
            err_pkt = struct.pack("!HH", OP_ERROR, 1) + b"File not found\x00"
            sock.sendto(err_pkt, client_addr)
            sock.close()
            self.on_event("error", {"message": f"Dosya bulunamadı: {filepath}"})
            return

        filesize = os.path.getsize(filepath)
        blksize = 512
        ack_options = {}

        if "blksize" in options:
            try:
                req_blk = int(options["blksize"])
                if 8 <= req_blk <= 65464:
                    blksize = req_blk
                    ack_options["blksize"] = str(blksize)
            except ValueError:
                pass

        if "tsize" in options:
            ack_options["tsize"] = str(filesize)

        if "timeout" in options:
            try:
                to_val = int(options["timeout"])
                if 1 <= to_val <= 255:
                    sock.settimeout(float(to_val))
                    ack_options["timeout"] = str(to_val)
            except ValueError:
                pass

        with open(filepath, "rb") as f:
            if ack_options:
                oack_pkt = struct.pack("!H", OP_OACK)
                for k, v in ack_options.items():
                    oack_pkt += k.encode("ascii") + b"\x00" + v.encode("ascii") + b"\x00"
                for _ in range(5):
                    sock.sendto(oack_pkt, client_addr)
                    try:
                        resp, addr = sock.recvfrom(1024)
                        if addr == client_addr and len(resp) >= 4:
                            op, blk = struct.unpack("!HH", resp[:4])
                            if op == OP_ACK and blk == 0:
                                break
                    except socket.timeout:
                        continue
                else:
                    sock.close()
                    self.on_event("error", {"message": "OACK zaman aşımı"})
                    return

            block_num = 1
            sent_bytes = 0
            while not self._stop_event.is_set():
                chunk = f.read(blksize)
                data_pkt = struct.pack("!HH", OP_DATA, block_num & 0xFFFF) + chunk
                for _ in range(6):
                    sock.sendto(data_pkt, client_addr)
                    try:
                        resp, addr = sock.recvfrom(1024)
                        if addr == client_addr and len(resp) >= 4:
                            op, ack_blk = struct.unpack("!HH", resp[:4])
                            if op == OP_ACK and ack_blk == (block_num & 0xFFFF):
                                break
                    except socket.timeout:
                        continue
                else:
                    sock.close()
                    self.on_event("error", {"message": f"Blok {block_num} zaman aşımı"})
                    return

                sent_bytes += len(chunk)
                self.on_event("progress", {"sent": sent_bytes, "total": filesize})

                if len(chunk) < blksize:
                    self.on_event("done", {"filename": clean_name, "total": filesize})
                    break
                block_num += 1

        sock.close()
