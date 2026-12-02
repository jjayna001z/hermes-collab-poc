# apps/web — หน้าเว็บของ Hermes Collab

Next.js 16 (App Router) + Tailwind 4 · ตอนนี้ (F-04) มีหน้าล็อกอิน หน้ารายการห้อง และหน้าห้อง

```
apps/web/
  app/
    layout.tsx              โครงหน้าทุกหน้า (ภาษาไทย ใช้ฟอนต์ของเครื่อง)
    globals.css             Tailwind และสีพื้น
    page.tsx                /            ห้องของฉัน + ปุ่มออกจากระบบ
    login/page.tsx          /login       ฟอร์มล็อกอิน
    rooms/[slug]/page.tsx   /rooms/dev   ห่อ room-view ด้วย <Suspense>
    rooms/[slug]/room-view.tsx           อ่านชื่อห้องจาก URL แล้วถาม backend (403 → ไม่มีสิทธิ์)
  lib/api.ts                ฟังก์ชันเรียก backend ผ่าน /api
  next.config.ts            ส่ง /api/* ต่อไปที่ backend (API_INTERNAL_URL)
  Dockerfile                image ของเว็บ: Node 22 + package ที่ล็อกไว้
  package.json · package-lock.json
  AGENTS.md                 Next.js เขียนเองตอน next dev เจอ AI agent ให้ commit ไว้
```

## เบราว์เซอร์คุยกับใคร

```
เบราว์เซอร์ ──▶ web (localhost:3000) ──/api/*──▶ api (ใน Docker :8000) ──▶ db
```

- เบราว์เซอร์เห็นแค่ `localhost:3000` cookie `hc_session` จึงอยู่ origin เดียวกับหน้าเว็บ ไม่ต้องเปิด CORS
- cookie เป็น `HttpOnly` โค้ดในหน้าเว็บอ่านไม่ได้ และไม่ได้เก็บ token ไว้ที่ไหนเลย
- container `web` mount แค่ `apps/web` ไม่ได้รับ `.env` และไม่มี key ของ Hermes (มี test ใน `tests/test_compose.py`)
- ทุกหน้าเป็น Client Component ที่ถาม backend ตอนเปิดหน้า ได้ 401 พาไป `/login` ได้ 403 ขึ้น "คุณไม่มีสิทธิ์เข้าห้องนี้"

## รันที่ไหน

รันใน container `web` ไม่ต้องลง Node บนเครื่อง เหตุผลเดียวกับ backend: Smart App Control บล็อกไฟล์ native ของ Next.js ได้

คำสั่งด้านล่างใช้ `DC` แทน `docker compose --env-file .env -f deploy/docker-compose.yml` รันจาก root ของ repo

| งาน | คำสั่ง |
| --- | --- |
| เปิดเว็บ (เปิด db และ api ให้ด้วย) | `DC up -d web` แล้วเปิด http://localhost:3000 |
| ดู log | `docker logs -f app-web` |
| lint | `DC run --rm web npm run lint` |
| ตรวจ TypeScript | `DC run --rm web npm run typecheck` |
| build แบบ production | `DC run --rm web npm run build` |
| ปิดเว็บ | `DC stop web` |

แก้ไฟล์ใน `apps/web` แล้วหน้าเว็บโหลดใหม่เองภายใน 1–2 วินาที
Docker Desktop บน Windows ไม่ส่งสัญญาณ "ไฟล์เปลี่ยน" เข้า container เว็บจึงตรวจไฟล์ทุก 1 วินาทีแทน (`WATCH_POLL_MS`)
บรรทัด `watch error (... No such file or directory)` ใน log มาจากตัวตรวจไฟล์ที่หา folder ที่โปรเจกต์ไม่ได้ใช้ ข้ามได้

## เพิ่มหรืออัปเดต package

`node_modules` อยู่ใน volume `web-node-modules` ไม่ได้อยู่ในโฟลเดอร์บน Windows ถ้าแก้ `package.json`:

```
docker run --rm -v "%cd%\apps\web:/app" -w /app node:22-slim npm install --package-lock-only --no-audit --no-fund
DC stop web
DC rm -f web
docker volume rm hermes-collab_web-node-modules
DC up -d --build web
```

บรรทัดแรกอัปเดต `package-lock.json` โดยไม่ลง package บนเครื่อง ที่เหลือคือสร้าง image ใหม่และล้าง `node_modules` ชุดเก่า
ESLint ยังเป็นรุ่น 9 เพราะ plugin ที่ `eslint-config-next` 16.4 ใช้ยังไม่รองรับรุ่น 10

## ลองใช้

| ลอง | ควรได้ |
| --- | --- |
| เปิด http://localhost:3000 ตอนยังไม่ล็อกอิน | พาไป `/login` |
| ล็อกอินด้วยรหัสผิด หรือ username ที่ไม่มี | "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง" ข้อความเดียวกัน |
| ล็อกอินเป็น `somchai` | เห็นแค่ "ห้อง Dev" |
| พิมพ์ http://localhost:3000/rooms/admin เอง | "คุณไม่มีสิทธิ์เข้าห้องนี้" |
| ล็อกอินเป็น `sysadmin` | "คุณยังไม่ได้อยู่ในห้องไหน" (admin ไม่ได้สิทธิ์เข้าห้องอัตโนมัติ) |
| กดออกจากระบบ แล้วเปิด `/rooms/dev` | พาไป `/login` |

รหัสผ่านของ user จำลองคือ `SEED_USER_PASSWORD` ใน `.env` ดูรายชื่อได้ใน `apps/api/README.md`
log ของเว็บแสดงแค่หน้า HTML คำขอ `/api/*` และผล 403 ดูได้ที่ `docker logs app-api`
