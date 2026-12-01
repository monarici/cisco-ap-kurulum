import os
import glob
import subprocess


def list_ethernet_interfaces():
    """Sistemdeki kablolu Ethernet arayüzlerini listeler."""
    interfaces = []
    for path in sorted(glob.glob("/sys/class/net/*")):
        iface = os.path.basename(path)
        if iface == "lo":
            continue
        # Kablosuz arayüzleri (wireless klasörü olanları) atla
        if os.path.exists(os.path.join(path, "wireless")):
            continue
        # Sanal docker/veth/virbr arayüzlerini atla
        if iface.startswith(("docker", "veth", "br-", "virbr", "tun", "tap")):
            continue
        operstate = "unknown"
        try:
            with open(os.path.join(path, "operstate"), "r") as f:
                operstate = f.read().strip()
        except Exception:
            pass
        interfaces.append({"name": iface, "state": operstate})
    return interfaces


def setup_tftp_network(iface, server_ip="10.0.0.2"):
    """
    Ethernet arayüzüne Wi-Fi internetini kesmeden 10.0.0.2/24 atar
    ve normal kullanıcının UDP 67/69 portlarını dinleyebilmesi için sysctl ayarlar.
    """
    script = f"""#!/bin/bash
set -e
sysctl -w net.ipv4.ip_unprivileged_port_start=53 >/dev/null
nmcli connection delete ap-tftp >/dev/null 2>&1 || true
nmcli connection add type ethernet con-name ap-tftp ifname {iface} \\
    ipv4.method manual ipv4.addresses {server_ip}/24 ipv4.never-default yes \\
    ipv6.method ignore connection.autoconnect no >/dev/null
nmcli connection up ap-tftp >/dev/null
"""
    tmp_sh = "/tmp/cisco_ap_setup_net.sh"
    with open(tmp_sh, "w") as f:
        f.write(script)
    os.chmod(tmp_sh, 0o755)
    try:
        subprocess.run(["pkexec", tmp_sh], check=True)
    finally:
        if os.path.exists(tmp_sh):
            os.remove(tmp_sh)


def restore_ethernet(iface, con_name="Kablolu bağlantı"):
    """
    Geçici ap-tftp profilini siler ve Ethernet arayüzünü standart DHCP moduna döndürür.
    """
    subprocess.run(["nmcli", "connection", "delete", "ap-tftp"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    res = subprocess.run(["nmcli", "connection", "show", con_name],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if res.returncode != 0:
        subprocess.run([
            "nmcli", "connection", "add", "type", "ethernet",
            "con-name", con_name, "ifname", iface, "connection.autoconnect", "yes"
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.run([
            "nmcli", "connection", "modify", con_name,
            "ipv4.method", "auto", "ipv4.never-default", "no",
            "ipv6.method", "auto", "connection.autoconnect", "yes"
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["nmcli", "connection", "up", con_name],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
