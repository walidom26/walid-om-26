"""V51 unified activity board read model.

Aggregates existing V26 community events/groups and V50 city challenges without
creating parallel event systems or trusting client-reported completion/rewards.
"""
from __future__ import annotations

import time
from fastapi import Depends
from sqlalchemy import text


def register_v51_activity_board(app, engine, current_account):
    @app.get("/v51/activity-board")
    def v51_activity_board(account=Depends(current_account)):
        now = int(time.time())
        with engine.connect() as connection:
            events = connection.execute(text("""
                SELECT e.id, e.event_type, e.title, e.location_key, e.starts_at,
                       e.ends_at, e.status,
                       CASE WHEN m.account_id IS NULL THEN 0 ELSE 1 END AS joined,
                       'community_event' AS source
                FROM v26_events e
                JOIN accounts creator ON creator.id=e.creator_id
                LEFT JOIN v26_event_members m
                  ON m.event_id=e.id AND m.account_id=:account_id
                WHERE e.status='scheduled' AND e.ends_at >= :now AND creator.server_id=:server
                ORDER BY e.starts_at ASC LIMIT 50
            """), {"account_id": account.id, "now": now, "server": account.server_id}).mappings().all()

            groups = connection.execute(text("""
                SELECT g.id, g.name AS title, g.activity_key, g.status,
                       g.created_at,
                       (SELECT COUNT(*) FROM v26_group_members gm
                         JOIN accounts member_account ON member_account.id=gm.account_id
                         WHERE gm.group_id=g.id AND gm.status='joined'
                           AND member_account.server_id=:server) AS member_count,
                       CASE WHEN mine.account_id IS NULL THEN 0 ELSE 1 END AS joined,
                       'social_group' AS source
                FROM v26_groups g
                JOIN accounts owner ON owner.id=g.owner_id
                LEFT JOIN v26_group_members mine
                  ON mine.group_id=g.id AND mine.account_id=:account_id
                     AND mine.status='joined'
                WHERE g.status='open' AND owner.server_id=:server
                ORDER BY g.id DESC LIMIT 50
            """), {"account_id": account.id, "server": account.server_id}).mappings().all()

            challenges = connection.execute(text("""
                SELECT e.event_id AS id, e.name_ar AS title, e.category,
                       e.description_ar AS description, e.capacity,
                       COALESCE(state.registered_count,0) AS registered_count,
                       CASE WHEN r.account_id IS NULL THEN 0 ELSE 1 END AS joined,
                       'city_challenge' AS source
                FROM v50_challenge_events e
                LEFT JOIN v50_challenge_server_state state
                  ON state.event_id=e.event_id AND state.server_id=:server
                LEFT JOIN v50_challenge_registrations r
                  ON r.event_id=e.event_id AND r.account_id=:account_id
                     AND r.status='registered'
                WHERE COALESCE(state.active,e.active) = TRUE
                ORDER BY e.category, e.event_id
            """), {"account_id": account.id, "server": account.server_id}).mappings().all()

        return {
            "version": "V51",
            "events": [dict(row) for row in events],
            "groups": [dict(row) for row in groups],
            "challenges": [dict(row) for row in challenges],
            "notices": [
                "اللوحة تجمع أنظمة V26 وV50 الحالية ولا تنشئ نظام فعاليات موازياً.",
                "الانضمام والإلغاء يتمان عبر خدمات المصدر الحالية.",
                "لا تُمنح مكافآت أو XP من هذه اللوحة؛ يجب إثبات الإنجاز من الخادم أولاً.",
                "الصوت المباشر غير متاح حالياً؛ قنوات V26 الحالية إشارات اتصال فقط."
            ],
        }
