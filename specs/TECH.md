# TECH.md — Hermes Collaboration PoC

> Tech spec ระดับโปรเจกต์ อ่านคู่กับ `specs/PRODUCT.md`
> spec ราย issue อยู่ที่ `specs/<issue-id>/` และต้องไม่ขัดกับเอกสารนี้

## 1. สถาปัตยกรรม

```
Browser (Next.js)
    │  session cookie
    ▼
Backend API (FastAPI) ── ตรวจ membership แล้วเลือก container ของห้อง
    │  Bearer API_SERVER_KEY ของห้อง · network link-<ห้อง> (F-05)
    ▼
Hermes container ต่อห้อง (dev / admin / owner)
    │  network และ volume แยกกัน
    ├──▶ Sandbox ของห้อง (SSH) ── ที่ที่ agent รันคำสั่ง ไม่มี secret
    ├──▶ ผู้ให้บริการโมเดล (Claude ตอนพัฒนา, Qwen3 8B ภายหลัง)
    └──▶ Board MCP server ── token ผูกกับห้องเดียว
                │
                ▼
          PostgreSQL (user, membership, บอร์ด)
```

กติกาหลัก

- เบราว์เซอร์คุยกับ backend ตัวเดียว ไม่เคยเห็น key ของ Hermes
- ห้องต่าง ๆ ไม่มีทางคุยกันตรง ๆ งานข้ามห้องต้องผ่าน Board MCP server เท่านั้น
- ห้องต้นทางของทุกคำขอ MCP มาจาก `mcp_token` เสมอ ไม่ใช่จากค่าที่ agent ส่งมา

## 2. Component

| Component | หน้าที่ | ที่อยู่ใน repo |
| --- | --- | --- |
| Web app | Login, Workspace (แชต), Board, Admin | `apps/web/` |
| Backend API | auth, membership, proxy ไป Hermes, บอร์ด, admin | `apps/api/` |
| Board MCP server | tool สำหรับ agent ส่งงานข้ามห้อง | `services/board-mcp/` |
| Hermes (ต่อห้อง) | agent ประจำห้อง เปิด API server (dev `127.0.0.1:8642`, admin `:8643`, owner `:8644`) | template: `deploy/hermes/<tenant>/` · ของจริง: `deploy/data/<tenant>/` (ไม่ขึ้น Git) |
| Sandbox (ต่อห้อง) | ที่ที่ agent รันคำสั่ง อ่านเขียนไฟล์ และรันโค้ด ไม่มี secret ของ Hermes (AD-5) | `deploy/sandbox/` |
| PostgreSQL | ข้อมูลของแอป | `deploy/docker-compose.yml` |

## 3. Data model

ฐานข้อมูลของแอปเก็บแค่ผู้ใช้ สิทธิ์ session และบอร์ด ประวัติแชตและ memory อยู่ใน volume ของ Hermes แต่ละห้อง

| Entity | Field หลัก | หมายเหตุ |
| --- | --- | --- |
| `tenant` | id, slug, name, hermes_url, hermes_key_encrypted | 1 แถวต่อ 1 container · slug (`dev`, `admin`, `owner`) ใช้ใน URL · key เข้ารหัสด้วย Fernet |
| `app_user` | id, username, display_name, password_hash, is_admin | ชื่อตาราง `user` ใช้ไม่ได้ใน PostgreSQL · รหัสผ่าน hash ด้วย argon2 |
| `membership` | user_id, tenant_id | ผู้ใช้อยู่ได้หลายห้อง · ลบ user หรือ tenant แล้วหายตาม |
| `chat_session` | id, tenant_id, user_id, hermes_session_id, title | ชี้ไปยัง session ใน Hermes · ข้อความจริงอยู่ใน Hermes · title คือข้อความแรก 60 ตัวอักษร |
| `chat_run` | run_id, chat_session_id, created_at | 1 แถวต่อคำตอบ 1 ครั้ง · ใช้ตรวจว่าคนที่ขอ stream เป็นเจ้าของ run (F-05) |
| `task_card` | id, from_tenant_id, to_tenant_id, title, body, status, created_by_user_id, created_via | การ์ดบนบอร์ดกลาง · status: `new`, `in_progress`, `done` · created_via: `web` หรือ `agent` · from ≠ to |
| `task_comment` | id, card_id, tenant_id, author, body | การตอบกลับบนการ์ด |
| `approval_log` | id, tenant_id, user_id, run_id, request_id, choice, at | choice: `once`, `session`, `always`, `deny` |
| `mcp_token` | id, tenant_id, token_hash, revoked_at | เก็บแค่ SHA-256 ของ token |
| `auth_session` | id, user_id, token_hash, created_at, expires_at | 1 แถวต่อ 1 เบราว์เซอร์ที่ล็อกอิน · เก็บแค่ SHA-256 ของ token ใน cookie `hc_session` · อายุ 8 ชั่วโมง |

