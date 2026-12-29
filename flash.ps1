# ==============================================================================
# ESP32 AUTO-DETECT, RESET & DEPLOY SCRIPT (ENGLISH)
# Project: Campus Facilities IoT Hazardous Carbon Monoxide (CO) Monitoring System
# Target: Standard ESP32 DevKit V1 (ESP-WROOM-32)
# ==============================================================================

Write-Host "==================================================================" -ForegroundColor Cyan
Write-Host "       ESP32 DEVKIT V1 - SMART AUTO-DETECT & DEPLOY TOOL          " -ForegroundColor Cyan
Write-Host "==================================================================" -ForegroundColor Cyan

# Step 0: Ensure COM port is released by any running server or background monitor
Get-Process python -ErrorAction SilentlyContinue | Where-Object { 
    $_.MainWindowTitle -match 'server' -or $_.ProcessName -eq 'python' 
} | ForEach-Object {
    try {
        $cmd = (Get-CimInstance Win32_Process -Filter "ProcessId = $($_.Id)").CommandLine
        if ($cmd -match 'server\.py') {
            Write-Host "[INFO] Releasing COM port from background server.py (PID $($_.Id))..." -ForegroundColor DarkYellow
            Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
        }
    } catch {}
}

# Step 1: Detect COM Port (Filtering out Bluetooth phantom ports)
Write-Host "`n[STEP 1] Scanning for ESP32 USB Connection..." -ForegroundColor Yellow
Write-Host "         (Connect your ESP32 with a USB Data Cable)" -ForegroundColor DarkGray

$comPort = $null
$spinner = @('|', '/', '-', '\')
$counter = 0

while (-not $comPort) {
    # Method 1: Look for physical USB serial devices via PnP
    $usbSerial = Get-CimInstance Win32_PnPEntity -ErrorAction SilentlyContinue | Where-Object { 
        ($_.PNPClass -eq 'Ports' -or $_.Service -match 'usbser|silabser|ch341') -and 
        $_.Caption -match 'COM\d+' -and 
        $_.Caption -notmatch 'Bluetooth' 
    }

    if ($usbSerial) {
        if ($usbSerial.Caption -match '(COM\d+)') {
            $comPort = $matches[1]
            break
        }
    }

    # Method 2: Fallback to SerialPort class if no PnP match
    $ports = [System.IO.Ports.SerialPort]::GetPortNames() | Where-Object { $_ -notmatch 'COM[4-8]' -or $ports.Count -eq 1 }
    if ($ports.Count -gt 0 -and -not $comPort) {
        $comPort = $ports[0]
        break
    }

    $char = $spinner[$counter % 4]
    Write-Host "`rWaiting for ESP32 device $char " -NoNewline -ForegroundColor DarkYellow
    $counter++
    Start-Sleep -Milliseconds 500
}

Write-Host "`r[SUCCESS] ESP32 detected on port: $comPort!           " -ForegroundColor Green

# Step 2: Interactive Menu (Reset or Continue)
Write-Host "`n------------------------------------------------------------------" -ForegroundColor DarkCyan
Write-Host "SELECT DEPLOYMENT MODE FOR THIS BOARD:" -ForegroundColor White
Write-Host "  [1] First-Time Clean Setup : Erase Flash, Full Reset & Upload (Recommended for 1st time)" -ForegroundColor Yellow
Write-Host "  [2] Continue / Quick Flash : Direct Firmware Upload & Run (Default)" -ForegroundColor Green
Write-Host "  [3] Hardware Reset Only    : Reboot ESP32 without re-uploading" -ForegroundColor Magenta
Write-Host "  [4] Serial Monitor Only    : Launch Live Terminal (115200 Baud)" -ForegroundColor Cyan
Write-Host "------------------------------------------------------------------" -ForegroundColor DarkCyan

$choice = Read-Host "Enter option [1, 2, 3, or 4] (Press Enter for Default [2])"
if ([string]::IsNullOrWhiteSpace($choice)) {
    $choice = "2"
}

# Function for Hardware Reset via DTR/RTS pin toggling
function Hardware-Reset-ESP32($portName) {
    try {
        $sp = New-Object System.IO.Ports.SerialPort $portName, 115200
        $sp.Open()
        $sp.DtrEnable = $false
        $sp.RtsEnable = $true
        Start-Sleep -Milliseconds 150
        $sp.RtsEnable = $false
        $sp.Close()
        Write-Host "[STATUS] Hardware chip reboot signal sent successfully." -ForegroundColor Green
    } catch {
        Write-Host "[WARN] Unable to toggle RTS pin directly, proceeding..." -ForegroundColor DarkGray
    }
}

# Step 3: Execute Action
switch ($choice) {
    "1" {
        Write-Host "`n[ACTION] Performing First-Time Clean Reset & Full Flash Erase..." -ForegroundColor Yellow
        python -m esptool --port $comPort --baud 921600 erase_flash

        if ($LASTEXITCODE -eq 0) {
            Write-Host "[SUCCESS] Flash wiped clean. Now compiling and uploading fresh firmware..." -ForegroundColor Green
            python -m platformio run --target upload --upload-port $comPort
            if ($LASTEXITCODE -eq 0) {
                Write-Host "`n[SUCCESS] Firmware uploaded successfully!" -ForegroundColor Green
                Write-Host "[STATUS] Launching Serial Monitor (Press Ctrl+C to exit)...`n" -ForegroundColor Cyan
                python -m platformio device monitor --port $comPort --baud 115200
            }
        } else {
            Write-Host "[ERROR] Flash erase failed. Check cable connection." -ForegroundColor Red
        }
    }

    "2" {
        Write-Host "`n[ACTION] Compiling and uploading firmware directly to $comPort..." -ForegroundColor Yellow
        python -m platformio run --target upload --upload-port $comPort

        if ($LASTEXITCODE -eq 0) {
            Write-Host "`n[SUCCESS] Upload complete!" -ForegroundColor Green
            Write-Host "[STATUS] Launching Serial Monitor (Press Ctrl+C to exit)...`n" -ForegroundColor Cyan
            python -m platformio device monitor --port $comPort --baud 115200
        } else {
            Write-Host "[ERROR] Upload failed. Please hold the BOOT button on the board during upload if necessary." -ForegroundColor Red
        }
    }

    "3" {
        Write-Host "`n[ACTION] Sending hardware reset pulse to $comPort..." -ForegroundColor Yellow
        Hardware-Reset-ESP32 $comPort
        Write-Host "[STATUS] Launching Serial Monitor to inspect boot logs...`n" -ForegroundColor Cyan
        python -m platformio device monitor --port $comPort --baud 115200
    }

    "4" {
        Write-Host "`n[ACTION] Opening Serial Monitor on $comPort (115200 Baud)...`n" -ForegroundColor Cyan
        python -m platformio device monitor --port $comPort --baud 115200
    }

    Default {
        Write-Host "[INVALID] Invalid option selected. Exiting." -ForegroundColor Red
    }
}
