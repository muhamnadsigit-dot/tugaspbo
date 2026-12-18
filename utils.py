from datetime import datetime
import config
try:
    from zoneinfo import ZoneInfo
    _TZ = ZoneInfo(config.TIMEZONE)
except Exception:  # tzdata tidak ada -> pakai waktu sistem
    _TZ = None


def now():
    return datetime.now(_TZ) if _TZ else datetime.now()


def today_str():
    return now().strftime("%Y-%m-%d")


def now_str():
    return now().strftime("%Y-%m-%d %H:%M:%S")
