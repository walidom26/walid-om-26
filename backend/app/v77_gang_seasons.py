"""V77 weekly gang seasons and idempotent server-side prize distribution."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone, time as clock_time

from fastapi import Depends, HTTPException
from sqlalchemy import text


GAME_TIMEZONE = timezone(timedelta(hours=1))
REWARDS = {
    1: {"cash": 10000, "diamonds": 20, "influence": 500},
    2: {"cash": 6000, "diamonds": 12, "influence": 300},
    3: {"cash": 3000, "diamonds": 6, "influence": 150},
}


def register_v77_gang_seasons(app, engine, current_account, db_dep):
    with engine.begin() as conn:
        conn.execute(text("""CREATE TABLE IF NOT EXISTS v77_gang_season_claims (
            season_key VARCHAR(16) NOT NULL, gang_id INTEGER NOT NULL,
            claimed_at INTEGER NOT NULL, place INTEGER NOT NULL,
            cash_reward INTEGER NOT NULL, diamond_reward INTEGER NOT NULL,
            influence_reward INTEGER NOT NULL, PRIMARY KEY(season_key,gang_id))"""))

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def require_gang(db, account_id):
        row = one(db, """SELECT g.id AS gang_id,g.name,g.tag,m.rank
            FROM v24_gang_members m JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts member_account ON member_account.id=m.account_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:a AND m.active=1
              AND member_account.server_id=gang_owner.server_id""", a=account_id)
        if not row:
            raise HTTPException(403, "Active gang membership required")
        assigned = one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE account_id=:a AND gang_id=:g""", a=account_id, g=row["gang_id"])
        result = dict(row)
        result["rank"] = assigned["rank_key"] if assigned else {
            "officer": "captain", "member": "recruit"
        }.get(row["rank"], row["rank"])
        return result

    def require_command(gang):
        if gang["rank"] not in ("leader", "deputy"):
            raise HTTPException(403, "Gang leader or deputy is required to claim season prizes")

    def window():
        now = datetime.now(GAME_TIMEZONE)
        start_date = now.date() - timedelta(days=now.weekday())
        start = datetime.combine(start_date, clock_time.min, tzinfo=GAME_TIMEZONE)
        end = start + timedelta(days=7)
        iso = start.isocalendar()
        return {
            "season_key": f"{iso.year}-W{iso.week:02d}",
            "starts_at": int(start.timestamp()),
            "ends_at": int(end.timestamp()),
            "timezone": "game_time_UTC+01:00",
        }

    def previous_window(active):
        previous_start = int(active["starts_at"]) - 7 * 24 * 60 * 60
        previous_end = int(active["starts_at"])
        local_start = datetime.fromtimestamp(previous_start, GAME_TIMEZONE)
        iso = local_start.isocalendar()
        return {
            "season_key": f"{iso.year}-W{iso.week:02d}",
            "starts_at": previous_start,
            "ends_at": previous_end,
            "timezone": "game_time_UTC+01:00",
        }

    def leaderboard(db, season, server_id):
        rows = db.execute(text("""SELECT a.gang_id,g.name AS gang_name,g.tag AS gang_tag,
            COUNT(*) AS completed_activities,
            COALESCE(SUM(a.influence_reward),0) AS influence_earned,
            COALESCE(SUM(a.cash_reward),0) AS cash_earned
            FROM v73_gang_activities a JOIN v24_gangs g ON g.id=a.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE a.status='completed' AND a.completed_at>=:start AND a.completed_at<:end
              AND gang_owner.server_id=:server
            GROUP BY a.gang_id,g.name,g.tag"""),
            {"start": season["starts_at"], "end": season["ends_at"], "server": server_id}).mappings().all()
        board = []
        for row in rows:
            item = dict(row)
            item["completed_activities"] = int(item["completed_activities"])
            item["influence_earned"] = int(item["influence_earned"])
            item["cash_earned"] = int(item["cash_earned"])
            item["points"] = item["completed_activities"] * 100 + item["influence_earned"]
            board.append(item)
        board.sort(key=lambda item: (-item["points"], -item["completed_activities"], int(item["gang_id"])))
        for index, item in enumerate(board, start=1):
            item["place"] = index
        return board

    def season_payload(db, gang, server_id):
        season = window()
        board = leaderboard(db, season, server_id)
        own = next((item for item in board if int(item["gang_id"]) == int(gang["gang_id"])), None)
        previous = previous_window(season)
        previous_board = leaderboard(db, previous, server_id)
        previous_own = next((item for item in previous_board
            if int(item["gang_id"]) == int(gang["gang_id"])), None)
        claim = one(db, """SELECT place,cash_reward,diamond_reward,influence_reward,claimed_at
            FROM v77_gang_season_claims WHERE season_key=:s AND gang_id=:g""",
            s=previous["season_key"], g=gang["gang_id"])
        place = int(own["place"]) if own else None
        previous_place = int(previous_own["place"]) if previous_own else None
        return {
            **season,
            "gang_id": int(gang["gang_id"]),
            "rank": place,
            "points": int(own["points"]) if own else 0,
            "completed_activities": int(own["completed_activities"]) if own else 0,
            "leaderboard": board[:50],
            "previous_season_key": previous["season_key"],
            "previous_rank": previous_place,
            "previous_points": int(previous_own["points"]) if previous_own else 0,
            "previous_completed_activities": int(previous_own["completed_activities"]) if previous_own else 0,
            "previous_leaderboard": previous_board[:50],
            "reward_schedule": {str(k): v for k, v in REWARDS.items()},
            "claimed": claim is not None,
            "claimable": previous_place in REWARDS and claim is None,
            "claim": dict(claim) if claim else None,
        }

    @app.get("/v77/gangs/season")
    def v77_gang_season(account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        result = season_payload(db, gang, account.server_id)
        return result

    @app.post("/v77/gangs/season/claim")
    def v77_gang_season_claim(account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        require_command(gang)
        active_season = window()
        season = previous_window(active_season)
        board = leaderboard(db, season, account.server_id)
        own = next((item for item in board if int(item["gang_id"]) == int(gang["gang_id"])), None)
        if not own or int(own["place"]) not in REWARDS:
            raise HTTPException(409, "Gang did not finish in a prize-winning place last week")
        place = int(own["place"])
        reward = REWARDS[place]
        now = int(time.time())
        inserted = db.execute(text("""INSERT INTO v77_gang_season_claims
            (season_key,gang_id,claimed_at,place,cash_reward,diamond_reward,influence_reward)
            VALUES(:s,:g,:t,:p,:c,:d,:i) ON CONFLICT(season_key,gang_id) DO NOTHING
            RETURNING gang_id"""),
            {"s": season["season_key"], "g": gang["gang_id"], "t": now, "p": place,
             "c": reward["cash"], "d": reward["diamonds"], "i": reward["influence"]}).first()
        if not inserted:
            raise HTTPException(409, "This gang has already claimed its weekly season prize")
        db.execute(text("""INSERT INTO v73_gang_economy(gang_id,updated_at)
            VALUES(:g,:t) ON CONFLICT(gang_id) DO NOTHING"""),
            {"g": gang["gang_id"], "t": now})
        db.execute(text("""UPDATE v73_gang_economy SET cash=cash+:c,diamonds=diamonds+:d,
            influence=influence+:i,updated_at=:t WHERE gang_id=:g"""),
            {"c": reward["cash"], "d": reward["diamonds"], "i": reward["influence"],
             "t": now, "g": gang["gang_id"]})
        for currency, amount in (("cash", reward["cash"]), ("diamonds", reward["diamonds"]),
                                 ("influence", reward["influence"])):
            db.execute(text("""INSERT INTO v73_gang_ledger
                (gang_id,account_id,currency,delta,reason,created_at)
                VALUES(:g,:a,:c,:d,:r,:t)"""),
                {"g": gang["gang_id"], "a": account.id, "c": currency, "d": amount,
                 "r": f"weekly_season:{season['season_key']}:place_{place}", "t": now})
        db.commit()
        return {"success": True, "season_key": season["season_key"],
                "place": place, "reward": reward, "claimed_at": now}
