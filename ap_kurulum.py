#!/usr/bin/env python3
import os
import sys
import time
import shutil
import threading
import subprocess

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, Confirm
from rich.table import Table
from rich.progress import Progress, BarColumn, TextColumn, DownloadColumn, TransferSpeedColumn

from src.net_manager import list_ethernet_interfaces, setup_tftp_network, restore_ethernet
from src.tftp_server import TFTPServer
from src.dhcp_server import assign_ap_ip
from src.ap_configurator import is_telnet_reachable, configure_ap_telnet

console = Console()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TFTP_DIR = os.path.join(BASE_DIR, "tftp")
DEFAULT_IMG = os.path.join(TFTP_DIR, "c1140-k9w7-tar.default")
IMAGE_MIRROR_URL = "ftp://ftp.radio-portal.su/Cisco/!cisco_ios/Wireless/c1140/c1140-k9w7-tar.153-3.JB.tar"


def ensure_ios_image():
    """Autonomous IOS imajının (c1140-k9w7-tar.default) varlığını doğrular veya indirir."""
    os.makedirs(TFTP_DIR, exist_ok=True)
    if os.path.isfile(DEFAULT_IMG) and os.path.getsize(DEFAULT_IMG) > 1_000_000:
        console.print(f"[green]✓[/green] Autonomous IOS imajı hazır: [cyan]{DEFAULT_IMG}[/cyan]")
        return True

    console.print(
        Panel(
            "[yellow]tftp/c1140-k9w7-tar.default[/yellow] imaj dosyası bulunamadı.\n"
            "Eğer AP cihazlarınız Lightweight (MEB WLC / k9w8) moddaysa bu imaj gereklidir.",
            title="Autonomous IOS İmajı Eksik",
            border_style="yellow",
        )
    )
    secim = Prompt.ask(
        "İmajı nasıl temin etmek istersiniz?",
        choices=["indir", "dosya", "atla"],
        default="indir",
    )
    if secim == "indir":
        console.print(f"[cyan]İndiriliyor:[/cyan] {IMAGE_MIRROR_URL}")
        try:
            subprocess.run(
                ["curl", "-fL", "--connect-timeout", "15", IMAGE_MIRROR_URL, "-o", DEFAULT_IMG],
                check=True,
            )
            c1040_link = os.path.join(TFTP_DIR, "c1040-k9w7-tar.default")
            if not os.path.exists(c1040_link):
                os.symlink("c1140-k9w7-tar.default", c1040_link)
            console.print("[green]✓ İmaj başarıyla indirildi![/green]")
            return True
        except Exception as e:
            console.print(f"[red]İndirme başarısız oldu:[/red] {e}")
            return False
    elif secim == "dosya":
        path = Prompt.ask("Bilgisayarınızdaki .tar imaj dosyasının tam yolunu girin").strip()
        if os.path.isfile(path):
            shutil.copy2(path, DEFAULT_IMG)
            console.print("[green]✓ İmaj kopyalandı![/green]")
            return True
        console.print("[red]Belirtilen dosya bulunamadı.[/red]")
        return False
    return False


def select_interface():
    """Kullanıcıya AP'nin bağlı olduğu Ethernet arayüzünü seçtirir."""
    ifaces = list_ethernet_interfaces()
    if not ifaces:
        console.print("[red]Hata: Sistemde kablolu Ethernet arayüzü bulunamadı![/red]")
        sys.exit(1)

    if len(ifaces) == 1:
        iface = ifaces[0]["name"]
        console.print(f"[green]✓[/green] Ethernet arayüzü otomatik seçildi: [cyan]{iface}[/cyan]")
        return iface

    table = Table(title="Kablolu Ağ Arayüzleri")
    table.add_column("No", style="cyan")
    table.add_column("Arayüz", style="bold")
    table.add_column("Durum")
    for idx, item in enumerate(ifaces, 1):
        table.add_row(str(idx), item["name"], item["state"])
    console.print(table)

    idx = int(Prompt.ask("AP'nin bağlı olduğu arayüz numarası", choices=[str(i) for i in range(1, len(ifaces) + 1)], default="1"))
    return ifaces[idx - 1]["name"]


def ask_channel():
    """Kullanıcıya 2.4 GHz kanalını sorar."""
    console.print("\n[bold]2.4 GHz Kanal Seçimi[/bold] (Aynı kattaki AP'ler için 1, 6, 11 kanallarını farklı verin):")
    console.print("  [cyan]1[/cyan]  -> Kanal 1  (2412 MHz)")
    console.print("  [cyan]6[/cyan]  -> Kanal 6  (2437 MHz)")
    console.print("  [cyan]11[/cyan] -> Kanal 11 (2462 MHz)")
    console.print("  [cyan]oto[/cyan] -> Otomatik (En boş kanal / least-congested)")
    ch = Prompt.ask("Kanal seçiminiz", choices=["1", "6", "11", "oto"], default="1")
    return "least-congested" if ch == "oto" else ch


