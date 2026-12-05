"""Карта: где сейчас близкий, домашняя зона и тревога, если он вышел за неё.

Экран близкого открыт весь день; с разрешения семьи он раз в минуту присылает точку.
Вышел за домашнюю зону — родные получают сообщение со ссылкой на карту; вернулся — «снова дома».
Заряд телефона ниже 15% — тоже сообщение: севший телефон — это пропущенные напоминания.
Точки хранятся зашифрованными и только двое суток.
"""

from __future__ import annotations

import math
from datetime import timedelta

from sqlalchemy import delete, select

from app import schemas as s
from app.bot import texts as bt
from app.db import models as m
from app.services import notify
from app.services.context import FamilyCtx

KEEP = timedelta(hours=48)
TRACK = timedelta(hours=12)
BATTERY_LOW = 15
BATTERY_OK = 30
EARTH_M = 6_371_000


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Расстояние по поверхности Земли (гаверсинус), метры."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(h))


def _pair(raw: str | None) -> tuple[float, float] | None:
    if not raw:
        return None
    try:
        lat, lng = (float(x) for x in raw.split(",")[:2])
    except ValueError:
        return None
    return lat, lng


def _point(row: m.Location) -> s.GeoPoint:
    lat, lng, acc = (float(x) for x in row.point.split(","))
    return s.GeoPoint(lat=lat, lng=lng, accuracy=acc, at=row.at, battery=row.battery)


def map_url(lat: float, lng: float) -> str:
    return f"https://maps.google.com/?q={lat:.5f},{lng:.5f}"


async def _alert(ctx: FamilyCtx, kind: str, key: str, **fmt: object) -> int:
    f, sent = ctx.family, 0
    for r in f.relatives:
        sent += await notify.to_relative(ctx.repo, family_id=f.id, relative_id=r.id, telegram_id=r.telegram_id,
                                         email=r.email, key=f"{key}:{r.id}", kind=kind,
                                         text=bt.t(r.language, kind, elder=f.elder_name, **fmt))
    return sent


