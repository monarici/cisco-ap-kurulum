# Cisco Aironet (1042N / 1142N) Autonomous AP Kurulum Aracı

Bu proje, fabrika çıkışı **Lightweight (CAPWAP / WLC / MEB FATİH)** modunda olan **Cisco Aironet (`AIR-LAP1042N` / `AIR-LAP1142N`)** Access Point cihazlarını tek başına çalışabilen **Autonomous (`k9w7`)** moda dönüştürmek ve etkileşimli olarak **SSID, parola, kanal ve cihaz adı** ayarlarını otomatik yüklemek için geliştirilmiştir.

## Özellikler

- **Etkileşimli Sihirbaz:** SSID, WPA2 parola, 2.4 GHz kanal (`1`, `6`, `11` veya `otomatik`) ve cihaz adını kullanıcıya sorarak uygular.
- **Wi-Fi İnternetini Bozmadan Kurulum:** Kablolu Ethernet portuna geçici olarak `10.0.0.2/24` atar, `never-default` kuralıyla Wi-Fi üzerinden internet bağlantınızı korur.
- **Dahili TFTP ve DHCP Sunucusu:** Harici TFTP/DHCP programı gerektirmez; `MODE` tuşuyla imaj yüklerken canlı ilerleme çubuğu gösterir.
- **Otomatik Telnet Yapılandırma:** Cihaz açıldığında `10.0.0.1` IP'sini atar, `Dot11Radio0` (2.4 GHz) ve `Dot11Radio1` (5 GHz) arayüzlerini köprü modunda (`BVI1` DHCP) yapılandırır ve `write memory` ile kalıcı olarak kaydeder.
- **Otomatik Temizlik:** Kurulum bittiğinde veya çıkış yaptığınızda kablolu bağlantınızı otomatik olarak eski DHCP haline geri döndürür.

## Gereksinimler

- Linux (Pardus / Debian / Ubuntu — NetworkManager `nmcli` ve `pkexec` kurulu sistemler)
- Python 3.8+
- PoE destekli switch (veya 48V adaptör) + Ethernet kablosu (Konsol kablosuna gerek yoktur!)

## Kurulum

```bash
git clone https://github.com/monarici/cisco-ap-kurulum.git
cd cisco-ap-kurulum
./install.sh
```

## Kullanım

```bash
./run.sh
```

1. Program açıldığında `tftp/c1140-k9w7-tar.default` imajını kontrol eder (yoksa otomatik indirme seçeneği sunar).
2. AP'nin bağlı olduğu Ethernet arayüzünü seçersiniz.
3. **SSID**, **Parola**, **Kanal** (`1`, `6`, `11` veya `oto`) ve **Hostname** bilgilerini girersiniz.
4. Cihaz Lightweight moddaysa ekrandaki **MODE tuşu** yönergesini izlersiniz:
   - Ethernet kablosunu çıkarın.
   - **MODE** tuşuna basılı tutarak Ethernet kablosunu takın.
   - LED **Kırmızı / Kehribar** olana kadar (~20-25 sn) bekleyip bırakın.
5. İmaj aktarımı (%100) ve cihazın yeniden açılıp yapılandırılması otomatik olarak tamamlanır.

## Çoklu AP / Çok Katlı Bina İçin Kanal Planı Tavsiyesi

Aynı ağ adını (SSID) ve şifreyi kullanan cihazlar arasında kesintisiz geçiş (**Roaming**) sağlamak ve sinyal çakışmasını önlemek için 2.4 GHz'de sadece **1, 6 ve 11** kanallarını çapraz kullanın:

| Kat / Bölge | Sol AP Kanalı | Sağ AP Kanalı |
| :--- | :---: | :---: |
| 1. Kat | Kanal `1` | Kanal `6` |
| 2. Kat | Kanal `11` | Kanal `1` |
| 3. Kat | Kanal `6` | Kanal `11` |
