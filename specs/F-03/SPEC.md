# F-03 — ฐานข้อมูลของแอป: ตาราง, migration และข้อมูลจำลอง

Issue: #3 · Milestone: M1 แกนหลัก · ขึ้นกับ: F-01 (merge แล้ว)

## 1. เป้าหมาย

สร้างฐานข้อมูล PostgreSQL ของแอปตาม data model ใน `specs/TECH.md` ข้อ 3 พร้อม migration และข้อมูลจำลอง
เพื่อให้ F-04 (ล็อกอิน), F-06 (approval log), F-07 (Board MCP) และ F-08 (บอร์ด) มีที่เก็บข้อมูล

ฐานข้อมูลนี้เก็บแค่ผู้ใช้ สิทธิ์ และบอร์ด ประวัติแชตและ memory ยังอยู่ใน volume ของ Hermes แต่ละห้องเหมือนเดิม

## 2. แบ่งเป็น 2 PR

| PR | เนื้อหา | ทำไมแยก |
| --- | --- | --- |
| A | PostgreSQL ใน compose และให้ `init_tenants.py` สุ่ม secret ของแอป | เป็นงาน deploy ล้วน ๆ ทดสอบได้ด้วย `docker compose` เหมือนงานที่ผ่านมา |
| B | โค้ดใน `apps/api/`: ตาราง, migration, การเข้ารหัส, seed และ test ที่รันกับ PostgreSQL จริงใน CI | เป็นโค้ด Python ชุดแรกของ backend ต้องมีสมาธิกับตัวโค้ด |

PR A ใช้ `Refs #3` ส่วน PR B ใช้ `Closes #3`

## 3. การตัดสินใจ

| เรื่อง | เลือก | เหตุผล |
| --- | --- | --- |
| ORM | SQLAlchemy 2.1 | ใช้คู่กับ FastAPI ได้ดี เขียนตารางเป็น class ของ Python |
| Migration | Alembic | เครื่องมือมาตรฐานของ SQLAlchemy ตามที่ issue ระบุ |
| Driver | psycopg 3 | driver ของ PostgreSQL ที่ SQLAlchemy แนะนำ |
| รหัสผ่านผู้ใช้ | argon2 (`argon2-cffi`) | hash แบบช้าโดยตั้งใจ ทนการเดารหัส ย้อนกลับไม่ได้ |
| `hermes_key` | เข้ารหัสด้วย Fernet (`cryptography`) ใช้ `APP_ENCRYPTION_KEY` | backend ต้องเอา key กลับมาใช้เรียก Hermes จึงต้องถอดรหัสได้ |
| `mcp_token` | SHA-256 | token สุ่มยาว 32 byte เดาไม่ได้อยู่แล้ว เก็บแค่ hash ก็พอ เพราะแค่ต้องเทียบว่าตรงกันไหม |
| ชื่อตารางผู้ใช้ | `app_user` | `user` เป็นคำสงวนของ PostgreSQL |
| รหัสห้อง | เพิ่มคอลัมน์ `tenant.slug` (`dev`, `admin`, `owner`) | ใช้ใน URL ของ API (`/tenants/{tenant}/...`) และตรงกับชื่อ container |
| สถานะการ์ด | `new`, `in_progress`, `done` | ตาม US-5 ใน `specs/PRODUCT.md` |
| รหัสผ่านของ user จำลอง | ใช้ `SEED_USER_PASSWORD` ใน `.env` ร่วมกันทุกคน | seed ไม่ต้องพิมพ์รหัสผ่านออกหน้าจอ |
| รัน migration และ seed จากไหน | จากเครื่องคุณ ต่อ PostgreSQL ที่ `127.0.0.1:5432` | container ของ backend จะมาใน F-04 ตอนนั้นค่อยตั้ง `DATABASE_URL` ของ container แยก |
| รัน migration, seed และ test จากไหน | ใน container `api-tools` (Linux) ผ่าน `docker compose run` | Windows (Smart App Control) บล็อก DLL ของ SQLAlchemy ตอนรันบนเครื่อง และ library อื่นก็มี DLL แบบเดียวกัน · image เดียวกันจะใช้เป็น backend ใน F-04 |

## 4. ตาราง