def run_tftp_transfer():
    """MODE tuşu ile TFTP üzerinden imaj yükleme işlemini canlı ilerleme çubuğuyla yönetir."""
    done_event = threading.Event()
    error_msg = {"text": None}

    console.print(
        Panel(
            "1. AP'nin arkasındaki [bold]Ethernet kablosunu çıkarın[/bold].\n"
            "2. Cihaz üzerindeki küçük [bold yellow]MODE[/bold yellow] tuşuna basılı tutun.\n"
            "3. Basılı tutarken [bold]Ethernet kablosunu takın[/bold].\n"
            "4. LED ışık [bold red]Kırmızı / Kehribar[/bold red] renge dönene kadar (~20-25 sn) bekleyip tuşu [bold]bırakın[/bold].",
            title="MODE Tuşu İle İmaj Yükleme",
            border_style="cyan",
        )
    )

    with Progress(
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        DownloadColumn(),
        TransferSpeedColumn(),
        console=console,
    ) as progress:
        task_id = progress.add_task("[yellow]AP'nin TFTP isteği bekleniyor...", total=None)

        def on_event(ev, data):
            if ev == "request":
                progress.update(task_id, description=f"[cyan]Gönderiliyor: {data['filename']}")
            elif ev == "progress":
                progress.update(task_id, total=data["total"], completed=data["sent"])
            elif ev == "done":
                progress.update(task_id, completed=data["total"], description="[green]✓ İmaj gönderimi tamamlandı!")
                done_event.set()
            elif ev == "error":
                error_msg["text"] = data["message"]
                done_event.set()

        server = TFTPServer(TFTP_DIR, on_event=on_event)
        try:
            server.start()
            while not done_event.is_set():
                done_event.wait(0.5)
        finally:
            server.stop()

    if error_msg["text"]:
        raise RuntimeError(error_msg["text"])


def main():
    console.print(
        Panel.fit(
            "[bold cyan]Cisco Aironet (1042N / 1142N) Autonomous AP Kurulum Sihirbazı[/bold cyan]\n"
            "Lightweight (MEB WLC) -> Autonomous dönüşüm ve Wi-Fi yapılandırma aracı",
            border_style="cyan",
        )
    )

    has_image = ensure_ios_image()
    iface = select_interface()

    console.print("\n[cyan]*[/cyan] Geçici TFTP/DHCP ağı (10.0.0.2/24) hazırlanıyor (yetki penceresi açılabilir)...")
    try:
        setup_tftp_network(iface)
        console.print("[green]✓[/green] Ağ ayarları ve port izinleri (UDP 67/69) hazır.")
    except Exception as e:
        console.print(f"[red]Ağ ayarlanamadı:[/red] {e}")
        sys.exit(1)

    last_ssid = "OKUL_WIFI"
    last_pass = ""
    ap_count = 1

    try:
        while True:
            console.rule(f"[bold cyan]{ap_count}. Access Point Yapılandırması[/bold cyan]")

            ssid = Prompt.ask("Yayınlanacak Wi-Fi Adı (SSID)", default=last_ssid).strip()
            while True:
                pw_prompt = "Wi-Fi Şifresi (en az 8 karakter)"
                password = Prompt.ask(pw_prompt, default=last_pass if last_pass else None).strip()
                if len(password) >= 8:
                    break
                console.print("[red]Şifre en az 8 karakter olmalıdır![/red]")

            ch24 = ask_channel()
            hostname = Prompt.ask("Cihaz Adı (Hostname)", default=f"AP-OKUL-{ap_count}").strip()

            last_ssid = ssid
            last_pass = password

            need_flash = False
            if has_image:
                need_flash = Confirm.ask(
                    "Cihaz Lightweight modda mı (Autonomous imaj yüklensin mi)?",
                    default=True,
                )

            if need_flash:
                run_tftp_transfer()
                console.print("[yellow]Cihaz imajı flash belleğe yazıp yeniden başlıyor (~60-90 sn)...[/yellow]")

            if not is_telnet_reachable("10.0.0.1", 23):
                with console.status("[cyan]Cihazın IP istemesi (DHCP) bekleniyor...[/cyan]"):
                    mac = assign_ap_ip(iface, on_log=lambda m: console.log(m))
                console.print(f"[green]✓[/green] Cihaza 10.0.0.1 atandı (MAC: [bold]{mac}[/bold]). Telnet için 6 sn bekleniyor...")
                time.sleep(6.0)

            with console.status("[cyan]Wi-Fi, parola ve kanal ayarları cihaza yükleniyor...[/cyan]"):
                result = configure_ap_telnet(
                    ssid=ssid,
                    password=password,
                    ch24=ch24,
                    ch5="least-congested",
                    hostname=hostname,
                    on_log=lambda m: console.log(m),
                )

            console.print(
                Panel(
                    f"[bold green]✓ {result['hostname']} kurulumu tamamlandı ve hafızaya kaydedildi![/bold green]\n\n"
                    f"[bold]SSID:[/bold] {result['ssid']}  |  "
                    f"[bold]2.4 GHz Kanal:[/bold] {result['ch24']}  |  "
                    f"[bold]5 GHz Kanal:[/bold] {result['ch5']}\n\n"
                    f"[dim]{result['brief']}[/dim]",
                    title="Kurulum Başarılı",
                    border_style="green",
                )
            )

            ap_count += 1
            if not Confirm.ask("\nBaşka bir AP daha kurmak istiyor musunuz?", default=True):
                break

    except KeyboardInterrupt:
        console.print("\n[yellow]İşlem kullanıcı tarafından sonlandırıldı.[/yellow]")
    finally:
        console.print("\n[cyan]*[/cyan] Kablolu ağ ayarlarınız eski (otomatik DHCP) haline döndürülüyor...")
        restore_ethernet(iface)
        console.print("[green]✓ İşlem tamamlandı. Güle güle kullanın![/green]")


if __name__ == "__main__":
    main()
