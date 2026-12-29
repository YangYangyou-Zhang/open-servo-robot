# First boot uses a software bus. Check the wiring before choosing hardware.
SIMULATE = True
UART_PORT = 1
UART_TX = 7  # ESP32-C3 bench wiring only. Do not use flash pins on classic ESP32.
UART_RX = 8
BAUDRATE = 115200
SYNC_IDS = ()  # only on a private bus, with ALL position servos listed
STA_SSID = ''
STA_PASSWORD = ''
AP_SSID = 'OpenServo'
AP_PASSWORD = '12345678'  # Public demo password. Set to '' to generate or reuse .ap-key.
CAPTIVE_PORTAL = True  # Redirect AP DNS and unknown HTTP paths to the control page.
HTTP_PORT = 80
MAX_FILE_BYTES = 262144
