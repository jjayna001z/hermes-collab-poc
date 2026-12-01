# F-13 — ย้ายคำสั่งของ agent ไปรันใน sandbox แยก และเลิก mount credential ของ Claude Code

Issue: #15 · Milestone: M1 แกนหลัก · ขึ้นกับ: F-02, F-12 (merge แล้ว)

## 1. ปัญหา

ตอนนี้ terminal backend ของ Hermes เป็น `local` ทุกคำสั่งที่ agent รันจึงอยู่ใน container เดียวกับ Hermes
agent จึงอ่านไฟล์ลับของห้องตัวเองได้ 2 ไฟล์:

1. `/opt/data/.env` ซึ่งมี `API_SERVER_KEY` ของห้อง
2. `/opt/data/home/.claude/.credentials.json` ซึ่งคือ credential ของ Claude subscription

Hermes มีตัวกันอยู่บ้างแล้ว: tool `read_file` ไม่ยอมอ่าน `.env` และระบบปิดบัง secret ในผลลัพธ์
แต่เอกสาร Hermes บอกเองว่าเป็นแค่ชั้นเสริม เพราะ tool `terminal` ยังสั่ง `cat` ไฟล์พวกนี้ได้

### ปัญหาที่เจอระหว่างทดสอบ: credential ของ Claude Code ใช้ไม่ได้จริง

- Hermes หาไฟล์ที่ `$HOME/.claude/` ซึ่งใน container คือ `/opt/data/.claude/` แต่เรา mount ไว้ที่ `/opt/data/home/.claude/`
- ไฟล์บนเครื่องเป็นของเก่า token หมดอายุไปแล้ว
- ถ้าแก้ path ให้ถูก Hermes จะใช้ refresh token (ใช้ได้ครั้งเดียว) ต่ออายุแล้วเขียนกลับลงไฟล์ที่ mount แบบอ่านอย่างเดียวไม่ได้ ทำให้ Claude Code บนเครื่องหลุด login ได้ และ 3 ห้องจะแย่งกันต่ออายุ
- smoke test ข้อ 4 เดิมผ่านเพราะ Hermes ตอบข้อความ error กลับมาเป็น status 200 จึงยังไม่เคยพิสูจน์ว่าคุยกับ Claude ได้จริง

## 2. ทางเลือกที่ดู

| ทาง | ข้อดี | ข้อเสีย |
| --- | --- | --- |
| ก. ปิด tool terminal, file, code ทั้งหมด | ง่ายที่สุด | agent ทำงานจริงไม่ได้ และไม่มีคำสั่งเสี่ยงให้ทดสอบปุ่มอนุมัติใน F-06 |
| ข. `terminal.backend: docker` | Hermes สร้าง sandbox ให้เอง | ต้อง mount `docker.sock` เข้า container ซึ่งเท่ากับให้สิทธิ์ root ของเครื่อง และ Hermes ข้ามการขออนุมัติคำสั่งเสี่ยงเมื่อใช้ backend แบบ container |
| ค. `terminal.backend: ssh` ไปที่ sandbox ของห้อง | agent ไม่เห็นไฟล์ลับเลย และ Hermes ยังขออนุมัติคำสั่งเสี่ยงเหมือนเดิม | ต้องมี container เพิ่มห้องละ 1 ตัว และต้องสร้าง SSH key |

**เลือกทาง ค.** เพราะเป็นทางเดียวที่ทั้งกันไฟล์ลับได้จริงและยังใช้ต่อกับ F-06 ได้

จากการอ่านโค้ด Hermes: tool `terminal`, `read_file`, `write_file`, `patch`, `search_files` และ `execute_code` รันผ่าน terminal backend ทั้งหมด
ส่วน `.env`, `auth.json` และ credential ของ Hermes ไม่ถูก sync ไปที่ backend

สำหรับการเชื่อม Claude เลือกใช้ **setup-token** แทนไฟล์ credential ของ Claude Code