โค้ดอยู่ที่ `apps/api/app/models.py` และ migration อยู่ที่ `apps/api/migrations/versions/`

## 4. API ของ backend

ทุก endpoint ที่มี `{tenant}` ต้องอยู่ใน router `/tenants/{tenant}` ใน `apps/api/app/routes/tenants.py` ซึ่งตรวจ membership ให้ทั้ง router
ยังไม่ล็อกอินได้ 401 · ไม่ได้สังกัดห้องนั้นหรือห้องไม่มีอยู่ได้ 403 (F-04)
แชตและ run ของคนอื่นในห้องเดียวกันได้ 404 เหมือนไม่มีอยู่ (F-05)

| Method | Path | หน้าที่ | เรียก Hermes |
| --- | --- | --- | --- |
| POST | `/auth/login` | ล็อกอิน คืน session cookie | — |
| POST | `/auth/logout` | ออกจากระบบ ลบ session | — |
| GET | `/auth/me` | ข้อมูลผู้ใช้ที่ล็อกอินอยู่ | — |
| GET | `/tenants/{tenant}` | ชื่อห้อง (ไม่มี url หรือ key ของ Hermes) | — |
| GET | `/me/tenants` | ห้องที่ฉันเข้าได้ | — |
| GET, POST | `/tenants/{tenant}/sessions` | รายการแชต / เปิดแชตใหม่ | `/api/sessions` |
| GET | `/tenants/{tenant}/sessions/{id}/messages` | ประวัติแชต (เฉพาะข้อความของ user และ assistant) | `/api/sessions/{id}/messages` |
| POST | `/tenants/{tenant}/sessions/{id}/messages` | ส่งข้อความ คืน run_id | `POST /v1/runs` |
| GET | `/tenants/{tenant}/runs/{run}/events` | stream คำตอบ (SSE) | `/v1/runs/{run_id}/events` |
| POST | `/tenants/{tenant}/runs/{run}/approval` | อนุมัติหรือปฏิเสธ และบันทึก approval_log | `/v1/runs/{run_id}/approval` |
| GET | `/board` | การ์ดเข้าและออกของห้องที่ฉันอยู่ | — |
| PATCH | `/cards/{id}` | ย้ายสถานะการ์ด | — |
| POST | `/cards/{id}/comments` | ตอบกลับบนการ์ด | — |
| POST, PUT | `/admin/users`, `/admin/users/{id}/tenants` | เพิ่ม user และกำหนดห้อง | — |

## 5. MCP tools ของบอร์ด

| Tool | หน้าที่ |
| --- | --- |
| `create_task(to_tenant, title, body)` | ส่งงานไปห้องอื่น (ต้องผ่านการอนุมัติของคน) |
| `list_my_tasks(status?)` | ดูงานที่ส่งเข้าหรือส่งออกจากห้องตัวเอง |
| `comment_task(card_id, body)` | ตอบกลับบนการ์ด |
| `update_task_status(card_id, status)` | ย้ายสถานะการ์ด |

## 6. Tech stack

| ส่วน | ที่ใช้ |
| --- | --- |
| Frontend | Next.js + Tailwind |
| Backend | FastAPI (Python 3.12) |
| Board MCP server | Python MCP SDK |
| Database | PostgreSQL |
| Agent runtime | Hermes Agent 1 container ต่อ tenant |
| โมเดล | ช่วงพัฒนา: Claude subscription ผ่าน setup-token (`ANTHROPIC_TOKEN` ใน `.env` ของห้อง, AD-6) · ภายหลัง: Qwen3 8B ผ่าน Ollama (context อย่างน้อย 64K) โดยแก้แค่ config |
| Deploy | Docker Compose บนเครื่องเดียว |
| Repo + CI | GitHub + GitHub Actions (job: `lint`, `test`, `secret-scan`) |

## 7. ความปลอดภัย

- ห้าม commit `.env`, key, token หรือไฟล์ credential ทุกชนิด ใช้ `.env.example` แทน
- `hermes_key` และ `mcp_token` เก็บแบบเข้ารหัสหรือ hash เท่านั้น
- รหัสผ่านเก็บเป็น hash (bcrypt หรือ argon2)
- action ที่ต้องให้คนอนุมัติ: `create_task`, การส่งอะไรออกนอกระบบ, การแก้ข้อมูลของห้องอื่น
- agent รันคำสั่งได้เฉพาะใน sandbox ของห้องตัวเอง (AD-5) ห้าม mount volume ของ Hermes, credential หรือ SSH private key เข้า sandbox
- ทุก PR ต้องผ่าน `lint`, `test`, `secret-scan` และคนรีวิวก่อน merge (branch `main` ถูกล็อกด้วย ruleset)

