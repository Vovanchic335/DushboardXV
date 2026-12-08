"""Узнать, что умеет телевизор в сети — без справочников по моделям.
  python detect_tv.py                 автосканирование (3-4 секунды)
  python detect_tv.py 192.168.1.50    проверить конкретный IP
Требуется: ничего; для mDNS (Chromecast/AirPlay) желательно: pip install zeroconf
"""
import ipaddress
import socket
import struct
import subprocess
import sys
import threading

PORTS = {8008: "Chromecast (HTTP)", 8009: "Chromecast (TLS)",
         7000: "AirPlay", 7100: "AirPlay/аудио", 1780: "DLNA/WMP", 49152: "DLNA/UPnP"}

def ssdp_scan(secs=3.0) -> dict:
    found = {}
    msg = (b"M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\n"
           b"MX: 2\r\nST: ssdp:all\r\n\r\n")
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, struct.pack("B", 2))
    s.settimeout(0.5)
    s.sendto(msg, ("239.255.255.250", 1900))
    end = __import__("time").time() + secs
    while __import__("time").time() < end:
        try:
            data, (ip, _) = s.recvfrom(65535)
        except OSError:
            continue
        head = {k.upper(): v for k, v in (line.split(":", 1) for line in data.decode("utf-8", "replace").split("\r\n")[1:] if ":" in line)}
        dev = found.setdefault(ip, {"dlna": False, "server": ""})
        if "MEDIARENDERER" in head.get("ST", "").upper():
            dev["dlna"] = True
        dev["server"] = head.get("SERVER", dev["server"])
    s.close()
    return found

def mdns_scan(secs=2.5) -> dict:
    found = {}
    try:
        from zeroconf import ServiceBrowser, Zeroconf, ServiceListener
    except ImportError:
        print("(mDNS пропущен: pip install zeroconf — чтобы видеть Chromecast/AirPlay)")
        return found
    class L(ServiceListener):
        def add_service(self, zconf, t, name):
            info = zconf.get_service_info(t, name)
            if not info:
                return
            ip = socket.inet_ntoa(info.addresses[0])
            dev = found.setdefault(ip, {"cast": False, "airplay": False})
            if "googlecast" in t:
                dev["cast"] = True
            if "airplay" in t:
                dev["airplay"] = True
    z = Zeroconf()
    b1, b2 = ServiceBrowser(z, "_googlecast._tcp.local.", L), ServiceBrowser(z, "_airplay._tcp.local.", L)
    __import__("time").sleep(secs)
    z.close()
    return found

def probe(ip, port, timeout=0.6) -> bool:
    s = socket.socket()
    s.settimeout(timeout)
    try:
        s.connect((ip, port))
        return True
    except OSError:
        return False
    finally:
        s.close()

def main():
    target = sys.argv[1] if len(sys.argv) > 1 else None
    print("Сканирую сеть (SSDP + mDNS)...\n")
    devs = {}
    for ip, v in ssdp_scan().items():
        devs.setdefault(ip, {}).update(v)
    for ip, v in mdns_scan().items():
        devs.setdefault(ip, {}).update(v)
    if target:
        devs.setdefault(target, {})
    ips = [target] if target else sorted(devs, key=lambda x: tuple(map(int, x.split("."))))
    if not ips:
        print("Ничего не найдено. ТВ и ПК в одной сети? Включён ли ТВ?")
        return
    for ip in ips:
        caps = []
        if devs.get(ip, {}).get("dlna"):
            caps.append("DLNA")
        if devs.get(ip, {}).get("cast"):
            caps.append("Chromecast built-in")
        if devs.get(ip, {}).get("airplay"):
            caps.append("AirPlay")
        open_ports = [f"{p} {d}" for p, d in PORTS.items() if probe(ip, p)]
        if open_ports:
            caps += [d for p, d in PORTS.items() if probe(ip, p)] if not caps else []
        srv = devs.get(ip, {}).get("server", "")
        print(f"  {ip:16} {('; '.join(caps)) or 'портов протоколов нет — вероятно обычный ТВ/устройство'}"
              + (f"   [{srv}]" if srv else ""))
        print(f"  {'':16} -> этот ТВ смотрит трансляцию через браузер: http://<IP компьютера>:9867/tv?t=...")
    print("\nMiracast на этом ПК:")
    try:
        out = subprocess.run(["netsh", "wlan", "show", "drivers"], capture_output=True, text=True, timeout=10).stdout.lower()
        ok = "да" if ("беспроводного дисплея" in out and "да" in out.split("беспроводного дисплея")[1][:12]) else \
             ("yes" if "wireless display supported: yes" in out else "нет")
        print(f"  поддержка Wi-Fi Direct дисплея: {ok}. Устройства: нажмите Win+K.")
    except Exception:
        print("  проверить не удалось (netsh wlan show drivers)")

if __name__ == "__main__":
    main()