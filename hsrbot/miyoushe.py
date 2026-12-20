# -*- coding: utf-8 -*-
"""米游社（国服）扫码登录与星穹铁道战绩读取。

这是非官方网页接口封装，不是米哈游开放平台：
- 登录只走米游社官方扫码流程，不接收、也不保存账号密码；
- 会话 Cookie 用 Windows DPAPI（当前用户）加密存到本机；
- 读取账号绑定的星铁角色与米游社「战绩 / 角色详情」数据；
- 接口可能随米哈游更新失效，届时需要重新适配。

参考协议：
- 扫码登录：UIGF-org/mihoyo-api-collect 的 qrcode_hoyolab.md；
- 战绩接口：米游社战绩页与社区公开实现（rpgcalc 数据同时由 miao-plugin 参考）。
"""
from __future__ import annotations

import ctypes
import hashlib
import http.cookiejar
import json
import os
import random
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Optional

from .config import ACCOUNT_SESSION_FILE, APP_VERSION

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
QR_CREATE_URL = "https://passport-api.miyoushe.com/account/ma-cn-passport/web/createQRLogin"
QR_QUERY_URL = "https://passport-api.miyoushe.com/account/ma-cn-passport/web/queryQRLoginStatus"
QR_APP_ID = "bll8iq97cem8"

ROLES_URL = "https://api-takumi.mihoyo.com/binding/api/getUserGameRolesByCookie"
AVATAR_INFO_URL = "https://api-takumi-record.mihoyo.com/game_record/app/hkrpg/api/avatar/info"
INDEX_URL = "https://api-takumi-record.mihoyo.com/game_record/app/hkrpg/api/index"
DEVICE_FP_URL = "https://public-data-api.mihoyo.com/device-fp/api/getFp"

CN_DS_SALT = "xV8v4Qu54lUKrEYFZkJhB8cuOh9Asafs"
# 对齐当前 gsuid_core / StarRailUID / miao-plugin 使用的国服客户端版本。
CN_APP_VERSION = "2.102.1"
CN_CLIENT_TYPE = "5"
CN_GAME_BIZ = "hkrpg_cn"
CN_APP_UA = (
    "Mozilla/5.0 (Linux; Android 13; PHK110 Build/SKQ1.221119.001; wv) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/126.0.6478.133 "
    f"Mobile Safari/537.36 miHoYoBBS/{CN_APP_VERSION}"
)


class MiyousheError(RuntimeError):
    """可读的米游社登录/读取错误。"""


def _compact_json(data: Any) -> str:
    """和浏览器/客户端的 JSON 字符串完全一致（用于 DS 的 b 字段）。"""
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _cn_ds(params: Optional[dict[str, Any]] = None, body: Any = None, body_text: Optional[str] = None) -> str:
    """生成国服 app 接口的 DS。仅发送到米哈游接口。"""
    t = int(time.time())
    r = random.randint(100001, 200000)
    if body_text is not None:
        b = body_text
    else:
        b = _compact_json(body) if body else ""
    q = "&".join(f"{key}={value}" for key, value in sorted((params or {}).items())) if params else ""
    raw = f"salt={CN_DS_SALT}&t={t}&r={r}&b={b}&q={q}"
    digest = hashlib.md5(raw.encode("utf-8")).hexdigest()
    return f"{t},{r},{digest}"


def _app_headers(
    device_id: str,
    params: Optional[dict[str, Any]] = None,
    cookies: Optional[dict[str, str]] = None,
    device_fp: Optional[str] = None,
) -> dict[str, str]:
    headers = {
        "User-Agent": CN_APP_UA,
        "Accept": "application/json, text/plain, */*",
        "x-rpc-app_version": CN_APP_VERSION,
        "x-rpc-client_type": CN_CLIENT_TYPE,
        "x-rpc-device_id": device_id,
        "X-Requested-With": "com.mihoyo.hyperion",
        "DS": _cn_ds(params),
        "Origin": "https://webstatic.mihoyo.com/",
        "Referer": "https://webstatic.mihoyo.com/",
    }
    if device_fp:
        headers["x-rpc-device_fp"] = device_fp
    if cookies:
        headers["Cookie"] = "; ".join(f"{name}={value}" for name, value in cookies.items())
    return headers


def _web_headers(device_id: str) -> dict[str, str]:
    return {
        "User-Agent": BROWSER_UA,
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "x-rpc-app_id": QR_APP_ID,
        "x-rpc-device_id": device_id,
        "Origin": "https://www.miyoushe.com",
        "Referer": "https://www.miyoushe.com/",
    }


