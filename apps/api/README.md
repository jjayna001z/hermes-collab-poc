# apps/api — backend ของ Hermes Collab

FastAPI ที่ทำหน้าที่ล็อกอินและตรวจสิทธิ์เข้าห้อง (F-04) และส่งแชตไปที่ Hermes ของห้อง (F-05) บนฐานข้อมูลของแอป (F-03)
เบราว์เซอร์คุยกับ backend ตัวนี้ตัวเดียว และไม่เคยเห็น key ของ Hermes

```
apps/api/
  app/
    main.py       create_app(): รวม router ทั้งหมด
    routes/       auth.py (/auth), me.py (/me), tenants.py (/tenants/{tenant}), chat.py (แชตในห้อง)
    hermes.py     เรียก Hermes ของห้อง: ถอดรหัส key, session, ประวัติ, run และ stream
    deps.py       DB session, หา user จาก cookie (401), ตรวจ membership (403)
    auth.py       ล็อกอิน, สร้าง หา และลบ session
    config.py     อ่านค่าจาก environment หรือ .env ที่ root
    security.py   hash รหัสผ่าน, เข้ารหัส hermes_key, hash token
    models.py     ตารางทั้งหมด
    db.py         การเชื่อมต่อ DB
    seed.py       ข้อมูลจำลอง
  migrations/     Alembic: env.py, template และ versions/
  tests/          test ที่รันกับ PostgreSQL จริง และ Hermes ปลอม (fake_hermes.py)
  alembic.ini
  Dockerfile      image ของ backend (ใช้กับ service api และ api-tools)
  requirements.txt
```

## รันที่ไหน

ทุกคำสั่งของ backend รันใน container (Linux) ไม่ได้รันบน Windows โดยตรง
เพราะ Smart App Control ของ Windows บล็อก DLL ของ SQLAlchemy และ library อื่น

- `api` คือ backend ที่เปิดค้างไว้ที่ `127.0.0.1:8000` เปิดพร้อม `DC up -d`
- `api-tools` ใช้รันคำสั่งครั้งเดียว เช่น migration, seed และ test แล้วปิดไป

container mount repo ไว้ที่ `/repo` แก้โค้ดใน VS Code แล้วรันได้เลย ไม่ต้อง build ใหม่
build ใหม่เฉพาะตอนแก้ `requirements.txt` หรือ `Dockerfile`

คำสั่งด้านล่างใช้ `DC` แทน `docker compose --env-file .env -f deploy/docker-compose.yml`
ตั้งชื่อย่อใน cmd ได้ด้วย `doskey DC=docker compose --env-file .env -f deploy/docker-compose.yml $*`

## ก่อนเริ่ม

```
python deploy/scripts/init_tenants.py
DC up -d db
DC build api-tools
```

## คำสั่ง

รันจาก root ของ repo

| งาน | คำสั่ง |
| --- | --- |
| สร้างหรืออัปเดตตารางให้ล่าสุด | `DC run --rm api-tools python -m alembic -c apps/api/alembic.ini upgrade head` |
| ตรวจว่าตารางตรงกับ `models.py` | `DC run --rm api-tools python -m alembic -c apps/api/alembic.ini check` |
| ย้อนกลับทั้งหมด (ลบทุกตาราง) | `DC run --rm api-tools python -m alembic -c apps/api/alembic.ini downgrade base` |
| ใส่ข้อมูลจำลอง | `DC run --rm -w /repo/apps/api api-tools python -m app.seed` |
| test ทั้งหมด | `DC run --rm api-tools python -m pytest` |
| เปิด backend (migrate ให้ล่าสุดก่อนเปิดเอง) | `DC up -d api` |
| ดู log ของ backend | `docker logs -f app-api` |
| ปิด backend | `DC stop api` |
| ดูตารางใน DB | `docker exec -it app-db psql -U hermes -d hermes_collab -c "\dt"` |

## ลองใช้ API

เปิด http://localhost:8000/docs แล้วกดที่ endpoint → **Try it out** → **Execute**
เบราว์เซอร์จะเก็บ cookie หลังล็อกอินและส่งไปกับคำขอถัดไปเอง

| Method | Path | ต้องล็อกอิน | ผลลัพธ์ |
| --- | --- | --- | --- |
| GET | `/health` | ไม่ | `{"status":"ok"}` |
| POST | `/auth/login` | ไม่ | 200 ข้อมูล user พร้อม cookie `hc_session` · ผิด: 401 |
| POST | `/auth/logout` | ไม่บังคับ | 204 |
| GET | `/auth/me` | ใช่ | ข้อมูล user |
| GET | `/me/tenants` | ใช่ | ห้องที่สังกัด |
| GET | `/tenants/{tenant}` | ใช่ + เป็นสมาชิก | ชื่อห้อง · ไม่ใช่สมาชิกหรือไม่มีห้องนี้: 403 |
| GET, POST | `/tenants/{tenant}/sessions` | ใช่ + เป็นสมาชิก | แชตของฉันในห้องนี้ / เปิดแชตใหม่ |
| GET | `/tenants/{tenant}/sessions/{id}/messages` | ใช่ + เป็นเจ้าของแชต | ประวัติแชตจาก Hermes |
| POST | `/tenants/{tenant}/sessions/{id}/messages` | ใช่ + เป็นเจ้าของแชต | body `{"text"}` คืน `{"run_id"}` |
| GET | `/tenants/{tenant}/runs/{run}/events` | ใช่ + เป็นเจ้าของ run | คำตอบแบบ SSE ทีละส่วน |

