# F-04 — ล็อกอินและตรวจ membership

Issue: #4 · Milestone: M1 แกนหลัก · ขึ้นกับ: F-03 (merge แล้ว) · User story: US-1

## 1. เป้าหมาย

ผู้ใช้ล็อกอินด้วย username และรหัสผ่าน แล้วเห็นและเข้าถึงได้เฉพาะห้องที่ตัวเองสังกัด
ทุก endpoint ที่มี `{tenant}` ตรวจ membership จากฐานข้อมูลทุกครั้งก่อนทำงาน

งานนี้ยังไม่ต่อ Hermes (แชตมาใน F-05) แค่วางประตูที่ทุกคำขอในอนาคตต้องผ่าน

## 2. แบ่งเป็น 2 PR

| PR | เนื้อหา | ทำไมแยก |
| --- | --- | --- |
| A | Backend (FastAPI): ล็อกอิน, ออกจากระบบ, session, `GET /me/tenants`, ตัวตรวจ membership และ service `api` ใน compose | เป็นโค้ด Python ล้วน ทดสอบด้วย pytest กับ PostgreSQL จริงเหมือน F-03 |
| B | Web app (Next.js): หน้าล็อกอิน, หน้ารายการห้อง และ service `web` ใน compose | เป็น stack ใหม่ (Node) มี CI ของตัวเอง แยกแล้วรีวิวง่ายกว่า |

PR A ใช้ `Refs #4` ส่วน PR B ใช้ `Closes #4`

## 3. การตัดสินใจ

| เรื่อง | เลือก | เหตุผล |
| --- | --- | --- |
| Web framework ของ backend | FastAPI + uvicorn | ตาม `specs/TECH.md` |
| แบบของ session | token สุ่มเก็บใน cookie · ฐานข้อมูลเก็บแค่ SHA-256 ของ token ในตารางใหม่ `auth_session` | ออกจากระบบแล้ว token ใช้ต่อไม่ได้จริง และ F-09 สั่งให้ user หลุดได้ · ถ้า DB หลุด ก็เอา hash ไปใช้แทน cookie ไม่ได้ (แบบเดียวกับ `mcp_token`) |
| อายุ session | 8 ชั่วโมงนับจากล็อกอิน ไม่ต่ออายุอัตโนมัติ | ทำงานได้ 1 วัน และง่ายต่อการทดสอบ |
| cookie | ชื่อ `hc_session` · `HttpOnly` · `Secure` · `SameSite=Lax` · `Path=/` | JavaScript ในหน้าเว็บอ่าน token ไม่ได้ · เว็บอื่นส่งคำขอที่แนบ cookie มาแทนเราไม่ได้ · เบราว์เซอร์ถือว่า `localhost` ปลอดภัย จึงใช้ `Secure` ได้แม้เป็น http |
| ล็อกอินผิด | ได้ 401 ข้อความเดียวกันเสมอ: `Invalid username or password` · ถ้าไม่มี username นี้ก็ยังเทียบรหัสกับ hash หลอก | ไม่บอกว่าผิดที่ username หรือรหัสผ่าน และเวลาตอบไม่ต่างกันจนเดาได้ว่ามี user นี้ไหม |
| ห้องที่ไม่ได้สังกัด และห้องที่ไม่มีอยู่จริง | ได้ 403 เหมือนกันทั้งคู่ | คนนอกเดาไม่ได้ว่ามีห้องชื่ออะไรบ้าง |
| ยังไม่ได้ล็อกอิน | ได้ 401 ก่อนเสมอ แม้ path จะมี `{tenant}` | แยกให้ชัดว่า "ยังไม่รู้ว่าเป็นใคร" กับ "รู้แล้วแต่ไม่มีสิทธิ์" |
| วิธีบังคับตรวจ membership | endpoint ที่มี `{tenant}` ทุกตัวต้องอยู่ใน router เดียว (`/tenants/{tenant}`) ที่ผูกตัวตรวจไว้ทั้ง router · มี test ไล่ทุก route ในแอปที่มี `{tenant}` | ลืมใส่ตัวตรวจทีละ endpoint ไม่ได้ และ endpoint ใหม่ใน F-05, F-06 โดน test นี้ครอบทันที |
| admin (`is_admin`) | ไม่ได้สิทธิ์เข้าห้องเพิ่ม ต้องมี membership เหมือนคนอื่น | สิทธิ์น้อยที่สุดเท่าที่ต้องใช้ หน้าดูแล user แยกไปใน F-09 |
| ข้อมูลที่ API คืน | slug และชื่อห้องเท่านั้น ไม่คืน `hermes_url` หรือ `hermes_key` | เบราว์เซอร์ต้องไม่เห็น key ของ Hermes (`specs/TECH.md` ข้อ 1) |
| เว็บคุยกับ backend ยังไง | Next.js ส่งต่อ `/api/*` ไปที่ backend (rewrite) เบราว์เซอร์จึงเห็นแค่ `localhost:3000` | ไม่ต้องเปิด CORS และ cookie อยู่ origin เดียวกับหน้าเว็บ |
| รัน backend และเว็บจากไหน | ใน container (`api`, `web`) ผ่าน `docker compose` | Smart App Control บล็อก DLL ของ Python library และ Next.js ก็ใช้ไฟล์ native แบบเดียวกัน · เครื่องคุณไม่ต้องลง Node |
| จำกัดจำนวนครั้งที่ล็อกอินผิด | ยังไม่ทำใน PoC | เครื่องเดียวและเปิดแค่ `127.0.0.1` ใส่ไว้ในความเสี่ยง |