def _parse_json(raw: bytes) -> dict[str, Any]:
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise MiyousheError("米游社接口返回了无法解析的数据。") from exc
    if not isinstance(data, dict):
        raise MiyousheError("米游社接口返回格式异常。")
    return data


def _extract_cookies(raw_headers: list[str]) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for line in raw_headers or []:
        pair = line.split(";", 1)[0]
        if "=" not in pair:
            continue
        name, value = pair.split("=", 1)
        name, value = name.strip(), value.strip().strip('"')
        if name and value:
            cookies[name] = value
    return cookies


def _merge_cookies(jar: http.cookiejar.CookieJar, extra: Optional[dict[str, str]] = None) -> dict[str, str]:
    cookies = {cookie.name: cookie.value for cookie in jar}
    for name, value in (extra or {}).items():
        if value and name not in cookies:
            cookies[name] = value
    return cookies


def _error_for_code(retcode: Any, message: str, context: str = "") -> str:
    code = str(retcode)
    if code in ("-100", "10001"):
        return f"米游社登录状态已失效（retcode {code}），请重新扫码登录。"
    if code in ("10035", "5003", "10041", "1034"):
        return (
            f"米游社触发了人机验证/风控挑战（retcode {code}）。"
            "请暂停几分钟、不要连续点刷新；可以在米游社 App 内打开一次该角色的「战绩/角色详情」完成验证，"
            "再回来点“刷新战绩”。当前会保留本地缓存；若仍失败可稍后“重新扫码”。"
        )
    if code == "10102":
        return (
            f"米游社返回数据不可见（retcode {code}）。"
            "请确认当前登录的米游社账号能在米游社里打开该角色的「我的角色」详情；"
            "若可以打开但仍失败，请把这条提示反馈给作者。"
        )
    if code == "-3001":
        return "米游社拒绝了请求头（可能客户端版本已更新），请稍后重试。"
    text = str(message or "").strip() or "未知错误"
    if context:
        return f"{context}失败：{text}（错误码 {code}）"
    return f"米游社：{text}（错误码 {code}）"


# ------------------------------------------------------------------ DPAPI 会话
class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.c_uint32),
        ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
    ]


def _dpapi(data: bytes, protect: bool) -> bytes:
    """用 Windows DPAPI 加密/解密当前用户的本地数据；不保存密钥。"""
    if os.name != "nt":
        raise MiyousheError("会话加密仅支持 Windows。")
    if not data:
        return b""
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_buf = ctypes.create_string_buffer(data, len(data))
    in_blob = _DataBlob(len(data), ctypes.cast(in_buf, ctypes.POINTER(ctypes.c_ubyte)))
    out_blob = _DataBlob()
    if protect:
        ok = crypt32.CryptProtectData(
            ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
        )
    else:
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)
        )
    if not ok:
        raise MiyousheError("Windows 加密存储不可用（DPAPI 调用失败）。")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


_SESSION_SAVE_LOCK = threading.Lock()


def save_session(cookies: dict[str, str], device_id: str, device_fp: Optional[str] = None) -> None:
    payload = {
        "version": 2,
        "saved_at": int(time.time()),
        "device_id": device_id,
        "cookies": cookies,
    }
    if device_fp:
        payload["device_fp"] = str(device_fp)
    encrypted = _dpapi(json.dumps(payload, ensure_ascii=False).encode("utf-8"), True)
    with _SESSION_SAVE_LOCK:
        tmp = ACCOUNT_SESSION_FILE.with_suffix(".dat.tmp")
        tmp.write_bytes(encrypted)
        tmp.replace(ACCOUNT_SESSION_FILE)


