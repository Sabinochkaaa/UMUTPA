"""Админ, поликлиника, врач, волонтёр: роли, изоляция данных (RLS + IDOR), назначения → напоминания."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.services.tokens import check_password, hash_password, new_password

from .conftest import Env
from .test_api import init_data, new_family, sql

pytestmark = pytest.mark.db

PDF = b"%PDF-1.4\n" + b"0" * 200
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200


def test_password_hash_roundtrip() -> None:
    pw = new_password()
    h = hash_password(pw)
    assert h.startswith("scrypt$") and pw not in h
    assert check_password(pw, h)
    assert not check_password(pw + "x", h)
    assert not check_password(pw, None) and not check_password(pw, "garbage")


def H(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def admin(env: Env) -> dict[str, str]:
    """Первый админ: из ADMIN_TELEGRAM_IDS через вход Mini App (аккаунт создаётся сам)."""
    env.app.state.settings.admin_telegram_ids = [777]  # type: ignore[attr-defined]
    r = await env.client.post("/api/pro/login/telegram", json={"init_data": init_data(env, 777, "Админ")})
    assert r.status_code == 200, r.text
    assert r.json()["staff"]["role"] == "admin"
    return H(r.json()["token"])


async def login(env: Env, login_: str, password: str) -> dict[str, str]:
    r = await env.client.post("/api/pro/login", json={"login": login_, "password": password})
    assert r.status_code == 200, r.text
    return H(r.json()["token"])


async def clinic(env: Env, adm: dict[str, str], name: str = "Поликлиника №12", login_: str = "pk12") -> dict[str, Any]:
    r = await env.client.post("/api/pro/clinics", json={"name": name, "city": "Алматы", "district": "Алмалинский",
                                                        "login": login_}, headers=adm)
    assert r.status_code == 200, r.text
    data = r.json()
    data["h"] = await login(env, login_, data["account"]["password"])
    return data


async def doctor(env: Env, clin: dict[str, Any], login_: str = "nevrolog1") -> dict[str, Any]:
    r = await env.client.post("/api/pro/staff", json={"role": "doctor", "name": "Ахметова Г.", "login": login_,
                                                      "specialty": "невролог"}, headers=clin["h"])
    assert r.status_code == 200, r.text
    data = r.json()
    data["h"] = await login(env, login_, data["password"])
    return data


async def patient(env: Env, doc: dict[str, Any], name: str = "Сәуле Әбенқызы") -> dict[str, Any]:
    r = await env.client.post("/api/pro/patients", json={
        "elder_name": name, "birth_year": 1946, "diagnosis": "Болезнь Альцгеймера, ранняя стадия",
        "relative_name": "Айгүл", "relation": "daughter", "relative_phone": "+77011234567", "consent": True},
        headers=doc["h"])
    assert r.status_code == 200, r.text
    data = r.json()
    r = await env.client.post("/api/auth/code", json={"code": data["family_code"]})
    who = r.json()
    r = await env.client.post("/api/auth/code", json={"code": data["family_code"],
                                                      "relative_id": who["relatives"][0]["id"]})
    data["rel"] = H(r.json()["token"])
    data["fid"] = data["patient"]["family_id"]
    return data


class TestRolesAndLogin:
    async def test_admin_clinic_doctor_chain(self, env: Env) -> None:
        adm = await admin(env)
        clin = await clinic(env, adm)
        assert clin["account"]["staff"]["role"] == "clinic" and len(clin["account"]["password"]) == 14
        doc = await doctor(env, clin)
        assert doc["staff"]["clinic_name"] == "Поликлиника №12"
        r = await env.client.get("/api/pro/me", headers=doc["h"])
        assert r.json()["role"] == "doctor"
        # врач не управляет сотрудниками; поликлиника не создаёт админов и не меняет роли
        assert (await env.client.post("/api/pro/staff", json={"role": "doctor", "name": "x", "login": "x1x"},
                                      headers=doc["h"])).status_code == 403
        r = await env.client.post("/api/pro/staff", json={"role": "admin", "name": "x", "login": "evil"},
                                  headers=clin["h"])
        assert r.status_code == 403
        r = await env.client.patch(f"/api/pro/staff/{doc['staff']['id']}", json={"role": "admin"}, headers=clin["h"])
        assert r.status_code == 403
        assert (await env.client.get("/api/pro/admin/stats", headers=clin["h"])).status_code == 403
        # админ назначает роль: врач становится аккаунтом поликлиники, старый токен перестаёт действовать
        r = await env.client.patch(f"/api/pro/staff/{doc['staff']['id']}", json={"role": "clinic"}, headers=adm)
        assert r.status_code == 200 and r.json()["role"] == "clinic"
        assert (await env.client.get("/api/pro/me", headers=doc["h"])).status_code == 401
        # блокировка
        r = await env.client.patch(f"/api/pro/staff/{doc['staff']['id']}", json={"status": "blocked"}, headers=adm)
        r = await env.client.post("/api/pro/login", json={"login": "nevrolog1", "password": doc["password"]})
        assert r.status_code == 403
        r = await env.client.get("/api/pro/admin/stats", headers=adm)
        assert r.status_code == 200 and r.json()["clinics"] == 1 and r.json()["rls"] is True

    async def test_bad_password_and_tokens_do_not_mix(self, env: Env) -> None:
        adm = await admin(env)
        await clinic(env, adm)
        r = await env.client.post("/api/pro/login", json={"login": "pk12", "password": "wrong"})
        assert r.status_code == 401 and r.json()["error"]["code"] == "bad_credentials"
        r = await env.client.post("/api/pro/login", json={"login": "nobody", "password": "wrong"})
        assert r.status_code == 401 and r.json()["error"]["code"] == "bad_credentials"
        fam = await new_family(env)
        assert (await env.client.get("/api/pro/me", headers=fam["h"])).status_code == 401  # токен родственника
        assert (await env.client.get("/api/family", headers=adm)).status_code == 401  # токен сотрудника
        # Telegram без аккаунта — {ok: false}
        r = await env.client.post("/api/pro/login/telegram", json={"init_data": init_data(env, 5555)})
        assert r.json() == {"ok": False}

    async def test_reset_and_change_password(self, env: Env) -> None:
        adm = await admin(env)
        clin = await clinic(env, adm)
        doc = await doctor(env, clin)
        r = await env.client.post(f"/api/pro/staff/{doc['staff']['id']}/reset-password", headers=clin["h"])
        new = r.json()["password"]
        h = await login(env, "nevrolog1", new)
        r = await env.client.post("/api/pro/me/password", json={"old_password": new, "new_password": "my-secret-1"},
                                  headers=h)
        assert r.status_code == 204
        await login(env, "nevrolog1", "my-secret-1")


class TestDoctorCabinet:
    async def test_patient_card_prescription_appointment_file(self, env: Env) -> None:
        adm = await admin(env)
        clin = await clinic(env, adm)
        doc = await doctor(env, clin)
        pat = await patient(env, doc)
        fid = pat["fid"]
        r = await env.client.get("/api/pro/patients", headers=doc["h"])
        assert [x["elder_name"] for x in r.json()] == ["Сәуле Әбенқызы"]
        assert r.json()[0]["doctor_name"] == "Ахметова Г."
        r = await env.client.put(f"/api/pro/patients/{fid}/card", json={
            "birth_year": 1946, "diagnosis": "Альцгеймер", "allergies": "пенициллин"}, headers=doc["h"])
        assert r.status_code == 200 and r.json()["allergies"] == "пенициллин"
        # лекарство → задачи в расписании семьи
        r = await env.client.post(f"/api/pro/patients/{fid}/prescriptions", json={
            "drug": "Мемантин", "dose": "10 мг", "times": ["21:00", "09:00"], "days": 30,
            "instructions": "после еды", "to_buy": True}, headers=doc["h"])
        assert r.status_code == 200, r.text
        rx = r.json()
        assert rx["times"] == ["09:00", "21:00"] and len(rx["task_ids"]) == 2 and rx["doctor_name"] == "Ахметова Г."
        tasks = (await env.client.get("/api/tasks", headers=pat["rel"])).json()
        assert {(t["title"], t["time"], t["type"]) for t in tasks} == {("Мемантин 10 мг", "09:00", "med"),
                                                                       ("Мемантин 10 мг", "21:00", "med")}
        # запись на приём → задача-встреча за 2 часа
        at = (env.clock.now + timedelta(days=2)).replace(hour=10, minute=0)  # 15:00 в Алматы
        r = await env.client.post(f"/api/pro/patients/{fid}/appointments", json={
            "kind": "referral", "title": "МРТ головного мозга", "place": "каб. 12", "at": at.isoformat()},
            headers=doc["h"])
        assert r.status_code == 200, r.text
        appt = r.json()
        tasks = (await env.client.get("/api/tasks", headers=pat["rel"])).json()
        meet = next(t for t in tasks if t["type"] == "meeting")
        assert meet["time"] == "13:00" and meet["repeat"]["type"] == "once"
        # анализ PDF
        r = await env.client.post(f"/api/pro/patients/{fid}/files", data={"title": "ОАК", "kind": "analysis"},
                                  files={"file": ("a.pdf", PDF, "application/pdf")}, headers=doc["h"])
        assert r.status_code == 200 and r.json()["mime"] == "application/pdf"
        r = await env.client.post(f"/api/pro/patients/{fid}/files", data={"title": "x"},
                                  files={"file": ("a.html", b"<html>", "text/html")}, headers=doc["h"])
        assert r.status_code == 415
        # родственник видит всё в разделе «Врач»
        care = (await env.client.get("/api/care", headers=pat["rel"])).json()
        assert care["clinics"][0]["name"] == "Поликлиника №12"
        assert care["doctors"][0]["name"] == "Ахметова Г."
        assert care["card"]["diagnosis"] == "Альцгеймер"
        assert care["to_buy"][0]["drug"] == "Мемантин"
        assert care["appointments"][0]["title"] == "МРТ головного мозга"
        assert care["files"][0]["title"] == "ОАК"
        r = await env.client.post(f"/api/care/prescriptions/{rx['id']}/bought", headers=pat["rel"])
        assert r.json()["bought_by"] == "Айгүл"
        assert (await env.client.get("/api/care", headers=pat["rel"])).json()["to_buy"] == []
        # родные тоже кладут анализы, удалить документ врача не могут
        r = await env.client.post("/api/care/files", data={"title": "Анализ из лаборатории"},
                                  files={"file": ("p.jpg", JPEG, "image/jpeg")}, headers=pat["rel"])
        assert r.status_code == 200 and r.json()["author"] == "Айгүл"
        doc_file = care["files"][0]["id"]
        assert (await env.client.delete(f"/api/care/files/{doc_file}", headers=pat["rel"])).status_code == 404
        # сообщения родным в Telegram/почту поставлены в очередь (у родственника нет Telegram — без отправки)
        # отмена лекарства выключает напоминания
        r = await env.client.patch(f"/api/pro/prescriptions/{rx['id']}", json={"active": False}, headers=doc["h"])
        assert r.json()["active"] is False
        tasks = (await env.client.get("/api/tasks", headers=pat["rel"])).json()
        assert all(not t["active"] for t in tasks if t["type"] == "med")
        r = await env.client.patch(f"/api/pro/appointments/{appt['id']}", json={"status": "canceled"},
                                   headers=doc["h"])
        assert r.json()["status"] == "canceled"
        full = (await env.client.get(f"/api/pro/patients/{fid}", headers=doc["h"])).json()
        assert len(full["adherence"]) == 7 and full["relatives"][0]["phone"] == "+77011234567"
        actions = {r.action for r in await sql("SELECT action FROM audit_log WHERE actor_type = 'staff'")}
        assert {"patient.create", "prescription.create", "appointment.create", "medfile.create"} <= actions

    async def test_prescription_course_ends(self, env: Env) -> None:
        from .test_api import tick

        adm = await admin(env)
        doc = await doctor(env, await clinic(env, adm))
        pat = await patient(env, doc)
        r = await env.client.post(f"/api/pro/patients/{pat['fid']}/prescriptions", json={
            "drug": "Витамин D", "times": ["10:00"], "days": 2}, headers=doc["h"])
        rx = r.json()
        assert rx["end_date"] == (env.clock.now.date() + timedelta(days=1)).isoformat()
        env.clock.advance(days=3)
        await tick(env)
        tasks = (await env.client.get("/api/tasks", headers=pat["rel"])).json()
        assert [t["active"] for t in tasks] == [False]
        care = (await env.client.get("/api/care", headers=pat["rel"])).json()
        assert care["prescriptions"][0]["active"] is False

    async def test_other_clinic_cannot_see_patient(self, env: Env, migrated_db: str) -> None:
        adm = await admin(env)
        doc_a = await doctor(env, await clinic(env, adm, "Клиника А", "clinica"), "doca")
        doc_b = await doctor(env, await clinic(env, adm, "Клиника Б", "clinicb"), "docb")
        pat = await patient(env, doc_a)
        fid = pat["fid"]
        assert (await env.client.get("/api/pro/patients", headers=doc_b["h"])).json() == []
        for method, url, body in [
            ("GET", f"/api/pro/patients/{fid}", None),
            ("PUT", f"/api/pro/patients/{fid}/card", {"diagnosis": "x"}),
            ("POST", f"/api/pro/patients/{fid}/prescriptions", {"drug": "x", "times": ["09:00"]}),
        ]:
            r = await env.client.request(method, url, json=body, headers=doc_b["h"])
            assert r.status_code == 404, (url, r.text)
        rx = (await env.client.post(f"/api/pro/patients/{fid}/prescriptions",
                                    json={"drug": "x", "times": ["09:00"]}, headers=doc_a["h"])).json()
        assert (await env.client.patch(f"/api/pro/prescriptions/{rx['id']}", json={"active": False},
                                       headers=doc_b["h"])).status_code == 404
        # чужая семья (не пациент) недоступна даже своей поликлинике
        await new_family(env, "Чужой")
        other_id = (await sql("SELECT id FROM families WHERE elder_name = 'Чужой'"))[0].id
        assert (await env.client.get(f"/api/pro/patients/{other_id}", headers=doc_a["h"])).status_code == 404
        # RLS: под app.clinic_id второй поликлиники строк пациента не видно
        cid_b = (await sql("SELECT id FROM clinics WHERE name = 'Клиника Б'"))[0].id
        engine = create_async_engine(migrated_db)
        async with engine.begin() as conn:
            await conn.execute(text("SELECT set_config('app.clinic_id', :c, true)"), {"c": str(cid_b)})
            for table in ("clinic_patients", "patient_cards", "prescriptions", "families", "tasks"):
                assert (await conn.execute(text(f"SELECT count(*) FROM {table}"))).scalar() == 0, table  # noqa: S608
        await engine.dispose()

    async def test_attach_existing_family_by_code(self, env: Env) -> None:
        adm = await admin(env)
        doc = await doctor(env, await clinic(env, adm))
        fam = await new_family(env, "Бақыт ата")
        r = await env.client.post("/api/pro/patients/attach", json={"code": "ZZZZZZ"}, headers=doc["h"])
        assert r.status_code == 404
        r = await env.client.post("/api/pro/patients/attach", json={"code": fam["code"]}, headers=doc["h"])
        assert r.status_code == 200, r.text
        assert r.json()["patient"]["elder_name"] == "Бақыт ата"
        r = await env.client.post("/api/pro/patients/attach", json={"code": fam["code"]}, headers=doc["h"])
        assert r.status_code == 409
        assert (await env.client.get("/api/care", headers=fam["h"])).json()["clinics"][0]["name"] == "Поликлиника №12"
        # открепить: данные семьи остаются, врач доступ теряет
        fid = (await env.client.get("/api/pro/patients", headers=doc["h"])).json()[0]["family_id"]
        assert (await env.client.delete(f"/api/pro/patients/{fid}", headers=doc["h"])).status_code == 204
        assert (await env.client.get(f"/api/pro/patients/{fid}", headers=doc["h"])).status_code == 404
        assert (await env.client.get("/api/family", headers=fam["h"])).status_code == 200

    async def test_admin_sees_every_clinic(self, env: Env) -> None:
        adm = await admin(env)
        doc = await doctor(env, await clinic(env, adm))
        pat = await patient(env, doc)
        r = await env.client.get("/api/pro/patients", headers=adm)
        assert [x["family_id"] for x in r.json()] == [pat["fid"]]
        assert (await env.client.get(f"/api/pro/patients/{pat['fid']}", headers=adm)).status_code == 200
        r = await env.client.get("/api/pro/staff", headers=adm)
        assert {x["role"] for x in r.json()} == {"admin", "clinic", "doctor"}


class TestVolunteers:
    async def _setup(self, env: Env) -> tuple[dict[str, str], dict[str, Any], dict[str, Any], dict[str, str]]:
        adm = await admin(env)
        clin = await clinic(env, adm)
        doc = await doctor(env, clin)
        pat = await patient(env, doc)
        clinics = (await env.client.get("/api/pro/clinics/public")).json()["clinics"]
        r = await env.client.post("/api/pro/volunteers/signup", json={
            "name": "Дана Студентова", "login": "dana", "password": "dana-pass-1", "phone": "+77770001122",
            "district": "Алмалинский", "clinic_id": clinics[0]["id"], "about": "студентка КазНМУ", "consent": True})
        assert r.status_code == 200, r.text
        assert r.json()["staff"]["status"] == "pending"
        return adm, clin, pat, H(r.json()["token"])

    async def test_full_flow_to_certificate(self, env: Env) -> None:
        _, clin, pat, vol = await self._setup(env)
        # семья просит помощи
        r = await env.client.post("/api/volunteers/requests", json={
            "district": "Алмалинский", "kinds": ["walk", "company"], "note": "по будням после обеда"},
            headers=pat["rel"])
        req = r.json()
        # волонтёр видит просьбу без имени и адреса, но до проверки предложить не может
        lst = (await env.client.get("/api/pro/volunteer/requests", headers=vol)).json()
        assert lst[0]["district"] == "Алмалинский" and "Сәуле" not in str(lst)
        r = await env.client.post(f"/api/pro/volunteer/requests/{req['id']}/offer", json={}, headers=vol)
        assert r.status_code == 403 and r.json()["error"]["code"] == "volunteer_not_verified"
        # поликлиника проверяет волонтёра
        pending = (await env.client.get("/api/pro/staff?role=volunteer&status=pending", headers=clin["h"])).json()
        assert [x["name"] for x in pending] == ["Дана Студентова"]
        r = await env.client.post(f"/api/pro/staff/{pending[0]['id']}/verify", json={"action": "approve"},
                                  headers=clin["h"])
        assert r.json()["status"] == "active"
        r = await env.client.post(f"/api/pro/volunteer/requests/{req['id']}/offer",
                                  json={"message": "Могу гулять по вторникам"}, headers=vol)
        assert r.status_code == 200, r.text
        assert r.json()["elder"] is None  # до согласия семьи — ничего о близком
        assert (await env.client.post(f"/api/pro/volunteer/requests/{req['id']}/offer", json={},
                                      headers=vol)).status_code == 409
        # семья видит волонтёра без телефона, соглашается
        fv = (await env.client.get("/api/volunteers", headers=pat["rel"])).json()
        link = fv["links"][0]
        assert link["volunteer"]["verified"] is True and link["volunteer"]["phone"] is None
        fv = (await env.client.post(f"/api/volunteers/links/{link['id']}", json={"action": "accept"},
                                    headers=pat["rel"])).json()
        assert fv["links"][0]["volunteer"]["phone"] == "+77770001122"
        assert fv["requests"][0]["status"] == "matched"
        # теперь волонтёр видит имя, телефоны родных; медкарты нет
        links = (await env.client.get("/api/pro/volunteer/links", headers=vol)).json()
        elder = links[0]["elder"]
        assert elder["elder_name"] == "Сәуле Әбенқызы" and elder["relatives"][0]["phone"] == "+77011234567"
        assert "Альцгеймер" not in str(links)
        # 30 дней визитов: семья подтверждает часть, остальные засчитываются через 3 дня
        for day in range(30):
            r = await env.client.post(f"/api/pro/volunteer/links/{link['id']}/visits", json={"note": "гуляли"},
                                      headers=vol)
            assert r.status_code == 200, r.text
            if day == 0:
                assert (await env.client.post(f"/api/pro/volunteer/links/{link['id']}/visits", json={},
                                              headers=vol)).status_code == 409
                r = await env.client.post(f"/api/volunteers/visits/{r.json()['id']}", json={"action": "confirm"},
                                          headers=pat["rel"])
                assert r.json()["counted"] is True
            env.clock.advance(days=1)
        prog = (await env.client.get("/api/pro/volunteer/progress", headers=vol)).json()
        assert prog["confirmed_days"] == 28 and prog["pending_days"] == 2 and not prog["can_issue"]
        r = await env.client.post("/api/pro/volunteer/certificates", headers=vol)
        assert r.status_code == 400 and r.json()["error"]["code"] == "not_enough_days"
        env.clock.advance(days=3)
        prog = (await env.client.get("/api/pro/volunteer/progress", headers=vol)).json()
        assert prog["confirmed_days"] == 30 and prog["can_issue"]
        cert = (await env.client.post("/api/pro/volunteer/certificates", headers=vol)).json()
        assert cert["days"] == 30 and cert["clinic_name"] == "Поликлиника №12"
        pub = await env.client.get(f"/api/certificates/{cert['code']}")
        assert pub.status_code == 200 and pub.json()["volunteer_name"] == "Дана Студентова" and pub.json()["valid"]
        assert "Сәуле" not in pub.text
        assert (await env.client.get("/api/certificates/AAAAAAAAAA")).status_code == 404
        # следующий сертификат — только за новые 30 дней
        prog = (await env.client.get("/api/pro/volunteer/progress", headers=vol)).json()
        assert prog["confirmed_days"] == 0 and len(prog["certificates"]) == 1
        # семья завершает связь — доступ закрыт
        await env.client.post(f"/api/volunteers/links/{link['id']}", json={"action": "end"}, headers=pat["rel"])
        links = (await env.client.get("/api/pro/volunteer/links", headers=vol)).json()
        assert links[0]["elder"] is None
        assert (await env.client.post(f"/api/pro/volunteer/links/{link['id']}/visits", json={},
                                      headers=vol)).status_code == 404

    async def test_volunteer_cannot_reach_patient_api(self, env: Env, migrated_db: str) -> None:
        _, _, pat, vol = await self._setup(env)
        assert (await env.client.get("/api/pro/patients", headers=vol)).status_code == 403
        assert (await env.client.get(f"/api/pro/patients/{pat['fid']}", headers=vol)).status_code == 403
        assert (await env.client.get("/api/pro/staff", headers=vol)).status_code == 403
        vid = (await sql("SELECT id FROM staff WHERE login = 'dana'"))[0].id
        engine = create_async_engine(migrated_db)
        async with engine.begin() as conn:
            await conn.execute(text("SELECT set_config('app.volunteer_id', :v, true)"), {"v": str(vid)})
            for table in ("families", "relatives", "patient_cards", "prescriptions", "tasks", "clinic_patients"):
                assert (await conn.execute(text(f"SELECT count(*) FROM {table}"))).scalar() == 0, table  # noqa: S608
            assert (await conn.execute(text("SELECT count(*) FROM staff"))).scalar() == 1
        await engine.dispose()

    async def test_family_declines(self, env: Env) -> None:
        _, clin, pat, vol = await self._setup(env)
        vid = (await env.client.get("/api/pro/me", headers=vol)).json()["id"]
        await env.client.post(f"/api/pro/staff/{vid}/verify", json={"action": "approve"}, headers=clin["h"])
        req = (await env.client.post("/api/volunteers/requests", json={"district": "Алмалинский", "kinds": ["shopping"]},
                                     headers=pat["rel"])).json()
        await env.client.post(f"/api/pro/volunteer/requests/{req['id']}/offer", json={}, headers=vol)
        link = (await env.client.get("/api/volunteers", headers=pat["rel"])).json()["links"][0]
        fv = (await env.client.post(f"/api/volunteers/links/{link['id']}", json={"action": "decline"},
                                    headers=pat["rel"])).json()
        assert fv["links"][0]["status"] == "declined"
        assert (await env.client.get("/api/pro/volunteer/links", headers=vol)).json()[0]["elder"] is None
        # заблокированный волонтёр не входит
        await env.client.post(f"/api/pro/staff/{vid}/verify", json={"action": "block"}, headers=clin["h"])
        assert (await env.client.get("/api/pro/me", headers=vol)).status_code == 401