## 4. API ใน PR A

| Method | Path | ต้องล็อกอิน | ผลลัพธ์ |
| --- | --- | --- | --- |
| GET | `/health` | ไม่ | `{"status":"ok"}` |
| POST | `/auth/login` | ไม่ | body `{"username","password"}` · ถูก: 200 `{"username","display_name","is_admin"}` พร้อม cookie · ผิด: 401 |
| POST | `/auth/logout` | ไม่บังคับ | 204 · ลบ session ใน DB (ถ้ามี) และลบ cookie |
| GET | `/auth/me` | ใช่ | 200 ข้อมูล user หรือ 401 |
| GET | `/me/tenants` | ใช่ | 200 `[{"slug","name"}]` เรียงตาม slug เฉพาะห้องที่สังกัด |
| GET | `/tenants/{tenant}` | ใช่ + เป็นสมาชิก | 200 `{"slug","name"}` · ไม่ใช่สมาชิกหรือไม่มีห้องนี้: 403 |

`/tenants/{tenant}` เป็น endpoint แรกใน router ของห้อง F-05 จะเพิ่ม `sessions`, `messages`, `runs` ใต้ router เดียวกัน

## 5. ตารางใหม่ (migration `0002`)

| ตาราง | คอลัมน์ | ข้อบังคับ |
| --- | --- | --- |
| `auth_session` | id, user_id, token_hash, created_at, expires_at | token_hash ไม่ซ้ำ · ลบ user แล้ว session หายตาม |

## 6. PR A: ไฟล์ที่สร้างหรือแก้