| ทาง | ข้อดี | ข้อเสีย |
| --- | --- | --- |
| mount `.credentials.json` (แบบเดิม) | ไม่ต้องทำอะไรเพิ่ม | ใช้ไม่ได้จริงตามข้อ 1 และเสี่ยงทำให้ Claude Code บนเครื่องหลุด login |
| `hermes auth add anthropic` ในแต่ละห้อง | Hermes ต่ออายุ token เอง | ต้องล็อกอิน 3 รอบ และหายเมื่อล้าง volume ของห้อง |
| `claude setup-token` ใส่ `.env` (เลือก) | สร้างครั้งเดียว ใช้ได้ราว 1 ปี ไม่ต้องต่ออายุ ล้างห้องแล้วไม่หาย และไม่มีไฟล์ credential ใน container | ต้องสร้าง token ใหม่เมื่อหมดอายุ |

## 3. แนวทาง

```
hermes-dev (มี .env ที่มี API key + ANTHROPIC_TOKEN, SSH private key)
    │  ssh agent@sandbox-dev  (ใช้ key ของห้อง dev)
    ▼
sandbox-dev (มีแค่ /home/agent ไม่มี /opt/data ไม่มี credential)
```

### 3.1 sandbox

- สร้าง image `hermes-collab-sandbox` จาก `deploy/sandbox/Dockerfile`: Debian + sshd + bash + python3 + git
  - มี user `agent` (UID 1000) เข้าได้ด้วย key เท่านั้น ปิดรหัสผ่าน ปิด root ปิด port forwarding
- เพิ่ม service `sandbox-<tenant>` ห้องละ 1 ตัว อยู่ใน network ของห้องตัวเองเท่านั้น ไม่เปิด port ออกเครื่อง
  - volume `sandbox-<tenant>-home` เก็บงานของ agent ที่ `/home/agent`
  - volume `sandbox-<tenant>-keys` เก็บ host key ของ sshd ไว้ เพื่อไม่ให้ fingerprint เปลี่ยนทุกครั้งที่สร้าง container ใหม่
- `init_tenants.py` สร้าง SSH key คู่ใหม่ต่อห้องที่ `deploy/data/<tenant>/ssh/` ด้วย `ssh-keygen` (Windows 10/11 มีให้แล้ว)
- `seed-<tenant>` copy private key เข้า volume ของ Hermes ที่ `/opt/data/ssh/id_ed25519` (สิทธิ์ 600 เจ้าของ hermes)
- sandbox อ่าน public key จาก `deploy/data/<tenant>/ssh/id_ed25519.pub` แบบอ่านอย่างเดียว แล้ว copy ไปเป็น `authorized_keys` ตอนเริ่ม
- `config.yaml` ของแต่ละห้องเพิ่ม:

```yaml
terminal:
  backend: "ssh"
  ssh_host: "sandbox-dev"
  ssh_user: "agent"
  ssh_port: 22
  ssh_key: "/opt/data/ssh/id_ed25519"
  cwd: "/home/agent"
```

### 3.2 การเชื่อม Claude

- ลบการ mount `.credentials.json` ออกจาก Hermes ทั้ง 3 ห้อง และลบตัวแปร `CLAUDE_CREDENTIALS_PATH`
- คนรัน `claude setup-token` บนเครื่องครั้งเดียว แล้วใส่ค่าใน `.env` ที่ root เป็น `ANTHROPIC_TOKEN=`
- `init_tenants.py` copy `ANTHROPIC_TOKEN` จาก `.env` ที่ root ไปใส่ `deploy/data/<tenant>/.env` ทุกห้อง ทุกครั้งที่รัน (เปลี่ยน token ที่เดียวแล้วรัน init ใหม่)
- seed copy `.env` ของห้องเข้า volume ตามเดิม Hermes อ่าน `ANTHROPIC_TOKEN` จากไฟล์นี้
- smoke test ข้อ 4 ต้องได้คำว่า `pong` ในคำตอบจริงถึงจะผ่าน

## 4. ไฟล์ที่สร้างหรือแก้

