"""Параметри підключення: порт API, SSL, підказки до помилок і запуск WinBox (порт 8291).

Сама програма говорить з роутером через API (8728, або 8729 із SSL). Порт 8291 — це WinBox, його
протокол закритий, тому для нього програма запускає окремий winbox.exe."""
import os
import ssl

API_PORT, API_SSL_PORT, WINBOX_PORT, SSH_PORT = 8728, 8729, 8291, 22


def parse_port(text, default=API_PORT):
    """Порт із поля вводу: число 1..65535 або None, якщо введено нісенітницю. Порожнє поле = default."""
    text = str(text or "").strip()
    if not text:
        return default
    if not text.isdigit():
        return None
    port = int(text)
    return port if 1 <= port <= 65535 else None


def port_problem(port):
    """Пояснення, якщо порт точно не підходить для API; інакше ''."""
    if port == WINBOX_PORT:
        return ("Порт 8291 — це WinBox, а програма працює через API (8728, або 8729 із SSL). "
                "Для WinBox натисніть кнопку «WinBox» угорі. Щоб підключити програму: на роутері "
                "IP → Services → ввімкніть api і вкажіть порт 8728.")
    if port == SSH_PORT:
        return "Порт 22 — це SSH. Для підключення програми потрібен порт API (8728, або 8729 із SSL)."
    return ""


def connection_hint(error, port):
    """Зрозуміле пояснення поширених помилок підключення (або '' — тоді показуємо оригінал)."""
    text = str(error).lower()
    if "10061" in text or "refused" in text or "відмов" in text:
        return (f"Роутер відхилив з'єднання на порту {port}: сервіс API вимкнений або порт інший. "
                f"На роутері: IP → Services → api (8728) або api-ssl (8729) має бути увімкнений.")
    if "10060" in text or "timed out" in text or "timeout" in text:
        return "Роутер не відповідає: перевірте IP-адресу, кабель і чи не блокує доступ файрвол роутера."
    if "invalid user" in text or "cannot log in" in text:
        return "Невірний логін або пароль."
    if "ssl" in text or "certificate" in text or "handshake" in text:
        return "Помилка SSL: перевірте, що на роутері ввімкнено api-ssl (порт 8729), або зніміть галочку SSL."
    return ""


def make_ssl_context():
    """SSL для api-ssl: самопідписаний сертифікат роутера не перевіряємо (як у WinBox), анонімний DH теж дозволено."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        ctx.set_ciphers("ALL:@SECLEVEL=0")
    except ssl.SSLError:
        pass
    return ctx


def winbox_candidates(env=None, home=None):
    """Типові місця, де лежить WinBox на Windows."""
    env = os.environ if env is None else env
    home = home or os.path.expanduser("~")
    names = ("winbox64.exe", "winbox.exe", "WinBox.exe")
    folders = [env.get("ProgramFiles", ""), env.get("ProgramFiles(x86)", ""), env.get("LOCALAPPDATA", ""),
               os.path.join(env.get("LOCALAPPDATA", ""), "Programs", "WinBox"),
               os.path.join(home, "Desktop"), os.path.join(home, "Downloads"),
               os.path.join(env.get("ProgramFiles", ""), "WinBox"), os.path.join(env.get("ProgramFiles", ""), "Mikrotik")]
    return [os.path.join(f, n) for f in folders if f for n in names]


def find_winbox(saved="", exists=os.path.isfile, env=None, home=None):
    """Шлях до WinBox: збережений, потім типові місця; None, якщо не знайдено."""
    if saved and exists(saved):
        return saved
    for path in winbox_candidates(env, home):
        if exists(path):
            return path
    return None


def winbox_command(exe, host, username=""):
    """Команда запуску WinBox. Пароль у командний рядок не передаємо — його вводять у вікні WinBox."""
    cmd = [exe, str(host).strip()]
    if str(username).strip():
        cmd.append(str(username).strip())
    return cmd