| ตาราง | คอลัมน์ | ข้อบังคับ |
| --- | --- | --- |
| `tenant` | id, slug, name, hermes_url, hermes_key_encrypted, created_at | slug ไม่ซ้ำ |
| `app_user` | id, username, display_name, password_hash, is_admin, created_at | username ไม่ซ้ำ |
| `membership` | user_id, tenant_id, created_at | primary key คือ (user_id, tenant_id) · ลบ user หรือ tenant แล้ว membership หายตาม |
| `chat_session` | id, tenant_id, user_id, hermes_session_id, title, created_at | (tenant_id, hermes_session_id) ไม่ซ้ำ |
| `task_card` | id, from_tenant_id, to_tenant_id, title, body, status, created_by_user_id, created_via, created_at, updated_at | from ≠ to · status อยู่ในชุด 3 ค่า · created_via เป็น `web` หรือ `agent` |
| `task_comment` | id, card_id, tenant_id, author, body, created_at | ลบการ์ดแล้ว comment หายตาม |
| `approval_log` | id, tenant_id, user_id, run_id, request_id, choice, at | choice เป็น `once`, `session`, `always` หรือ `deny` |
| `mcp_token` | id, tenant_id, token_hash, created_at, revoked_at | token_hash ไม่ซ้ำ |

## 5. PR A: ไฟล์ที่สร้างหรือแก้

| ไฟล์ | ใหม่หรือแก้ | ทำอะไร |
| --- | --- | --- |
| `specs/F-03/SPEC.md` | ใหม่ | เอกสารนี้ |
| `deploy/docker-compose.yml` | แก้ | เพิ่ม service `db` (postgres:16) · volume `postgres-data` · network `net-app` · port `127.0.0.1:5432` |
| `.env.example` | แก้ | `DATABASE_URL` ชี้ `127.0.0.1` แบบที่ SQLAlchemy ใช้ · เพิ่ม `SEED_USER_PASSWORD` |
| `deploy/scripts/init_tenants.py` | แก้ | สุ่ม `POSTGRES_PASSWORD`, `APP_SECRET_KEY`, `APP_ENCRYPTION_KEY`, `SEED_USER_PASSWORD` ถ้ายังเป็น `change-me` และสร้าง `DATABASE_URL` ให้ตรงกับรหัสผ่าน |
| `tests/test_compose.py` | แก้ | ตรวจ service `db` และการสุ่ม secret ของแอป |
| `deploy/README.md` | แก้ | อธิบาย PostgreSQL และคำสั่งต่อเข้า DB |

## 6. PR B: ไฟล์ที่สร้างหรือแก้