def load_session() -> Optional[dict[str, Any]]:
    try:
        if not ACCOUNT_SESSION_FILE.exists():
            return None
        data = json.loads(_dpapi(ACCOUNT_SESSION_FILE.read_bytes(), False).decode("utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("cookies"), dict):
            return None
        if not data["cookies"].get("ltoken_v2") and not data["cookies"].get("ltoken"):
            return None
        return data
    except Exception:
        return None


def clear_session() -> None:
    try:
        ACCOUNT_SESSION_FILE.unlink(missing_ok=True)
    except Exception:
        pass


# ------------------------------------------------------------------ 扫码登录
class QRLogin:
    """一次米游社网页扫码会话；使用同一个 CookieJar 保证扫码上下文一致。"""

    def __init__(self, device_id: Optional[str] = None) -> None:
        self.device_id = device_id or str(uuid.uuid4())
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.ticket = ""
        self.url = ""
        self.expire_at = 0

    def _post(self, url: str, payload: dict[str, Any], timeout: float = 15.0) -> tuple[dict[str, Any], list[str]]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url, data=body, headers=_web_headers(self.device_id), method="POST"
        )
        try:
            with self.opener.open(request, timeout=timeout) as response:
                raw = response.read()
                set_cookie = response.headers.get_all("Set-Cookie") or []
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            raise MiyousheError(f"米游社扫码接口 HTTP {exc.code}。") from exc
        except Exception as exc:
            raise MiyousheError("无法连接米游社扫码服务，请检查网络后重试。") from exc
        return _parse_json(raw), list(set_cookie)

    def create(self) -> dict[str, Any]:
        data, _ = self._post(QR_CREATE_URL, {})
        if data.get("retcode") != 0:
            raise MiyousheError(_error_for_code(data.get("retcode"), data.get("message", ""), "创建二维码"))
        payload = data.get("data") or {}
        self.url = str(payload.get("url") or "")
        self.ticket = str(payload.get("ticket") or "")
        if not self.url or not self.ticket:
            raise MiyousheError("米游社没有返回有效的登录二维码。")
        expire = urllib.parse.parse_qs(urllib.parse.urlparse(self.url).query).get("expire", [""])[0]
        try:
            self.expire_at = int(expire)
        except ValueError:
            self.expire_at = 0
        return {"url": self.url, "ticket": self.ticket, "expire_at": self.expire_at}

    def poll(self) -> dict[str, Any]:
        if not self.ticket:
            raise MiyousheError("二维码尚未创建。")
        data, set_cookie = self._post(QR_QUERY_URL, {"ticket": self.ticket})
        if data.get("retcode") == -3501:
            raise MiyousheError("二维码已失效，请重新生成。")
        if data.get("retcode") == -3505:
            raise MiyousheError("已取消扫码登录，请重新生成二维码。")
        if data.get("retcode") != 0:
            raise MiyousheError(_error_for_code(data.get("retcode"), data.get("message", ""), "查询扫码状态"))
        status_data = data.get("data") or {}
        status = str(status_data.get("status") or "")
        if status != "Confirmed":
            return {"status": status}
        # 官方网页扫码成功后在本响应下发登录 Cookie。
        from_headers = _extract_cookies(set_cookie)
        cookies = _merge_cookies(self.jar, from_headers)
        user_info = status_data.get("user_info") or {}
        # 个别情况下只有 user_info；补齐 v2 的账号 ID 以便查询战绩。
        if isinstance(user_info, dict):
            aid = str(user_info.get("aid") or "")
            mid = str(user_info.get("mid") or "")
            if aid:
                cookies.setdefault("ltuid_v2", aid)
                cookies.setdefault("account_id_v2", aid)
            if mid:
                cookies.setdefault("ltmid_v2", mid)
                cookies.setdefault("account_mid_v2", mid)
        if not cookies.get("ltoken_v2") and not cookies.get("ltoken"):
            raise MiyousheError("米游社已确认登录，但没有返回登录会话，请重新扫码。")
        return {"status": "Confirmed", "cookies": cookies, "user_info": user_info}


def cookie_summary(cookies: dict[str, str]) -> str:
    """调试/界面用：不泄露任何 token。"""
    names = sorted(name for name in cookies if name.startswith(("lt", "cookie_token", "account_")))
    return "、".join(names[:8]) if names else "无"


# ------------------------------------------------------------------ 角色 / 战绩
def _get_json(url: str, headers: dict[str, str], timeout: float = 15.0) -> dict[str, Any]:
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            data = _parse_json(raw)
        except Exception:
            raise MiyousheError(f"米游社接口 HTTP {exc.code}。") from exc
    except Exception as exc:
        raise MiyousheError("无法连接米游社战绩服务，请检查网络后重试。") from exc
    return _parse_json(raw)


def _get_device_fp(session: dict[str, Any]) -> str:
    """获取并持久化 x-rpc-device_fp。

    与当前 gsuid_core / StarRailUID 的 Android getFp 负载对齐：使用与
    miHoYoBBS User-Agent 一致的 PHK110 设备档案、随机 seed、bbs_device_id，
    避免旧版 iOS ext_fields 与 Android UA 不一致导致的风控挑战。
    拿到指纹后随会话一起用 DPAPI 保存，后续启动复用同一设备档案。
    """
    fp = str(session.get("device_fp") or "")
    if fp:
        return fp
    cookies = session.get("cookies") or {}
    account_device_id = str(session.get("device_id") or uuid.uuid4())
    seed_id = str(uuid.uuid4())
    seed_time = str(int(time.time() * 1000))
    now_ms = int(time.time() * 1000)
    def rand_id(length: int = 64) -> str:
        return "".join(random.choices("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ", k=length))
    model, brand, device_type, board = "PHK110", "OnePlus", "taro", "OP5913L1"
    rom_capacity = random.randint(400000, 600000)
    ram_remain = random.randint(150000, 300000)
    oaid = hashlib.md5(("oaid:" + account_device_id).encode()).hexdigest()[:16]
    ext_fields = {
        "proxyStatus": 0, "isRoot": 0, "romCapacity": "512", "deviceName": model,
        "productName": model, "romRemain": "491", "hostname": "dg02-pool06-kvm82",
        "screenSize": "1264x2640", "isTablet": 0, "aaid": rand_id(), "model": model,
        "brand": brand, "hardware": "qcom", "deviceType": device_type, "devId": "REL",
        "serialNumber": "unknown", "sdCapacity": rom_capacity, "buildTime": "1717740969000",
        "buildUser": "root", "simState": 5, "ramRemain": str(ram_remain),
        "appUpdateTimeDiff": now_ms,
        "deviceInfo": "OnePlus/PHK110/OP5913L1:14/SKQ1.221119.001/T.1328291_b9_41:user/release-keys",
        "vaid": rand_id(), "buildType": "user", "sdkVersion": "34",
        "ui_mode": "UI_MODE_TYPE_NORMAL", "isMockLocation": 0, "cpuType": "arm64-v8a",
        "isAirMode": 0, "ringMode": 1, "chargeStatus": 1, "manufacturer": brand,
        "emulatorStatus": 0, "appMemory": "512", "osVersion": "14", "vendor": "中国联通",
        "accelerometer": "-1.3004991x6.38764x7.19103", "sdRemain": ram_remain,
        "buildTags": "release-keys", "packageName": "com.mihoyo.hyperion", "networkType": "WiFi",
        "oaid": oaid, "debugStatus": 0, "ramCapacity": str(rom_capacity),
        "magnetometer": "27.1084x-48.5804x-24.8758", "display": f"{model}_14.0.0.810(CN01)",
        "appInstallTimeDiff": str(now_ms), "packageVersion": CN_APP_VERSION,
        "gyroscope": "-0.02543317x0.005725792x0.003195791", "batteryStatus": 50,
        "hasKeyboard": 0, "board": board,
    }
    body = {
        "device_id": "".join(random.choices("0123456789abcdef", k=16)),
        "seed_id": seed_id,
        "platform": "2",
        "seed_time": seed_time,
        "ext_fields": _compact_json(ext_fields),
        "app_name": "bbs_cn",
        "bbs_device_id": account_device_id,
        "device_fp": "".join(random.choices("0123456789abcdef", k=13)),
    }
    body_text = _compact_json(body)
    headers = _app_headers(account_device_id, None, cookies)
    headers["Content-Type"] = "application/json"
    headers["DS"] = _cn_ds(None, body_text=body_text)
    request = urllib.request.Request(
        DEVICE_FP_URL, data=body_text.encode("utf-8"), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raise MiyousheError(f"米游社设备校验接口 HTTP {exc.code}。") from exc
    except Exception as exc:
        raise MiyousheError("无法连接米游社设备校验服务，请检查网络后重试。") from exc
    data = _parse_json(raw)
    if data.get("retcode") != 0:
        raise MiyousheError(_error_for_code(data.get("retcode"), data.get("message", ""), "获取设备指纹"))
    payload = data.get("data") or {}
    fp = str(payload.get("device_fp") or "")
    if str(payload.get("code")) != "200" or not fp:
        raise MiyousheError(f"米游社设备指纹获取失败：{payload.get('msg') or '未知原因'}")
    session["device_fp"] = fp
    try:
        save_session(cookies, account_device_id, device_fp=fp)
    except Exception:
        pass
    return fp


def get_roles(session: dict[str, Any]) -> list[dict[str, Any]]:
    cookies = session.get("cookies") or {}
    device_id = str(session.get("device_id") or uuid.uuid4())
    params = {"game_biz": CN_GAME_BIZ}
    url = ROLES_URL + "?" + urllib.parse.urlencode(params)
    data = _get_json(url, _app_headers(device_id, params, cookies, _get_device_fp(session)))
    if data.get("retcode") != 0:
        raise MiyousheError(_error_for_code(data.get("retcode"), data.get("message", ""), "读取绑定角色"))
    payload = data.get("data") or {}
    roles: list[dict[str, Any]] = []
    for item in payload.get("list") or []:
        if not isinstance(item, dict):
            continue
        biz = str(item.get("game_biz") or "")
        if biz and "hkrpg" not in biz:
            continue
        uid = str(item.get("game_uid") or item.get("uid") or "").strip()
        region = str(item.get("region") or "").strip()
        if not uid or not region:
            continue
        roles.append({
            "uid": uid,
            "region": region,
            "region_name": str(item.get("region_name") or region),
            "nickname": str(item.get("nickname") or "未知昵称"),
            "level": int(item.get("level") or 0),
            "is_chosen": bool(item.get("is_chosen")),
        })
    if not roles:
        raise MiyousheError("这个米游社账号还没有绑定崩坏：星穹铁道角色。请先在米游社绑定游戏角色。")
    roles.sort(key=lambda role: (not role["is_chosen"], role["uid"]))
    return roles


def fetch_avatar_info(session: dict[str, Any], uid: str, region: str) -> dict[str, Any]:
    """读取米游社战绩角色详情；返回 data（包含 avatar_list）。

    这是账号所有者在米游社中可见的角色数据。没有把它伪装成官方 OpenAPI。
    """
    uid = str(uid or "").strip()
    if not uid or not region:
        raise MiyousheError("缺少角色 UID 或区服。")
    cookies = session.get("cookies") or {}
    device_id = str(session.get("device_id") or uuid.uuid4())
    params = {"role_id": uid, "server": region, "need_wiki": "true"}
    url = AVATAR_INFO_URL + "?" + urllib.parse.urlencode(params)
    data = _get_json(url, _app_headers(device_id, params, cookies, _get_device_fp(session)))
    if data.get("retcode") != 0:
        raise MiyousheError(_error_for_code(data.get("retcode"), data.get("message", ""), "读取战绩角色"))
    payload = data.get("data")
    if not isinstance(payload, dict):
        raise MiyousheError("米游社没有返回角色战绩数据，可能需要先公开战绩。")
    if not isinstance(payload.get("avatar_list"), list):
        raise MiyousheError("米游社角色战绩格式异常（缺少 avatar_list）。")
    return payload



def fetch_index_stats(session: dict[str, Any], uid: str, region: str) -> dict[str, int]:
    """Read the battle-chronicle overview stats (active days / avatars / chests / achievements)."""
    uid = str(uid or "").strip()
    if not uid or not region:
        raise MiyousheError("缺少角色 UID 或区服。")
    cookies = session.get("cookies") or {}
    device_id = str(session.get("device_id") or uuid.uuid4())
    params = {"role_id": uid, "server": region}
    url = INDEX_URL + "?" + urllib.parse.urlencode(params)
    data = _get_json(url, _app_headers(device_id, params, cookies, _get_device_fp(session)))
    if data.get("retcode") != 0:
        raise MiyousheError(_error_for_code(data.get("retcode"), data.get("message", ""), "读取战绩概览"))
    payload = data.get("data")
    if not isinstance(payload, dict):
        raise MiyousheError("米游社没有返回战绩概览数据。")
    stats = payload.get("stats") if isinstance(payload.get("stats"), dict) else {}
    def _int(key):
        try: return int(stats.get(key) or 0)
        except Exception: return 0
    def _first(*keys):
        for key in keys:
            try:
                value = stats.get(key)
                if value is not None:
                    return int(value)
            except Exception:
                pass
        return 0
    # Star Rail battle chronicle uses active_days / avatar_num / chest_num / achievement_num.
    return {"active_days": _first("active_days", "active_day_number"),
            "unlocked_characters": _first("avatar_num", "avatar_number"),
            "loot_opened": _first("chest_num", "chest_number"),
            "achievements": _first("achievement_num", "achievement_number")}

def display_code() -> str:
    return f"{APP_VERSION} / cn-hkrpg"


__all__ = [
    "MiyousheError",
    "QRLogin",
    "clear_session",
    "display_code",
    "fetch_avatar_info",
    "fetch_index_stats",
    "get_roles",
    "load_session",
    "save_session",
]
