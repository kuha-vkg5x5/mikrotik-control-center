"""Визначення типу пристрою за ім'ям (hostname), виробником і MAC-адресою.

Це евристика: результат може бути помилковим, тому в ньому є поле confidence.
"""
import re

from oui import is_private_mac, lookup_vendor

# ключ типу -> (назва, короткий код для малюнка)
TYPES = {
    "network": ("Мережеве обладнання", "NET"),
    "phone": ("Телефон / планшет", "TEL"),
    "computer": ("Комп'ютер / ноутбук", "PC"),
    "tv": ("Телевізор / медіа", "TV"),
    "printer": ("Принтер", "PRN"),
    "camera": ("Камера", "CAM"),
    "iot": ("Розумний пристрій (IoT)", "IoT"),
    "console": ("Ігрова консоль", "GAME"),
    "sbc": ("Мікрокомп'ютер", "SBC"),
    "vm": ("Віртуальна машина", "VM"),
    "unknown": ("Невідомий пристрій", "?"),
}

# Слова на кшталт tv, pc, cam шукаємо лише як окремі частини імені (між -, _, пробілом).
def _word(*words):
    return r"(?:^|[-_ .])(?:" + "|".join(words) + r")(?:$|[-_ .\d])"


HOSTNAME_RULES = [
    ("sbc", [r"raspberry", r"orangepi", r"banana ?pi"]),
    ("console", [r"playstation", r"\bps[345]\b", r"xbox", r"nintendo", r"steamdeck"]),
    ("printer", [r"printer", r"laserjet", r"officejet", r"deskjet", r"\bnpi[0-9a-f]{4,}", _word("epson", "canon", "brother")]),
    ("camera", [r"ipcam", _word("cam", "camera", "hikvision", "dahua", "reolink")]),
    ("iot", [r"\besp[-_]?(?:32|8266)?\b", r"tasmota", r"shelly", r"sonoff", r"tuya", r"\balexa\b",
             r"\becho\b", r"echo[-_]?(?:dot|show)", r"homepod", r"\bnest\b", r"smartplug", r"smart[-_ ]?plug", r"yeelight", r"\bbulb\b"]),
    ("tv", [_word("tv"), r"smarttv", r"bravia", r"webos", r"roku", r"chromecast", r"appletv", r"apple-tv",
            r"firetv", r"fire-tv", r"androidtv", r"tizen"]),
    ("phone", [r"iphone", r"ipad", r"android", r"galaxy", r"pixel", r"redmi", r"xiaomi", r"poco", r"oneplus",
               r"realme", r"oppo", r"\bsm-[a-z]\d", r"huawei", r"honor"]),
    ("computer", [r"macbook", r"imac", r"mac-?mini", r"\bmbp\b", r"thinkpad", r"laptop", r"desktop", r"surface",
                  r"ubuntu", r"debian", r"fedora", r"-pc\b", _word("pc"), _word("win", "windows")]),
]

# Виробник (підрядок у нижньому регістрі) -> тип. «Сильні» типи важать більше за ім'я пристрою.
STRONG_VENDORS = [
    ("sbc", ["raspberry"]),
    ("vm", ["vmware", "parallels", "xensource", "virtualbox", "qemu", "red hat"]),
    ("network", ["mikrotik", "ubiquiti", "tp-link", "tplink", "zyxel", "d-link", "netgear", "cisco", "juniper",
                 "aruba", "tenda", "keenetic", "tp link", "mercusys", "ruckus", "engenius"]),
    ("printer", ["canon", "epson", "brother", "xerox", "ricoh", "kyocera", "lexmark", "konica", "oki data"]),
    ("camera", ["hikvision", "dahua", "reolink", "amcrest", "foscam", "axis comm", "uniview", "wyze"]),
    ("console", ["nintendo", "sony interactive"]),
    ("iot", ["espressif", "tuya", "allterco", "itead", "sonos", "signify", "philips lighting", "ecobee",
             "amazon", "bouffalo"]),
]
# Слабкі підказки за виробником (імовірні, але не певні).
WEAK_VENDORS = [
    ("phone", ["apple", "samsung", "xiaomi", "huawei", "oneplus", "oppo", "vivo", "realme", "motorola", "honor",
               "google"]),
    ("tv", ["lg electronics", "roku", "vizio", "hisense", "tcl", "sony", "philips"]),
    ("computer", ["intel", "dell", "lenovo", "asustek", "asus", "micro-star", "gigabyte", "acer", "hewlett",
                  "hp inc", "microsoft", "realtek", "liteon", "azurewave", "foxconn", "compal", "quanta"]),
]


def _match_hostname(hostname):
    name = (hostname or "").strip().lower()
    if not name or name.startswith("("):
        return None
    for dev_type, patterns in HOSTNAME_RULES:
        if any(re.search(p, name) for p in patterns):
            return dev_type
    return None


def _match_vendor(vendor, table):
    name = (vendor or "").lower()
    if not name:
        return None
    for dev_type, words in table:
        if any(w in name for w in words):
            return dev_type
    return None


def classify_device(hostname="", mac="", vendor=None, oui_table=None):
    """Повертає словник: type, label, short, vendor, private_mac, confidence, reason.

    vendor можна не передавати: тоді він шукається за MAC.
    confidence: 'high' (за іменем або надійним виробником), 'medium' (за виробником), 'low' (здогад).
    """
    private = is_private_mac(mac)
    if vendor is None:
        vendor = lookup_vendor(mac, oui_table)

    host_type = _match_hostname(hostname)
    strong = _match_vendor(vendor, STRONG_VENDORS)
    weak = _match_vendor(vendor, WEAK_VENDORS)

    if host_type:
        dev_type, confidence, reason = host_type, "high", "за іменем пристрою"
    elif strong:
        dev_type, confidence, reason = strong, "high", "за виробником"
    elif weak:
        dev_type, confidence, reason = weak, "medium", "імовірно, за виробником"
    elif private:
        dev_type, confidence, reason = "phone", "low", "приватний MAC (так роблять смартфони)"
    else:
        dev_type, confidence, reason = "unknown", "low", "недостатньо даних"

    label, short = TYPES[dev_type]
    return {
        "type": dev_type,
        "label": label,
        "short": short,
        "vendor": vendor or ("Приватний MAC" if private else "-"),
        "private_mac": private,
        "confidence": confidence,
        "reason": reason,
    }