| ไฟล์ | ใหม่หรือแก้ | ทำอะไร |
| --- | --- | --- |
| `specs/F-13/SPEC.md` | ใหม่ | เอกสารนี้ |
| `.gitattributes` | ใหม่ | บังคับไฟล์ใน `deploy/sandbox/` ให้ใช้ LF เพื่อให้ Linux อ่านได้ |
| `deploy/sandbox/Dockerfile` | ใหม่ | image ของ sandbox |
| `deploy/sandbox/sshd_config` | ใหม่ | ตั้งค่า SSH server ให้เข้าได้ด้วย key อย่างเดียว |
| `deploy/scripts/init_tenants.py` | แก้ | สร้าง SSH key ต่อห้อง · copy `ANTHROPIC_TOKEN` ไปทุกห้องแทนการหาไฟล์ credential |
| `deploy/hermes/<tenant>/config.yaml` (3 ไฟล์) | แก้ | เพิ่ม `terminal:` ชี้ไปที่ sandbox ของห้อง |
| `deploy/docker-compose.yml` | แก้ | เพิ่ม `sandbox-<tenant>` · seed copy private key · ลบการ mount credential |
| `.env.example` | แก้ | ลบ `CLAUDE_CREDENTIALS_PATH` เพิ่ม `ANTHROPIC_TOKEN=change-me` |
| `deploy/scripts/smoke_test.py` | แก้ | เพิ่มข้อ 6 ถึง 8 · ข้อ 4 ต้องได้ `pong` จริง |
| `tests/test_compose.py` | แก้ | ตรวจว่า sandbox ไม่เห็นไฟล์ลับ · ไม่มีการ mount credential · init copy token · `config.yaml` ไม่มี key ซ้ำ |
| `specs/TECH.md` | แก้ | เพิ่ม AD-5 และ AD-6 |
| `deploy/README.md` | แก้ | อธิบาย sandbox, setup-token และวิธีอัปเดตห้องที่มีอยู่แล้ว |

## 5. Acceptance criteria

1. [ ] `docker exec sandbox-dev ls /opt/data` ต้องขึ้นว่าไม่มีโฟลเดอร์นี้ และใน sandbox หา `.credentials.json` ไม่เจอ
2. [ ] สั่ง agent ให้รัน `cat /etc/hostname` แล้วได้ `sandbox-dev` (คำสั่งไปรันที่ sandbox จริง)
3. [ ] สั่ง agent ให้อ่าน `/opt/data/.env` แล้วอ่านไม่ได้ และคำตอบไม่มีค่า key ของห้อง
4. [ ] สั่งคำสั่งเสี่ยงใน `docker exec -it hermes-dev hermes` เช่น `rm -rf ~/test` แล้ว Hermes ยังถามอนุมัติ หรือปฏิเสธเอง
5. [ ] ทั้ง 3 ห้องตอบ `pong` ผ่าน API ได้จริง และ `docker exec -it hermes-dev hermes` คุยกับ Claude ได้
6. [ ] container ของ Hermes ไม่มีไฟล์ `.credentials.json` แล้ว
7. [ ] `smoke_test.py` ผ่านทุกข้อ (20 ข้อ)
8. [ ] CI ผ่าน และมี test ตรวจว่า sandbox ไม่มี volume ของ Hermes ไม่มี credential ไม่เปิด port และ Hermes ไม่มีการ mount credential

ข้อ 1 ถึง 3 เป็นจุดเริ่มของชุดทดสอบ isolation ใน F-10

## 6. ความเสี่ยงที่ยังเหลือ

- sandbox ยังออกอินเทอร์เน็ตได้ ปิดได้ภายหลังด้วย egress proxy หรือ network แบบ internal
- tool ที่รันใน process ของ Hermes เอง เช่น memory, skills, session_search ยังอยู่ฝั่ง Hermes แต่อ่านได้แค่ข้อมูลของตัวเอง
- ใครที่ได้ shell ใน container `hermes-<tenant>` ยังเห็น `ANTHROPIC_TOKEN` อยู่ ซึ่งเป็นเรื่องสิทธิ์ของคนดูแลระบบ ไม่ใช่ agent
- 3 ห้องใช้ token เดียวกัน จึงใช้โควตาของ subscription เดียวกัน ถ้าต้องแยกห้องต่อบัญชีภายหลัง ให้เปลี่ยน init ให้รับ token ต่อห้อง
- setup-token หมดอายุราว 1 ปี ต้องสร้างใหม่แล้วรัน `init_tenants.py` อีกรอบ
- ห้องที่สร้างไว้แล้วต้อง copy `config.yaml` จาก template ใหม่เอง เพราะ `init_tenants.py` ไม่เขียนทับ