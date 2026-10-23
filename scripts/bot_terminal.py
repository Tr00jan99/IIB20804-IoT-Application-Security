import os
import sys
import time
import subprocess

# Force UTF-8 stdout encoding with safe replacement
try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

os.system("") # Enable ANSI support in Windows console

# Color palette
C_RESET = "\033[0m"
C_BOLD = "\033[1m"
C_GREEN = "\033[92m"
C_CYAN = "\033[96m"
C_YELLOW = "\033[93m"
C_RED = "\033[91m"
C_MAGENTA = "\033[95m"
C_GRAY = "\033[90m"

# Project root path (one level above scripts/)
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

def type_text(text, delay=0.015, end="\n", color=None):
    if color:
        sys.stdout.write(color)
    for ch in text:
        sys.stdout.write(ch)
        sys.stdout.flush()
        time.sleep(delay)
    if color:
        sys.stdout.write(C_RESET)
    sys.stdout.write(end)
    sys.stdout.flush()

def bot_say(msg, delay=0.012):
    sys.stdout.write(f"{C_CYAN}{C_BOLD}[BOT]{C_RESET} ")
    type_text(msg, delay=delay, color=C_BOLD)

def bot_section(title):
    print("\n" + C_CYAN + "="*75 + C_RESET)
    print(f" {C_BOLD}{C_GREEN}>> {title}{C_RESET}")
    print(C_CYAN + "="*75 + C_RESET + "\n")
    time.sleep(0.3)

def bot_info(msg):
    print(f"{C_CYAN}[* INFO]{C_RESET} {msg}")

def bot_success(msg):
    print(f"{C_GREEN}{C_BOLD}[+ SUCCESS]{C_RESET} {msg}")

def bot_warn(msg):
    print(f"{C_YELLOW}{C_BOLD}[! WARNING]{C_RESET} {msg}")

def bot_error(msg):
    print(f"{C_RED}{C_BOLD}[- ERROR]{C_RESET} {msg}")

def bot_run(cmd, cwd=None, delay=0.018, show_output=True, timeout=120):
    """
    Simulates auto-typing a command live in the terminal,
    then executes the real command and streams actual stdout/stderr.
    """
    sys.stdout.write(f"{C_MAGENTA}{C_BOLD}bot@iot-sec{C_RESET}:{C_CYAN}~$ {C_RESET}")
    sys.stdout.flush()
    time.sleep(0.15)
    
    # Auto-typing animation for the command
    for char in cmd:
        sys.stdout.write(f"{C_BOLD}{C_YELLOW}{char}{C_RESET}")
        sys.stdout.flush()
        time.sleep(delay)
    print() # Enter key press simulation
    time.sleep(0.2)

    target_cwd = cwd if cwd else PROJECT_ROOT

    # Real execution under the hood
    try:
        proc = subprocess.Popen(
            cmd,
            shell=True,
            cwd=target_cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            universal_newlines=True,
            errors="replace"
        )
        
        output_lines = []
        if show_output:
            for line in iter(proc.stdout.readline, ''):
                sys.stdout.write(f"{C_GRAY}|{C_RESET} {line}")
                sys.stdout.flush()
                output_lines.append(line)
        
        proc.wait(timeout=timeout)
        returncode = proc.returncode
        return returncode, "".join(output_lines)
    except subprocess.TimeoutExpired:
        proc.kill()
        bot_error(f"Command timed out after {timeout}s: {cmd}")
        return -1, "TIMEOUT"
    except Exception as e:
        bot_error(f"Execution failed: {e}")
        return -1, str(e)