| ไฟล์ | ใหม่หรือแก้ | ทำอะไร |
| --- | --- | --- |
| `apps/api/requirements.txt` | ใหม่ | library ที่ backend ใช้ พร้อมเลขรุ่น |
| `apps/api/Dockerfile` | ใหม่ | image ของ backend: Python 3.12 + library ทั้งหมด |
| `deploy/docker-compose.yml` | แก้ | เพิ่ม service `api-tools` (profile `tools`) อยู่ใน `net-app` เท่านั้น ใช้รัน migration, seed และ test |
| `tests/test_compose.py` | แก้ | ตรวจว่า `api-tools` ไม่เปิดตอน `up` อยู่แค่ `net-app` และไม่มีรหัสผ่านในไฟล์ |
| `requirements-dev.txt` | แก้ | ดึง `apps/api/requirements.txt` เข้ามาด้วย |
| `pyproject.toml` | แก้ | ให้ pytest หา test ใน `apps/api/tests` และ import `app` ได้ |
| `apps/api/app/__init__.py` | ใหม่ | ทำให้ `app` เป็น package |
| `apps/api/app/config.py` | ใหม่ | อ่านค่าจาก environment หรือ `.env` ที่ root |
| `apps/api/app/security.py` | ใหม่ | hash รหัสผ่าน, เข้ารหัสและถอดรหัส `hermes_key`, hash `mcp_token` |
| `apps/api/app/models.py` | ใหม่ | ตารางทั้ง 8 ตารางเป็น class |
| `apps/api/app/db.py` | ใหม่ | สร้างการเชื่อมต่อ DB |
| `apps/api/alembic.ini` | ใหม่ | ตั้งค่า Alembic |
| `apps/api/migrations/env.py` | ใหม่ | บอก Alembic ว่าต่อ DB ไหนและใช้ตารางจากไหน |
| `apps/api/migrations/script.py.mako` | ใหม่ | template ของไฟล์ migration |
| `apps/api/migrations/versions/0001_initial_schema.py` | ใหม่ | migration แรก: สร้างตารางทั้งหมด |
| `apps/api/app/seed.py` | ใหม่ | ข้อมูลจำลอง: 3 ห้อง, user ห้องละ 1 คน และ admin 1 คน · รันซ้ำได้ ไม่สร้างซ้ำ |
| `apps/api/tests/conftest.py` | ใหม่ | สร้าง DB ทดสอบที่ว่างเปล่าให้ test แต่ละไฟล์ |
| `apps/api/tests/test_security.py` | ใหม่ | test การ hash และการเข้ารหัส |
| `apps/api/tests/test_migration.py` | ใหม่ | migration รันบน DB ว่างได้ ย้อนกลับได้ และตรงกับ `models.py` |
| `apps/api/tests/test_seed.py` | ใหม่ | seed สร้างข้อมูลครบ รันซ้ำไม่ซ้ำ และไม่มี key เป็น plain text |
| `.github/workflows/ci.yml` | แก้ | job `test` เปิด PostgreSQL ให้ test ใช้ |
| `apps/api/README.md` | ใหม่ | วิธีรัน migration, seed และ test |
| `AGENTS.md` | แก้ | เพิ่มคำสั่ง migration และ seed ในตารางคำสั่ง |
| `specs/TECH.md` | แก้ | อัปเดต data model ตามข้อ 4 และเพิ่ม AD-7 |

## 7. Acceptance criteria

1. [ ] `docker compose up -d` เปิด `db` ได้ และ healthcheck ขึ้น `healthy` (PR A)
2. [ ] `init_tenants.py` สุ่ม secret ของแอปครบ รันซ้ำแล้วไม่เปลี่ยน และ `DATABASE_URL` ใช้รหัสผ่านเดียวกับ `POSTGRES_PASSWORD` (PR A)
3. [ ] `alembic upgrade head` รันบน DB ว่างได้โดยไม่มี error และ `alembic downgrade base` ย้อนกลับได้ (PR B)
4. [ ] seed สร้าง 3 tenant, user ตัวอย่างห้องละ 1 คน และ admin 1 คน · รันซ้ำแล้วจำนวนเท่าเดิม (PR B)
5. [ ] ใน DB ไม่มี `hermes_key`, `mcp_token` หรือรหัสผ่านที่เป็น plain text มี test ตรวจ (PR B)
6. [ ] test ที่ต่อ DB รันกับ PostgreSQL จริงใน CI ไม่ถูกข้าม (PR B)
7. [ ] CI ผ่านทั้ง 2 PR

## 8. ความเสี่ยง

- ถ้าเครื่องคุณมีโปรแกรมอื่นใช้ port 5432 อยู่ `db` จะเปิดไม่ขึ้น ต้องเปลี่ยน port ใน compose และ `DATABASE_URL`
- PostgreSQL อ่าน `POSTGRES_PASSWORD` แค่ตอนสร้าง volume ครั้งแรก ถ้าเปลี่ยนรหัสภายหลังต้องลบ volume `postgres-data`
- ถ้า `APP_ENCRYPTION_KEY` หาย จะถอดรหัส `hermes_key` ใน DB ไม่ได้ ต้องรัน seed ใหม่
- test ที่ต่อ DB บนเครื่องคุณต้องเปิด `db` ไว้ก่อน ถ้าไม่ได้เปิด test จะข้ามพร้อมบอกเหตุผล แต่ใน CI จะไม่ข้ามเด็ดขาด
- test ของ `apps/api` รันบน Windows โดยตรงไม่ได้ (โดนบล็อกตอน import) ต้องรันใน `api-tools` ส่วน test ใน `tests/` ยังรันบนเครื่องได้
- test ที่ต่อ DB ต้องเปิด `db` ไว้ก่อน ถ้าไม่ได้เปิด test จะข้ามพร้อมบอกเหตุผล แต่ใน CI จะไม่ข้ามเด็ดขาด