หน้า `/docs` แสดง `set-cookie` ไม่ได้ เพราะเบราว์เซอร์ไม่ให้ JavaScript อ่าน header นี้
ดู cookie ได้ที่ DevTools → Application → Cookies → `http://localhost:8000`

## backend คุยกับ Hermes ยังไง (F-05)

```
api ──link-dev──▶ hermes-dev:8642     (Authorization: Bearer <HERMES_DEV_KEY ที่ถอดรหัสจาก DB>)
    ──link-admin─▶ hermes-admin:8642
    ──link-owner─▶ hermes-owner:8642
```

- URL และ key ของแต่ละห้องอยู่ในตาราง `tenant` (key เข้ารหัสด้วย Fernet) seed ใส่ให้จาก `HERMES_<ห้อง>_URL` และ `_KEY` ใน `.env`
- `link-<ห้อง>` มีแค่ backend กับ Hermes ห้องนั้น sandbox ของ agent อยู่คนละวง จึงยิงหา backend ไม่ได้
- ประวัติแชตอยู่ใน Hermes ของห้อง DB ของแอปเก็บแค่ `chat_session` (แชตไหนของใคร) และ `chat_run` (คำตอบไหนของแชตไหน)
- แชตหรือ run ของคนอื่นได้ 404 · Hermes ไม่ตอบได้ 502 `Agent is not reachable`
- ดูว่าแชตไปอยู่ห้องไหน: `python deploy/scripts/count_sessions.py` นับ session ใน Hermes ของแต่ละห้อง

## เพิ่ม endpoint ของห้อง

endpoint ที่มี `{tenant}` ต้องอยู่ใน router ของ `app/routes/tenants.py` หรือ router ที่ไฟล์นั้น include เข้ามา (เช่น `chat.py`) router นั้นตรวจ membership ให้ทุก endpoint
`tests/test_tenant_access.py` ไล่ทุก route ในแอปที่มี `{tenant}` ถ้าวางไว้ที่อื่นแล้วลืมตรวจสิทธิ์ test จะ fail

## ข้อมูลจำลอง

| username | ห้อง | admin |
| --- | --- | --- |
| `somchai` | dev | |
| `suda` | admin | |
| `prasert` | owner | |
| `sysadmin` | — | ✓ |

ทุกคนใช้รหัสผ่าน `SEED_USER_PASSWORD` ใน `.env` และเป็นคนสมมติทั้งหมด รัน seed ซ้ำได้ ไม่สร้างซ้ำ
ทุกครั้งที่รัน seed จะเข้ารหัส `HERMES_<ห้อง>_KEY` จาก `.env` ใหม่

## เก็บ secret ยังไง

| ข้อมูล | วิธี | ย้อนกลับได้ไหม |
| --- | --- | --- |
| รหัสผ่านผู้ใช้ | argon2 | ไม่ได้ |
| `hermes_key` ของห้อง | Fernet ด้วย `APP_ENCRYPTION_KEY` | ได้ ถ้ามี key |
| `mcp_token` | SHA-256 | ไม่ได้ |
| token ใน cookie `hc_session` | SHA-256 (ตาราง `auth_session`) | ไม่ได้ |

ถ้า `APP_ENCRYPTION_KEY` หาย ให้ลบบรรทัดนั้นใน `.env` แล้วรัน init เพื่อสุ่มใหม่ จากนั้นรัน seed อีกรอบ

## เพิ่มหรือแก้ตาราง

1. แก้ `app/models.py`
2. `DC run --rm -w /repo/apps/api api-tools python -m alembic revision --autogenerate --rev-id <เลขถัดไป> -m "อธิบายสั้น ๆ"`
3. `python -m ruff format apps` แล้ว**เปิดไฟล์ที่ได้มาอ่านก่อนใช้ทุกครั้ง** Alembic เดาบางอย่างผิดได้ เช่น การเปลี่ยนชื่อคอลัมน์จะกลายเป็นลบแล้วสร้างใหม่
4. ถ้าแก้ models แล้วลืมสร้าง migration `test_migrations_match_the_models` จะ fail

## test

- test แต่ละตัวสร้าง DB ใหม่ชื่อ `test_<สุ่ม>` แล้วลบทิ้งเมื่อจบ ไม่แตะข้อมูลใน `hermes_collab`
- ถ้าไม่ได้เปิด `db` test ที่ต่อ DB จะขึ้นว่า skipped
- ใน CI (`CI=true`) ถ้าต่อ DB ไม่ได้ test จะ fail ทันที ไม่มีการข้ามเงียบ ๆ
- test ใน `tests/` ที่ root ยังรันบน Windows ได้ด้วย `python -m pytest tests`
