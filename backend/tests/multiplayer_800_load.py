#!/usr/bin/env python3
"""Local configurable WebSocket capacity probe; not a production capacity claim."""
import asyncio
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone

import websockets

BACKEND = pathlib.Path(__file__).resolve().parents[1]
TOTAL = int(os.getenv("GAME_LOAD_PLAYERS", os.getenv("V21_800_PLAYERS", "800")))
PER_ROOM = int(os.getenv("V21_800_ROOM_SIZE", "1000"))
ROOMS = (TOTAL + PER_ROOM - 1) // PER_ROOM
AOI_RADIUS = 180.0


def position(index):
    # Synthetic 100 m grid: local neighbors remain in AOI without placing all
    # 800 clients at one coordinate. This is a test fixture, not a real map.
    return float((index % 40) * 100), 0.15, float((index // 40) * 100)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def process_stats(pid):
    try:
        fields = pathlib.Path(f"/proc/{pid}/stat").read_text().split()
        status = pathlib.Path(f"/proc/{pid}/status").read_text()
        return {
            "cpu_seconds": (int(fields[13]) + int(fields[14])) / os.sysconf("SC_CLK_TCK"),
            "rss_kib": int(next(x.split()[1] for x in status.splitlines() if x.startswith("VmRSS:"))),
        }
    except Exception:
        return {"cpu_seconds": 0.0, "rss_kib": 0}


async def run():
    if TOTAL < 1 or PER_ROOM < 2 or PER_ROOM > 1000:
        raise ValueError("Require total >= 1 and room size between 2 and 1000")
    temp = tempfile.TemporaryDirectory(prefix="wise-capacity-load-")
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    ws_base = f"ws://127.0.0.1:{port}"
    env = os.environ.copy()
    env.update({
        "DATABASE_URL": "sqlite:///" + str(pathlib.Path(temp.name) / "load.db"),
        "JWT_SECRET": "v21-local-load-only-not-for-production-secret",
        "WORLD_ROOM_CAPACITY": str(max(1000, PER_ROOM)),
        "WORLD_MAX_CONNECTIONS": str(max(1000, TOTAL)),
        "WORLD_POSE_INTEREST_RADIUS": str(AOI_RADIUS),
        "PYTHONPATH": str(BACKEND),
    })
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    os.environ.update(env)
    from app.main import Account, PlayerState, Profile, SessionLocal, make_token

    account_ids = []
    with SessionLocal() as db:
        accounts = [Account(email=f"loadprobe_{i}@test.invalid", password_hash="unused-load-hash") for i in range(TOTAL)]
        db.add_all(accounts)
        db.flush()
        for i, account in enumerate(accounts):
            account_ids.append(int(account.id))
            db.add(Profile(account_id=account.id, display_name=f"Load-{i:04d}"))
            x, y, z = position(i)
            db.add(PlayerState(account_id=account.id, x=x, y=y, z=z, heading=0.0))
        db.commit()
    tokens = [make_token(account_id) for account_id in account_ids]

    log_path = pathlib.Path(temp.name) / "uvicorn.log"
    log = open(log_path, "w")
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=BACKEND, env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    sockets = []
    report = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "result": "FAIL",
        "players": TOTAL,
        "rooms": ROOMS,
        "players_per_room_max": PER_ROOM,
        "target": "localhost TCP; one Uvicorn process; temporary SQLite; no TLS or internet",
        "traffic": "one position update per player followed by complete AOI-filtered receipt verification",
        "limitations": [
            "Synthetic 100 m grid in one room; not a measured production city map or density distribution",
            "Single process only; process-local room state cannot be shared across replicas",
            "Local loopback and SQLite only; not a public production-capacity claim",
            "One pose wave only; not a sustained 20 Hz or full gameplay/vehicle/voice test",
            "No Redis broker, load balancer, TLS termination, packet loss, or internet latency",
        ],
    }
    try:
        for _ in range(150):
            if server.poll() is not None:
                raise RuntimeError("Uvicorn exited: " + log_path.read_text())
            try:
                with urllib.request.urlopen(base + "/health", timeout=0.25) as response:
                    if response.status == 200:
                        break
            except Exception:
                pass
            await asyncio.sleep(0.1)
        else:
            raise RuntimeError("Uvicorn health check timed out")

        async def connect_one(index):
            room = f"capacity-{index // PER_ROOM:03d}"
            ws = await websockets.connect(
                f"{ws_base}/ws/world/{room}",
                additional_headers={"Authorization": "Bearer " + tokens[index]},
                open_timeout=20,
                close_timeout=2,
                max_size=8192,
                max_queue=256,
                ping_interval=None,
            )
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                msg = json.loads(await asyncio.wait_for(ws.recv(), deadline - time.monotonic()))
                if msg.get("type") == "welcome":
                    if msg.get("protocol") != 22:
                        raise RuntimeError("Unexpected protocol")
                    return ws
                if msg.get("type") == "fatal":
                    raise RuntimeError(f"Connection rejected: {msg}")
            raise RuntimeError("Welcome timeout")

        connected_at = time.perf_counter()
        for start in range(0, TOTAL, 50):
            batch = await asyncio.gather(*(connect_one(i) for i in range(start, min(start + 50, TOTAL))))
            sockets.extend(batch)
        connect_seconds = time.perf_counter() - connected_at

        async def drain(ws):
            while True:
                try:
                    await asyncio.wait_for(ws.recv(), 0.002)
                except asyncio.TimeoutError:
                    return
        await asyncio.gather(*(drain(ws) for ws in sockets))

        cpu_before = process_stats(server.pid)
        started = time.perf_counter()
        bodies = [json.dumps({"type": "pose", "seq": 1, "x": position(i)[0], "y": 0.15, "z": position(i)[2], "heading": 0.0}, separators=(",", ":")) for i in range(TOTAL)]
        await asyncio.gather(*(ws.send(body) for ws, body in zip(sockets, bodies)))

        async def receive_for_client(index, ws):
            room_start = (index // PER_ROOM) * PER_ROOM
            room_end = min(room_start + PER_ROOM, TOTAL)
            sx, _, sz = position(index)
            expected = set()
            for peer in range(room_start, room_end):
                if peer == index:
                    continue
                px, _, pz = position(peer)
                if (sx - px) ** 2 + (sz - pz) ** 2 <= AOI_RADIUS ** 2:
                    expected.add(account_ids[peer])
            received = set()
            deadline = time.monotonic() + 40
            while received != expected:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"AOI fan-out incomplete for account {account_ids[index]}: {len(received)}/{len(expected)}")
                message = json.loads(await asyncio.wait_for(ws.recv(), remaining))
                if message.get("type") == "player_position" and message.get("seq") == 1:
                    received.add(int(message["account_id"]))
            return len(received)

        delivered = await asyncio.gather(*(receive_for_client(i, ws) for i, ws in enumerate(sockets)))
        fanout_ms = (time.perf_counter() - started) * 1000
        cpu_after = process_stats(server.pid)
        total_deliveries = sum(delivered)
        expected_deliveries = sum(
            1 for i in range(TOTAL) for j in range(TOTAL)
            if i != j and (position(i)[0] - position(j)[0]) ** 2 + (position(i)[2] - position(j)[2]) ** 2 <= AOI_RADIUS ** 2
        )
        report.update({
            "result": "PASS" if len(sockets) == TOTAL and total_deliveries == expected_deliveries else "FAIL",
            "accepted_websockets": len(sockets),
            "rooms_created": ROOMS,
            "expected_aoi_pose_deliveries": expected_deliveries,
            "verified_aoi_pose_deliveries": total_deliveries,
            "connection_setup_seconds": round(connect_seconds, 3),
            "one_pose_wave_complete_fanout_ms": round(fanout_ms, 3),
            "process_cpu_seconds_delta": round(cpu_after["cpu_seconds"] - cpu_before["cpu_seconds"], 3),
            "process_rss_kib": cpu_after["rss_kib"],
            "server_config": {"room_capacity": max(1000, PER_ROOM), "max_connections": max(1000, TOTAL), "pose_interest_radius_m": AOI_RADIUS},
        })
        if report["result"] != "PASS":
            raise RuntimeError("Not all WebSockets were accepted")
    except Exception as exc:
        report["failure"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        await asyncio.gather(*(ws.close() for ws in sockets), return_exceptions=True)
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
        log.close()
        report_path = pathlib.Path(__file__).resolve().parents[2].joinpath("docs", f"performance_{TOTAL}_local.json")
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        temp.cleanup()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(run())