## 8. การตัดสินใจที่ทำไว้แล้ว

| # | การตัดสินใจ | เหตุผล |
| --- | --- | --- |
| AD-1 | 1 container ต่อ tenant ไม่ใช้ multiplex gateway | multiplex ยังใช้ MCP และ tool registry ร่วมกันทั้ง process |
| AD-2 | บอร์ดกลางเป็นของแอปเอง ไม่ใช้ Hermes Kanban ใน PoC | คุมสิทธิ์ข้ามห้องได้ชัดกว่า และไม่ต้องพึ่งการแชร์ไฟล์ระหว่าง container |
| AD-3 | ปรับแต่ง Hermes ผ่าน config, MCP และ skill เท่านั้น ไม่แก้ core | อัปเดตตาม upstream ได้ง่าย |
| AD-4 | เลือกโมเดลผ่าน config ต่อห้อง | สลับระหว่าง Claude กับ Qwen ได้โดยไม่แก้โค้ด |
| AD-5 | terminal backend เป็น `ssh` ไปที่ sandbox ของห้อง ไม่ใช้ `local` หรือ `docker` | `local` ให้ agent อ่าน `.env` และ credential ได้ ส่วน `docker` ต้อง mount `docker.sock` และข้ามการขออนุมัติคำสั่งเสี่ยง (F-13) |
| AD-6 | เชื่อม Claude ด้วย setup-token ใน `.env` ของห้อง ไม่ mount `.credentials.json` ของ Claude Code | Hermes หาไฟล์ไม่เจอเพราะ `HOME` ใน container ต่างกัน และถ้าเจอ จะต่ออายุ refresh token ที่ใช้ได้ครั้งเดียวแต่เขียนกลับไม่ได้ จน Claude Code บนเครื่องหลุด login (F-13) |
| AD-7 | ฐานข้อมูลใช้ SQLAlchemy 2.1 + Alembic + psycopg 3 · รหัสผ่าน argon2 · `hermes_key` Fernet · `mcp_token` SHA-256 | backend ต้องถอดรหัส `hermes_key` เพื่อเรียก Hermes ส่วนรหัสผ่านและ token แค่ต้องเทียบ จึงเก็บแบบย้อนกลับไม่ได้ (F-03) |
| AD-8 | session เก็บใน DB เป็น SHA-256 ของ token ใน cookie `HttpOnly`, `Secure`, `SameSite=Lax` · endpoint ที่มี `{tenant}` อยู่ใน router เดียวที่ตรวจ membership และมี test ไล่ทุก route · admin ไม่ได้สิทธิ์เข้าห้องอัตโนมัติ | ออกจากระบบแล้ว cookie ใช้ต่อไม่ได้จริง · DB หลุดก็เอา hash ไปใช้แทน cookie ไม่ได้ · endpoint ใหม่ลืมตรวจสิทธิ์ไม่ได้ (F-04) |
| AD-9 | เว็บ (Next.js) ส่งต่อ `/api/*` ไปที่ backend เอง เบราว์เซอร์เห็นแค่ `localhost:3000` · container `web` ไม่ได้รับ `.env` และไม่มี key ใด ๆ · หน้าเว็บเป็น Client Component ที่ถาม backend ตอนเปิดหน้า | cookie อยู่ origin เดียวกับหน้าเว็บโดยไม่ต้องเปิด CORS · ถึงเว็บจะมีช่องโหว่ ก็ไม่มี key ให้ขโมย · สิทธิ์ตัดสินที่ backend ที่เดียว (F-04) |
| AD-10 | backend เรียก Hermes ผ่าน network `link-<ห้อง>` ที่มีแค่ Hermes ห้องนั้นกับ backend · ประวัติแชตอยู่ใน Hermes ส่วน DB ของแอปเก็บแค่ว่าแชตและ run เป็นของใคร · SSE ส่งต่อทีละ event ด้วย `httpx2` | ถ้า backend อยู่ใน `net-<ห้อง>` sandbox ของ agent จะยิงหา backend ได้ · คนในห้องเดียวกันใช้ key เดียวกัน Hermes จึงแยกคนไม่ได้ backend ต้องแยกเอง · ไม่เก็บข้อความซ้ำ 2 ที่ (F-05) |
