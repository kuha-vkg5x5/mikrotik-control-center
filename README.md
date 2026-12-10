# MikroTik Control Center

Програма з графічним інтерфейсом (customtkinter) для керування роутером MikroTik:
моніторинг CPU/трафіку, список пристроїв, firewall, VPN, черги, бекапи, заливка шаблонів `.rsc.j2`.

## Запуск

```powershell
py -m pip install -r requirements.txt
py app_gui.py
```

## Збірка .exe

```powershell
py -m PyInstaller micro.spec
```

Готовий файл з'явиться в папці `dist/` (її не зберігаємо в Git).

## Структура

- `app_gui.py` — вікно програми
- `core_mikrotik.py` — робота з роутером (API + SSH)
- `auth_lock.py` — вхід за паролем
- `templates/` — шаблони конфігурації
