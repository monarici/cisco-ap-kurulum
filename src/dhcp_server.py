import time
import socket
import struct
import select


def _parse_dhcp_options(opts_bytes):
    opts = {}
    i = 0
    while i < len(opts_bytes):
        code = opts_bytes[i]
        if code == 255:
            break
        if code == 0:
            i += 1
            continue
        if i + 1 >= len(opts_bytes):
            break
        length = opts_bytes[i + 1]
        val = opts_bytes[i + 2 : i + 2 + length]
        opts[code] = val
        i += 2 + length
    return opts


def _build_dhcp_reply(req_data, msg_type, server_ip, offer_ip, subnet_mask="255.255.255.0"):
    _, htype, hlen, _, xid, _, flags = struct.unpack("!BBBBIHH", req_data[:12])
    ciaddr = req_data[12:16]
    chaddr = req_data[28:44]
    boot_file = b"c1140-k9w7-tar.default"

    pkt = bytearray(240)
    struct.pack_into("!BBBBIHH", pkt, 0, 2, htype, hlen, 0, xid, 0, flags)
    pkt[12:16] = ciaddr
    pkt[16:20] = socket.inet_aton(offer_ip)
    pkt[20:24] = socket.inet_aton(server_ip)
    pkt[28:44] = chaddr
    pkt[108 : 108 + len(boot_file)] = boot_file
    pkt[236:240] = b"\x63\x82\x53\x63"

    opts = bytearray()
    opts += bytes([53, 1, msg_type])
    opts += bytes([54, 4]) + socket.inet_aton(server_ip)
    opts += bytes([51, 4]) + struct.pack("!I", 86400)
    opts += bytes([1, 4]) + socket.inet_aton(subnet_mask)
    opts += bytes([3, 4]) + socket.inet_aton(server_ip)
    srv_bytes = server_ip.encode("ascii")
    opts += bytes([66, len(srv_bytes)]) + srv_bytes
    opts += bytes([150, 4]) + socket.inet_aton(server_ip)
    opts += b"\xff"
    return bytes(pkt + opts)


def assign_ap_ip(iface, server_ip="10.0.0.2", offer_ip="10.0.0.1", timeout=150, on_log=None):
    """
    Belirtilen Ethernet arayüzünde DHCP Discover/Request dinler ve AP'ye IP atar.
    Başarılı olursa cihazın MAC adresini döndürür, zaman aşımında TimeoutError fırlatır.
    """
    log = on_log or (lambda msg: None)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, iface.encode("utf-8") + b"\x00")
    sock.bind(("0.0.0.0", 67))

    log(f"{iface} üzerinde cihazın IP istemesi (DHCP) bekleniyor...")
    assigned_mac = None
    start = time.time()

    try:
        while time.time() - start < timeout:
            r, _, _ = select.select([sock], [], [], 1.0)
            if not r:
                continue
            data, _ = sock.recvfrom(4096)
            if len(data) < 240:
                continue
            mac = ":".join(f"{b:02x}" for b in data[28:34])
            opts = _parse_dhcp_options(data[240:])
            msg_type = opts.get(53, b"\x00")[0]
            hostname = opts.get(12, b"").decode("utf-8", errors="replace")

            if msg_type == 1:  # DISCOVER
                log(f"DHCP Discover alındı (MAC: {mac}, Host: {hostname}) -> {offer_ip} öneriliyor")
                reply = _build_dhcp_reply(data, 2, server_ip, offer_ip)
                sock.sendto(reply, ("255.255.255.255", 68))
            elif msg_type == 3:  # REQUEST
                reply = _build_dhcp_reply(data, 5, server_ip, offer_ip)
                sock.sendto(reply, ("255.255.255.255", 68))
                log(f"DHCP ACK gönderildi: {offer_ip} başarıyla atandı (MAC: {mac})")
                assigned_mac = mac
                break
    finally:
        sock.close()

    if not assigned_mac:
        raise TimeoutError(f"{timeout} saniye içinde AP'den DHCP isteği gelmedi.")
    return assigned_mac