async def record(ctx: FamilyCtx, body: s.LocationIn) -> s.LocationAckOut:
    f, now = ctx.family, ctx.now
    f.last_seen_at = now
    if not f.geo_enabled:
        return s.LocationAckOut(enabled=False)
    ctx.session.add(m.Location(family_id=f.id, at=now, point=f"{body.lat:.6f},{body.lng:.6f},{body.accuracy:.0f}",
                               battery=body.battery))
    await ctx.session.execute(delete(m.Location).where(m.Location.family_id == f.id, m.Location.at < now - KEEP))
    minute = int(now.timestamp() // 60)

    home = _pair(f.geo_home)
    inside: bool | None = None
    if home is not None:
        d = distance_m(home, (body.lat, body.lng))
        # точность GPS в помещении бывает 50–100 м: не тревожим, пока точка может быть внутри
        inside = d <= f.geo_radius + min(body.accuracy, 150)
        if not inside and not f.geo_alerted:
            f.geo_alerted = True
            await _alert(ctx, "geo_out", f"geo_out:{f.id}:{minute}", m=round(d - f.geo_radius),
                         url=map_url(body.lat, body.lng))
        elif inside and f.geo_alerted and d <= f.geo_radius:
            f.geo_alerted = False
            await _alert(ctx, "geo_back", f"geo_back:{f.id}:{minute}")

    low = body.battery is not None and body.charging is not True and body.battery <= BATTERY_LOW
    if low and not f.battery_alerted:
        f.battery_alerted = True
        await _alert(ctx, "battery_low", f"battery:{f.id}:{minute}", pct=body.battery)
    if body.battery is not None and (body.battery >= BATTERY_OK or body.charging):
        f.battery_alerted = False
    return s.LocationAckOut(enabled=True, inside=inside)


async def view(ctx: FamilyCtx) -> s.GeoOut:
    f = ctx.family
    q = (select(m.Location).where(m.Location.family_id == f.id, m.Location.at >= ctx.now - TRACK)
         .order_by(m.Location.at))
    track = [_point(r) for r in (await ctx.session.execute(q)).scalars()]
    home = _pair(f.geo_home)
    last = track[-1] if track else None
    inside = None
    if home is not None and last is not None:
        inside = distance_m(home, (last.lat, last.lng)) <= f.geo_radius + min(last.accuracy, 150)
    zone = s.GeoHome(lat=home[0], lng=home[1], radius=f.geo_radius) if home else None
    return s.GeoOut(enabled=f.geo_enabled, home=zone, last=last, inside=inside, track=track[-500:],
                    home_address=f.home_address or "")


async def patch(ctx: FamilyCtx, body: s.GeoPatchIn) -> s.GeoOut:
    f = ctx.family
    data = body.model_dump(exclude_unset=True)
    if "enabled" in data and data["enabled"] is not None:
        f.geo_enabled = data["enabled"]
    if "radius" in data and data["radius"] is not None:
        f.geo_radius = data["radius"]
    if body.home_lat is not None and body.home_lng is not None:
        f.geo_home = f"{body.home_lat:.6f},{body.home_lng:.6f}"
        f.geo_alerted = False
    elif data.get("clear_home"):
        f.geo_home, f.geo_alerted = None, False
    if body.home_address is not None:
        f.home_address = body.home_address.strip() or None
    await ctx.repo.audit(action="geo.settings", actor_type="relative", actor_id=ctx.relative.id, family_id=f.id,
                         meta={"enabled": f.geo_enabled, "home": f.geo_home is not None, "radius": f.geo_radius})
    return await view(ctx)


LOST_FRESH = timedelta(minutes=30)


async def lost(ctx: FamilyCtx, body: s.LostIn) -> s.LostOut:
    """«Я заблудился»: семья получает тревогу с точкой, экран — что показать прохожему."""
    f, now = ctx.family, ctx.now
    f.last_seen_at = now
    point: tuple[float, float] | None = None
    if f.geo_enabled:
        if body.lat is not None and body.lng is not None:
            point = (body.lat, body.lng)
            ctx.session.add(m.Location(family_id=f.id, at=now,
                                       point=f"{body.lat:.6f},{body.lng:.6f},{body.accuracy:.0f}"))
        else:
            q = (select(m.Location).where(m.Location.family_id == f.id, m.Location.at >= now - LOST_FRESH)
                 .order_by(m.Location.at.desc()).limit(1))
            row = (await ctx.session.execute(q)).scalars().first()
            if row is not None:
                p = _point(row)
                point = (p.lat, p.lng)
    minute = int(now.timestamp() // 60)
    sent = 0
    for r in f.relatives:
        where = bt.t(r.language, "lost_where", url=map_url(*point)) if point else ""
        sent += await notify.to_relative(ctx.repo, family_id=f.id, relative_id=r.id, telegram_id=r.telegram_id,
                                         email=r.email, key=f"lost:{f.id}:{minute}:{r.id}", kind="lost",
                                         text=bt.t(r.language, "lost", elder=f.elder_name, where=where))
    if f.chat_id is not None:
        lang = "kk" if f.language == "kk" else "ru"
        where = bt.t(lang, "lost_where", url=map_url(*point)) if point else ""
        sent += await ctx.repo.enqueue(family_id=f.id, dedupe_key=f"lost:{f.id}:{minute}:chat", chat_id=f.chat_id,
                                       kind="lost", text=bt.t(lang, "lost", elder=f.elder_name, where=where))
    await ctx.repo.audit(action="elder.lost", actor_type="elder", family_id=f.id,
                         meta={"recipients": sent, "point": point is not None})
    home = _pair(f.geo_home)
    calls = [s.LostCall(name=r.name, relation=r.relation, phone=r.phone)
             for r in sorted(f.relatives, key=lambda r: (r.notify_order, r.id)) if r.phone][:3]
    return s.LostOut(notified=sent, elder_name=f.elder_name, home_address=f.home_address or "",
                     home=s.GeoHome(lat=home[0], lng=home[1], radius=f.geo_radius) if home else None, calls=calls)
