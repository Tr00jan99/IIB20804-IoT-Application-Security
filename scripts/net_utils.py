"""
net_utils.py - Dynamic Network & IP Detection Utility for IoT Security Suite
Automatically discovers active LAN / Wi-Fi IP addresses on any device or network.
"""
import socket
import sys

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

def get_device_ip():
    """
    Dynamically identifies the active outbound network IP address of this machine.
    Works seamlessly on any Wi-Fi, Ethernet, Hotspot, or Lab subnet without hardcoding.
    """
    # Method 1: Query routing table by probing external DNS (no actual packet sent)
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
            return ip
    except Exception:
        pass

    # Method 2: Inspect all IPs resolved for local hostname
    try:
        hostname = socket.gethostname()
        ips = socket.gethostbyname_ex(hostname)[2]
        for ip in ips:
            if not ip.startswith("127.") and not ip.startswith("169.254."):
                return ip
    except Exception:
        pass

    return "127.0.0.1"

def get_network_info():
    """Returns a dictionary of network endpoints resolved for this device."""
    ip = get_device_ip()
    return {
        "ip": ip,
        "broker": f"{ip}:1883",
        "mobius_url": f"http://{ip}:7579/Mobius",
        "is_localhost": (ip == "127.0.0.1")
    }

def print_network_banner(title="IoT Testbed Device"):
    info = get_network_info()
    ip = info["ip"]
    print("=" * 75)
    print(f"   >> {title.upper()}")
    print(f"   [+] Detected Device IP:     {ip}")
    print(f"   [+] Target MQTT Broker:     {ip}:1883")
    print(f"   [+] Target Mobius Platform: http://{ip}:7579/Mobius")
    if info["is_localhost"]:
        print("   [!] Notice: Device appears offline or using loopback.")
    else:
        print("   [+] Ready for peer devices & classmates to connect over local network!")
    print("=" * 75)
    print(flush=True)
    return ip

if __name__ == "__main__":
    print_network_banner("Network Diagnostics")