| ไฟล์ | ใหม่หรือแก้ | ทำอะไร |
| --- | --- | --- |
| `specs/F-04/SPEC.md` | ใหม่ | เอกสารนี้ |
| `specs/F-03/SPEC.md` | แก้ | ลบ 2 บรรทัดที่ล้าสมัย (แถว "รันจากเครื่องคุณ" และความเสี่ยงที่ซ้ำกัน) |
| `apps/api/requirements.txt` | แก้ | เพิ่ม `fastapi`, `uvicorn` · `httpx2` ไปอยู่ใน `requirements-dev.txt` (ใช้แค่ตอน test) |
| `requirements-dev.txt` | แก้ | เพิ่ม `httpx2` (`TestClient` ของ Starlette รุ่นใหม่ใช้ตัวนี้แทน `httpx`) |
| `apps/api/app/models.py` | แก้ | เพิ่ม class `AuthSession` |
| `apps/api/migrations/versions/0002_auth_session.py` | ใหม่ | สร้างตาราง `auth_session` (สร้างด้วย `alembic revision --autogenerate`) |
| `apps/api/app/auth.py` | ใหม่ | สร้าง, หา และลบ session · ตรวจรหัสผ่านแบบเวลาเท่ากัน |
| `apps/api/app/deps.py` | ใหม่ | dependency ของ FastAPI: เปิด DB session, หา user จาก cookie (401), ตรวจ membership (403) |
| `apps/api/app/routes/__init__.py` | ใหม่ | ทำให้ `routes` เป็น package |
| `apps/api/app/routes/auth.py` | ใหม่ | `/auth/login`, `/auth/logout`, `/auth/me` |
| `apps/api/app/routes/me.py` | ใหม่ | `/me/tenants` |
| `apps/api/app/routes/tenants.py` | ใหม่ | router `/tenants/{tenant}` ที่ผูกตัวตรวจ membership ไว้ทั้ง router |
| `apps/api/app/main.py` | ใหม่ | `create_app()` รวม router ทั้งหมด · uvicorn เรียกผ่าน `--factory` จึง import ได้โดยไม่ต้องมี DB |
| `apps/api/tests/conftest.py` | แก้ | fixture `client` ที่ต่อ DB ทดสอบที่ migrate และ seed แล้ว |
| `apps/api/tests/test_migration.py` | แก้ | เพิ่ม `auth_session` ในรายการตาราง และ test ถอย 0002 ทีละขั้น |
| `apps/api/tests/test_auth.py` | ใหม่ | ล็อกอินถูกและผิด, cookie, ออกจากระบบ, session หมดอายุ |
| `apps/api/tests/test_tenant_access.py` | ใหม่ | `/me/tenants` และ 401/403 ของทุก route ที่มี `{tenant}` |
| `deploy/docker-compose.yml` | แก้ | เพิ่ม service `api` ที่ `127.0.0.1:8000` อยู่ใน `net-app` เท่านั้น · ตอนเริ่ม migrate ให้ล่าสุดก่อนเปิด uvicorn |
| `tests/test_compose.py` | แก้ | ตรวจว่า `api` เปิดแค่ `127.0.0.1` อยู่แค่ `net-app` และไม่มีรหัสผ่านในไฟล์ |
| `apps/api/README.md` | แก้ | วิธีเปิด backend และลองล็อกอินด้วย `curl` |
| `AGENTS.md` | แก้ | เพิ่มคำสั่งเปิด backend |
| `specs/TECH.md` | แก้ | เพิ่ม `auth_session` ใน data model, `/auth/logout` และ `/auth/me` ใน API, และ AD-8 |

## 7. PR B: ไฟล์ที่สร้างหรือแก้

| ไฟล์ | ใหม่หรือแก้ | ทำอะไร |
| --- | --- | --- |
| `apps/web/package.json`, `package-lock.json` | ใหม่ | Next.js 16, React 19, Tailwind 4, TypeScript 5 พร้อมเลขรุ่น · script `dev`, `build`, `lint`, `typecheck` |
| `apps/web/tsconfig.json`, `eslint.config.mjs`, `AGENTS.md` | ใหม่ | ค่าเริ่มต้นจาก `create-next-app` · `AGENTS.md` นี้ Next.js เขียนเอง |
| `apps/web/next.config.ts` | ใหม่ | rewrite `/api/*` ไปที่ `API_INTERNAL_URL` · ตรวจไฟล์แบบตั้งเวลาเมื่อมี `WATCH_POLL_MS` |
| `apps/web/app/layout.tsx`, `globals.css` | ใหม่ | โครงหน้าและ Tailwind · ใช้ฟอนต์ของเครื่อง ไม่โหลดฟอนต์จากเน็ต |
| `apps/web/app/login/page.tsx` | ใหม่ | ฟอร์มล็อกอิน แสดงข้อความเดียวเมื่อผิด |
| `apps/web/app/page.tsx` | ใหม่ | รายการห้องของฉัน ถ้ายังไม่ล็อกอินพาไปหน้าล็อกอิน · ปุ่มออกจากระบบ |
| `apps/web/app/rooms/[slug]/page.tsx`, `room-view.tsx` | ใหม่ | หน้าห้อง (ยังว่าง บอกว่าแชตมาใน F-05) · ถ้าได้ 403 แสดง "คุณไม่มีสิทธิ์เข้าห้องนี้" · `page.tsx` ห่อด้วย `<Suspense>` เพราะชื่อห้องรู้ตอนเปิดหน้าเท่านั้น |
| `apps/web/lib/api.ts` | ใหม่ | ฟังก์ชันเรียก backend ผ่าน `/api` |
| `apps/web/Dockerfile`, `.dockerignore` | ใหม่ | image ของเว็บ (Node 22) |
| `deploy/docker-compose.yml` | แก้ | เพิ่ม service `web` ที่ `127.0.0.1:3000` อยู่ใน `net-app` mount แค่ `apps/web` · volume `web-node-modules` และ `web-next` |
| `tests/test_compose.py` | แก้ | ตรวจ service `web` และว่าไม่ได้รับ key หรือ `.env` |
| `.github/workflows/ci.yml` | แก้ | job `lint` รัน eslint และ TypeScript · job `test` รัน `next build` |
| `.env.example` | แก้ | เพิ่ม `API_INTERNAL_URL` |
| `.gitignore` | แก้ | ไม่เก็บ `*.tsbuildinfo` และ `next-env.d.ts` ที่ Next.js สร้างเอง |
| `apps/web/README.md`, `AGENTS.md`, `specs/TECH.md` | ใหม่, แก้ | คำสั่งของเว็บ · AD-9 |

