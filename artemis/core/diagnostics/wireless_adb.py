# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Automatic Android 11+ Wireless ADB discovery, QR pairing, and 1-tap connect.

Uses ADB's built-in OpenScreen mDNS stack (`adb mdns services`) so tablet/phone
users never have to type IP addresses or dynamic ports manually:
- QR Code pairing (`WIFI:T:ADB;S:<service>;P:<password>;;`): scan with another
  Android phone's Wireless Debugging QR scanner to pair AND connect automatically.
- 6-digit Auto-Pair: enter only the 6-digit Android pairing code; IP, pairing
  port, and connection port are discovered automatically via mDNS.
- 1-Tap Auto-Connect: discovers `_adb-tls-connect._tcp` services for already
  paired devices and connects automatically even after port changes.
"""

from __future__ import annotations

import asyncio
import ipaddress
import os
import re
import secrets
import string
import subprocess
import time
from typing import Any

from artemis.toolchain import toolchain
from artemis.utils.qr_svg import make_qr_svg
from third_party.mobile_use.utils.logger import get_logger

logger = get_logger(__name__)

_ALNUM = string.ascii_letters + string.digits
_MDNS_LINE_RE = re.compile(r"^(\S+)\s+(\S+)\s+(\S+)$")


def _adb_bin() -> str:
    return toolchain.resolve("adb") or "adb"


def _adb_env() -> dict[str, str]:
    env = os.environ.copy()
    # OpenScreen mDNS works in user-space without Avahi/systemd (ideal for Termux/proot)
    env.setdefault("ADB_MDNS_OPENSCREEN", "1")
    return env


def _parse_address(addr: str) -> tuple[str, int, bool] | None:
    """Parse `host:port` or `[ipv6]:port` into (host, port, is_ipv4)."""
    addr = addr.strip()
    if addr.startswith("["):
        end = addr.find("]")
        if end == -1 or end + 2 > len(addr) or addr[end + 1] != ":":
            return None
        host = addr[1:end]
        port_s = addr[end + 2 :]
    else:
        if ":" not in addr:
            return None
        host, port_s = addr.rsplit(":", 1)
    if not port_s.isdigit():
        return None
    port = int(port_s)
    if not (1 <= port <= 65535):
        return None
    is_ipv4 = False
    try:
        is_ipv4 = isinstance(ipaddress.ip_address(host), ipaddress.IPv4Address)
    except ValueError:
        is_ipv4 = False
    return host, port, is_ipv4


def discover_mdns_services_sync(adb_path: str | None = None) -> dict[str, Any]:
    """Query `adb mdns services` and categorize pairing vs. connect endpoints."""
    adb = adb_path or _adb_bin()
    env = _adb_env()

    try:
        subprocess.run(
            [adb, "start-server"],
            capture_output=True,
            text=True,
            timeout=6,
            env=env,
        )
        res = subprocess.run(
            [adb, "mdns", "services"],
            capture_output=True,
            text=True,
            timeout=6,
            env=env,
        )
        output = (res.stdout + "\n" + res.stderr).strip()
    except Exception as exc:
        return {
            "ok": False,
            "pairing": [],
            "connect": [],
            "raw": str(exc),
        }

    pairing: list[dict[str, Any]] = []
    connect: list[dict[str, Any]] = []

    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.lower().startswith("list of discovered"):
            continue
        m = _MDNS_LINE_RE.match(line)
        if not m:
            continue
        instance, svc_type, addr = m.groups()
        svc_clean = svc_type.rstrip(".").lower()
        parsed = _parse_address(addr)
        if not parsed:
            continue
        host, port, is_ipv4 = parsed
        entry = {
            "name": instance,
            "service_type": svc_clean,
            "host": host,
            "port": port,
            "address": f"{host}:{port}" if is_ipv4 else f"[{host}]:{port}",
            "is_ipv4": is_ipv4,
        }
        if "_adb-tls-pairing" in svc_clean:
            pairing.append(entry)
        elif "_adb-tls-connect" in svc_clean:
            connect.append(entry)

    # Prefer IPv4 addresses first
    pairing.sort(key=lambda x: (not x["is_ipv4"], x["host"], x["port"]))
    connect.sort(key=lambda x: (not x["is_ipv4"], x["host"], x["port"]))
    return {
        "ok": True,
        "pairing": pairing,
        "connect": connect,
        "raw": output,
    }


def _adb_pair_sync(adb: str, address: str, code: str) -> tuple[bool, str]:
    try:
        res = subprocess.run(
            [adb, "pair", address, code],
            capture_output=True,
            text=True,
            timeout=15,
            env=_adb_env(),
        )
        out = (res.stdout + "\n" + res.stderr).strip()
        low = out.lower()
        ok = (
            res.returncode == 0
            and ("successfully paired" in low or "paired to" in low)
            and "failed" not in low
        )
        return ok, out
    except Exception as exc:
        return False, str(exc)


def _adb_connect_sync(adb: str, address: str) -> tuple[bool, str]:
    try:
        res = subprocess.run(
            [adb, "connect", address],
            capture_output=True,
            text=True,
            timeout=8,
            env=_adb_env(),
        )
        out = (res.stdout + "\n" + res.stderr).strip()
        low = out.lower()
        ok = ("connected to" in low or "already connected" in low) and "failed" not in low
        return ok, out
    except Exception as exc:
        return False, str(exc)


async def discover_mdns_services() -> dict[str, Any]:
    return await asyncio.to_thread(discover_mdns_services_sync)


async def auto_connect_paired_devices(preferred_host: str | None = None) -> dict[str, Any]:
    """Discover `_adb-tls-connect._tcp` via mDNS and connect automatically."""
    adb = _adb_bin()
    mdns = await asyncio.to_thread(discover_mdns_services_sync, adb)
    candidates: list[dict[str, Any]] = mdns.get("connect", [])

    if preferred_host:
        candidates = sorted(
            candidates,
            key=lambda x: (x["host"] != preferred_host, not x["is_ipv4"]),
        )

    if not candidates:
        return {
            "success": False,
            "connected": [],
            "discovered": [],
            "message": (
                "Nenhum aparelho com Depuração por Wi-Fi detectado automaticamente na rede. "
                "Confirme se 'Depuração por Wi-Fi' está ligada no Android e na mesma rede Wi-Fi."
            ),
        }

    connected: list[str] = []
    errors: list[str] = []
    tried_hosts: set[str] = set()

    for svc in candidates:
        addr = svc["address"]
        # Avoid trying IPv6 duplicate when IPv4 already succeeded for same instance
        if not svc["is_ipv4"] and svc["name"] in tried_hosts:
            continue
        ok, out = await asyncio.to_thread(_adb_connect_sync, adb, addr)
        if ok:
            connected.append(addr)
            tried_hosts.add(svc["name"])
        else:
            errors.append(f"{addr}: {out}")

    if connected:
        return {
            "success": True,
            "connected": connected,
            "discovered": candidates,
            "message": f"Conectado automaticamente em {', '.join(connected)}!",
        }

    return {
        "success": False,
        "connected": [],
        "discovered": candidates,
        "message": (
            "Encontrei o aparelho na rede, mas ele ainda não está pareado ou recusou a conexão. "
            f"Detalhes: {'; '.join(errors[:2])}"
        ),
    }


async def auto_pair_with_code(pairing_code: str) -> dict[str, Any]:
    """Pair using only the 6-digit Android code by auto-discovering IP & ports via mDNS."""
    clean_code = re.sub(r"[\s\-]+", "", pairing_code or "").strip()
    if not clean_code:
        return {
            "success": False,
            "needs_manual": False,
            "message": "Digite o código de 6 dígitos mostrado em 'Parear dispositivo com código de pareamento'.",
        }
    if not clean_code.isdigit() or len(clean_code) != 6:
        return {
            "success": False,
            "needs_manual": False,
            "message": (
                "O código de pareamento do Android tem exatamente 6 números (ex.: 482910). "
                "Atenção: NÃO é a senha do seu roteador Wi-Fi!"
            ),
        }

    adb = _adb_bin()
    pairing_candidates: list[dict[str, Any]] = []
    for _ in range(4):
        mdns = await asyncio.to_thread(discover_mdns_services_sync, adb)
        pairing_candidates = mdns.get("pairing", [])
        if pairing_candidates:
            break
        await asyncio.sleep(0.6)

    if not pairing_candidates:
        return {
            "success": False,
            "needs_manual": True,
            "message": (
                "Não detectei automaticamente a porta de pareamento na rede. "
                "Mantenha a janela 'Parear dispositivo com código de pareamento' ABERTA "
                "(em Tela Dividida no Pad 7) e tente de novo — ou use o Modo Manual abaixo."
            ),
        }

    paired_target: str | None = None
    paired_host: str | None = None
    last_err = ""
    for svc in pairing_candidates:
        ok, out = await asyncio.to_thread(_adb_pair_sync, adb, svc["address"], clean_code)
        if ok:
            paired_target = svc["address"]
            paired_host = svc["host"]
            break
        last_err = out

    if not paired_target:
        return {
            "success": False,
            "needs_manual": False,
            "message": (
                f"Falha ao parear com o código {clean_code}. Confirme se o código ainda está aberto na tela "
                f"e se não mudou. ({last_err})"
            ),
        }

    # Now auto-connect via _adb-tls-connect._tcp
    connected_serial: str | None = None
    for _ in range(5):
        await asyncio.sleep(1.0)
        conn_res = await auto_connect_paired_devices(preferred_host=paired_host)
        if conn_res["success"] and conn_res["connected"]:
            connected_serial = conn_res["connected"][0]
            break

    if connected_serial:
        return {
            "success": True,
            "paired_target": paired_target,
            "connected_serial": connected_serial,
            "needs_manual": False,
            "message": f"Pareado ({paired_target}) e conectado automaticamente em {connected_serial}!",
        }

    return {
        "success": True,
        "paired_target": paired_target,
        "connected_serial": None,
        "needs_manual": False,
        "message": (
            f"Pareado com sucesso em {paired_target}! Agora toque em 'Detectar e Conectar Automaticamente' "
            "para finalizar a conexão."
        ),
    }


def _split_host_port(host: str, default_port: int) -> tuple[str, int] | None:
    clean = (host or "").strip()
    if not clean:
        return None
    port = default_port
    if ":" in clean and not clean.startswith("["):
        parts = clean.rsplit(":", 1)
        if len(parts) == 2 and parts[1].isdigit():
            clean = parts[0].strip()
            port = int(parts[1])
    if not clean or not (1 <= int(port) <= 65535):
        return None
    return clean, int(port)


async def pair_and_auto_connect(
    host: str, port: int, pairing_code: str, pin_5555: bool = True
) -> dict[str, Any]:
    """Pair with explicit IP:port + 6-digit code, then auto-connect and optionally pin port 5555."""
    parsed = _split_host_port(host, port)
    if not parsed:
        return {"success": False, "message": "Informe um IP e porta de pareamento válidos (ex.: 192.168.1.50:37421)."}
    clean_host, clean_port = parsed
    clean_code = re.sub(r"[\s\-]+", "", pairing_code or "").strip()
    if not clean_code.isdigit() or len(clean_code) != 6:
        return {
            "success": False,
            "message": "O código de pareamento precisa ter exatamente 6 números (mostrado no Android em 'Parear com código de pareamento').",
        }

    adb = _adb_bin()
    target = f"{clean_host}:{clean_port}"
    ok, out = await asyncio.to_thread(_adb_pair_sync, adb, target, clean_code)
    if not ok:
        return {
            "success": False,
            "target": target,
            "host": clean_host,
            "output": out,
            "message": f"Não foi possível parear em {target}. Confirme se a janela do código de 6 dígitos ainda está aberta na tela do aparelho. ({out})",
        }

    # Try auto-connecting via mDNS on the same IP right away
    connected_serial: str | None = None
    for _ in range(3):
        await asyncio.sleep(1.0)
        conn_res = await auto_connect_paired_devices(preferred_host=clean_host)
        if conn_res["success"] and conn_res["connected"]:
            connected_serial = conn_res["connected"][0]
            break

    # Also check fixed port 5555 if already open
    if not connected_serial:
        ok_5555, _ = await asyncio.to_thread(_adb_connect_sync, adb, f"{clean_host}:5555")
        if ok_5555:
            connected_serial = f"{clean_host}:5555"

    pinned_5555 = False
    if connected_serial and pin_5555 and not connected_serial.endswith(":5555"):
        pin_res = await _try_pin_tcpip_5555(adb, connected_serial, clean_host)
        if pin_res:
            connected_serial = pin_res
            pinned_5555 = True

    if connected_serial:
        return {
            "success": True,
            "paired": True,
            "target": target,
            "host": clean_host,
            "connected_serial": connected_serial,
            "pinned_5555": pinned_5555,
            "message": (
                f"Pareado e conectado automaticamente em {connected_serial}!"
                + (" (Porta fixa 5555 ativada!)" if pinned_5555 else "")
            ),
        }

    return {
        "success": True,
        "paired": True,
        "target": target,
        "host": clean_host,
        "connected_serial": None,
        "pinned_5555": False,
        "message": (
            f"Pareado com sucesso! Agora volte 1 tela no aparelho (em 'Depuração por Wi-Fi') "
            f"e digite só a porta principal abaixo para conectar e fixar a porta 5555."
        ),
    }


async def _try_pin_tcpip_5555(adb: str, current_serial: str, host: str) -> str | None:
    """Safely enable fixed TCP port 5555 on an already-connected device."""
    try:
        res = await asyncio.to_thread(
            subprocess.run,
            [adb, "-s", current_serial, "tcpip", "5555"],
            capture_output=True,
            text=True,
            timeout=8,
            env=_adb_env(),
        )
        if res.returncode != 0:
            return None
        await asyncio.sleep(1.5)
        fixed_addr = f"{host}:5555"
        ok, _ = await asyncio.to_thread(_adb_connect_sync, adb, fixed_addr)
        if ok:
            return fixed_addr
        # Fallback: keep original serial connected
        await asyncio.to_thread(_adb_connect_sync, adb, current_serial)
        return None
    except Exception:
        return None


async def connect_and_pin_5555(host: str, port: int = 5555, pin_5555: bool = True) -> dict[str, Any]:
    """Connect to host:port and optionally pin fixed port 5555 for 1-tap future reconnects."""
    parsed = _split_host_port(host, port)
    if not parsed:
        return {"success": False, "message": "Informe o IP e a porta principal do aparelho."}
    clean_host, clean_port = parsed
    target = f"{clean_host}:{clean_port}"
    adb = _adb_bin()

    ok, out = await asyncio.to_thread(_adb_connect_sync, adb, target)
    if not ok:
        return {
            "success": False,
            "target": target,
            "host": clean_host,
            "output": out,
            "message": f"Não conectou em {target}. Confirme se o aparelho já foi pareado e se a porta está correta. ({out})",
        }

    final_serial = target
    pinned = clean_port == 5555
    if pin_5555 and clean_port != 5555:
        pinned_addr = await _try_pin_tcpip_5555(adb, target, clean_host)
        if pinned_addr:
            final_serial = pinned_addr
            pinned = True

    return {
        "success": True,
        "target": final_serial,
        "host": clean_host,
        "port": 5555 if pinned else clean_port,
        "pinned_5555": pinned,
        "output": out,
        "message": (
            f"Conectado em {final_serial}! Porta fixa 5555 salva para reconectar com 1 toque."
            if pinned
            else f"Conectado em {final_serial}!"
        ),
    }


class QrPairingManager:
    """Manages an Android 11+ Wireless Debugging QR code pairing session."""

    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._state: dict[str, Any] = {
            "session_id": None,
            "status": "idle",
            "service_name": None,
            "qr_svg": None,
            "device_serial": None,
            "message": "Clique em 'Gerar QR Code' para parear um celular Android automaticamente.",
            "expires_at": 0.0,
        }

    def get_status(self) -> dict[str, Any]:
        now = time.time()
        expires_at = float(self._state.get("expires_at") or 0.0)
        seconds_left = max(0, int(expires_at - now)) if expires_at > 0 else 0
        return {
            "session_id": self._state.get("session_id"),
            "status": self._state.get("status", "idle"),
            "service_name": self._state.get("service_name"),
            "qr_svg": self._state.get("qr_svg"),
            "device_serial": self._state.get("device_serial"),
            "message": self._state.get("message", ""),
            "seconds_left": seconds_left,
        }

    def cancel(self) -> dict[str, Any]:
        if self._task and not self._task.done():
            self._task.cancel()
        self._task = None
        self._state.update(
            {
                "status": "idle",
                "qr_svg": None,
                "expires_at": 0.0,
                "message": "Pareamento por QR Code cancelado.",
            }
        )
        return self.get_status()

    async def start(self, ttl_seconds: int = 180) -> dict[str, Any]:
        if self._task and not self._task.done():
            self._task.cancel()

        # Exact Android Studio / AOSP AdbQrCode format: WIFI:T:ADB;S:studio-<10>;P:<10>;;
        service_name = "studio-" + "".join(secrets.choice(_ALNUM) for _ in range(10))
        password = "".join(secrets.choice(_ALNUM) for _ in range(10))
        payload = f"WIFI:T:ADB;S:{service_name};P:{password};;"
        qr_svg = make_qr_svg(payload, border=4)
        session_id = secrets.token_hex(6)
        expires_at = time.time() + ttl_seconds

        self._state = {
            "session_id": session_id,
            "status": "waiting",
            "service_name": service_name,
            "qr_svg": qr_svg,
            "device_serial": None,
            "message": "Aguardando leitura do QR Code pelo leitor de Depuração por Wi-Fi...",
            "expires_at": expires_at,
        }

        self._task = asyncio.create_task(
            self._watch_and_pair(session_id, service_name, password, expires_at)
        )
        return self.get_status()

    async def _watch_and_pair(
        self, session_id: str, service_name: str, password: str, expires_at: float
    ) -> None:
        adb = _adb_bin()
        try:
            # Verify mDNS daemon is available on the active ADB server
            mdns_chk = await asyncio.to_thread(
                subprocess.run,
                [adb, "mdns", "check"],
                capture_output=True,
                text=True,
                timeout=5,
                env=_adb_env(),
            )
            chk_out = (mdns_chk.stdout + "\n" + mdns_chk.stderr).strip()
            if "unavailable" in chk_out.lower() or "not supported" in chk_out.lower():
                self._state["status"] = "failed"
                self._state["message"] = (
                    "O servidor ADB atual não está com mDNS ativo (necessário para QR Code). "
                    "Reinicie usando o comando atualizado 'artemis-pad' (com ADB nativo do Termux) "
                    f"ou use o código de 6 dígitos acima. ({chk_out})"
                )
                return

            while time.time() < expires_at:
                if self._state.get("session_id") != session_id:
                    return
                mdns = await asyncio.to_thread(discover_mdns_services_sync, adb)
                pairing_list: list[dict[str, Any]] = mdns.get("pairing", [])

                match = next(
                    (s for s in pairing_list if s["name"] == service_name),
                    None,
                )
                if match is not None:
                    self._state["status"] = "pairing"
                    self._state["message"] = f"QR lido! Pareando com {match['address']}..."
                    ok, out = await asyncio.to_thread(
                        _adb_pair_sync, adb, match["address"], password
                    )
                    if not ok:
                        self._state["status"] = "failed"
                        self._state["message"] = f"Falha ao parear com {match['address']}: {out}"
                        return

                    self._state["status"] = "connecting"
                    self._state["message"] = (
                        f"Pareado com {match['address']}! Conectando automaticamente..."
                    )
                    connected_serial: str | None = None
                    for _ in range(10):
                        await asyncio.sleep(1.0)
                        conn_res = await auto_connect_paired_devices(preferred_host=match["host"])
                        if conn_res["success"] and conn_res["connected"]:
                            connected_serial = conn_res["connected"][0]
                            break

                    if connected_serial and not connected_serial.endswith(":5555"):
                        pinned = await _try_pin_tcpip_5555(adb, connected_serial, match["host"])
                        if pinned:
                            connected_serial = pinned

                    self._state["status"] = "connected"
                    self._state["device_serial"] = connected_serial
                    if connected_serial:
                        self._state["message"] = (
                            f"Conectado automaticamente em {connected_serial}! Pronto para controlar."
                        )
                    else:
                        self._state["message"] = (
                            "Pareado com sucesso! Toque em 'Detectar na Rede' "
                            "se o aparelho ainda não aparecer na lista."
                        )
                    return

                await asyncio.sleep(1.0)

            if self._state.get("session_id") == session_id and self._state.get("status") == "waiting":
                self._state["status"] = "expired"
                self._state["message"] = "QR Code expirou. Toque em 'Gerar QR Code' para tentar novamente."
        except asyncio.CancelledError:
            return
        except Exception as exc:
            logger.warning("QR pairing watcher error: %s", exc)
            if self._state.get("session_id") == session_id:
                self._state["status"] = "failed"
                self._state["message"] = f"Erro no pareamento por QR: {exc}"


qr_pairing_manager = QrPairingManager()