## 8. Acceptance criteria

1. [ ] ล็อกอินผิดรหัส และล็อกอินด้วย username ที่ไม่มีอยู่ ได้ 401 ข้อความเดียวกัน (PR A, มี test)
2. [ ] ล็อกอินถูกได้ cookie ที่เป็น `HttpOnly`, `Secure`, `SameSite=Lax` และใน DB มีแค่ hash ของ token (PR A, มี test)
3. [ ] `GET /me/tenants` คืนเฉพาะห้องของผู้ใช้คนนั้น เช่น somchai ได้แค่ `dev` และ sysadmin ได้รายการว่าง (PR A, มี test)
4. [ ] ทุก route ที่มี `{tenant}` ได้ 403 เมื่อไม่ได้สังกัดห้องนั้นหรือห้องไม่มีอยู่ และได้ 401 เมื่อไม่ได้ล็อกอิน (PR A, test ไล่ทุก route)
5. [ ] ถอด membership ออกแล้ว คำขอถัดไปได้ 403 ทันที · ออกจากระบบแล้ว cookie เดิมได้ 401 · session หมดอายุแล้วได้ 401 (PR A, มี test)
6. [ ] รหัสผ่านเก็บเป็น argon2 hash (ทำแล้วใน F-03 และมี test อยู่แล้ว)
7. [ ] เปิด `http://localhost:3000` ล็อกอินเป็น somchai แล้วเห็นแค่ห้อง dev · เปิด `/rooms/admin` เองแล้วเห็นข้อความไม่มีสิทธิ์ (PR B, ทดสอบด้วยมือ)
8. [ ] CI ผ่านทั้ง 2 PR

## 9. ความเสี่ยง

- ถ้า port 8000 หรือ 3000 ถูกโปรแกรมอื่นใช้อยู่ `api` หรือ `web` จะเปิดไม่ขึ้น ต้องเปลี่ยน port ใน compose
- cookie เป็น `Secure` ถ้าเปิดเว็บผ่าน IP ของเครื่องในวง LAN ด้วย http จะล็อกอินไม่ติด ใน PoC ให้เปิดผ่าน `localhost` เท่านั้น
- ยังไม่มีการจำกัดจำนวนครั้งที่ล็อกอินผิด ใช้ได้เพราะเปิดแค่ `127.0.0.1` ถ้าจะเปิดให้คนอื่นใช้ต้องเพิ่มก่อน
- session ที่หมดอายุยังค้างใน DB จนกว่าจะถูกลบตอนผู้ใช้คนนั้นล็อกอินใหม่ ไม่กระทบความปลอดภัยเพราะหมดอายุแล้วใช้ไม่ได้
- Docker Desktop บน Windows ไม่ส่งสัญญาณไฟล์เปลี่ยนเข้า container เว็บจึงตรวจไฟล์ทุก 1 วินาที (`WATCH_POLL_MS`) ใช้ CPU เพิ่มเล็กน้อย
- `node_modules` อยู่ใน volume ถ้าแก้ `package.json` ต้อง build image ใหม่และลบ volume `web-node-modules` (ดู `apps/web/README.md`)
