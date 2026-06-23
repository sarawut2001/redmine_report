# GitHub Commits to Redmine Issues

สร้าง Redmine issues จาก git commits แบบ bulk ผ่าน Redmine REST API

## Setup

```bash
python3 -m pip install -r requirements.txt
```

สร้าง `.env` จากตัวอย่าง:

```bash
cp .env.example .env
```

แล้วแก้ `.env` เป็น API key, project, tracker, author ของคนที่รันเอง

## Dry Run

ดูรายการก่อน ยังไม่ post จริง:

```bash
python3 main.py --repo /path/to/github/repo --since 2026-06-01
```

กรองเฉพาะ commit ของคนรัน:

```bash
python3 main.py --repo /path/to/github/repo --since 2026-06-01 --author "Your Git Name Or Email"
```

## Post จริง

```bash
python3 main.py --repo /path/to/github/repo --since 2026-06-01 --post
```

ใส่ข้อมูลให้ครบแบบตัวอย่าง issue เดิม:

```bash
python3 main.py --repo /path/to/github/repo --limit 1 \
  --post
```

ค่า default ตอน `--post`:

- มอบหมายให้ user เจ้าของ API key
- ผูก Parent task เมื่อมี `REDMINE_PARENT_ISSUE_ID`
- status เป็น `Closed`
- `% สำเร็จ` เป็น `100`
- `เวลาที่ใช้โดยประมาณ` ประเมินจาก keyword กลางใน commit, diff size และ risk ของ path
- `AI Score` ประเมินเป็นชั่วโมง โดยคิดจาก `25-50%` ของเวลาประมาณ และส่งเข้า custom field เมื่อมี `REDMINE_AI_SCORE_FIELD_ID`
- `เวลาที่ใช้` auto-fill ให้น้อยกว่าเวลาประมาณ และถูก cap รวมต่อวันไม่เกิน `8` ชั่วโมง เมื่อมี `REDMINE_ACTIVITY_ID`
- ถ้า `เวลาที่ใช้` ต่ำกว่า `0.5` หรือ Redmine ไม่รับ time entry ของ issue นั้น โปรแกรมจะข้าม time entry แล้วทำงานต่อ
- ถ้า commit มี description/body โปรแกรมจะเพิ่มเป็น Note ใน issue หลังสร้าง

การคำนวณเวลา:

- `เวลาที่ใช้โดยประมาณ` คิดจากประเภทงานในหัวข้อ commit, จำนวนไฟล์/บรรทัดที่เปลี่ยน, risk ของ path/keyword กลาง เช่น auth, security, permission, database, config, deploy, api, cache, storage, validation และระยะห่างจาก commit ก่อนหน้าในวันเดียวกัน
- commit ประเภท `Merge branch`, `up`, `update` ถูกนับเป็นงานเล็ก `0.25` ชั่วโมง
- งานเอกสาร/typo/readme เริ่มที่ `0.5` ชั่วโมง
- งาน UI/bug/feature/workflow/cross-module จะเพิ่มตาม category และ diff size โดย cap งาน commit ปกติไม่ให้สูงเกินจริงง่าย ๆ
- ถ้า commit อยู่วันเดียวกันและห่างจาก commit ก่อนหน้าไม่มาก โปรแกรมจะ cap estimate แบบนุ่ม ๆ: ไม่เกิน `2` ชั่วโมงเมื่อห่างไม่เกิน `30` นาที, ไม่เกิน `3` ชั่วโมงเมื่อห่างไม่เกิน `90` นาที, และไม่เกิน `5` ชั่วโมงเมื่อห่างไม่เกิน `240` นาที
- commit แรกของวันหรือ commit ที่ diff ใหญ่มากจะไม่ถูก cap ด้วยระยะห่างเวลา
- `AI Score` คิดเป็นชั่วโมงที่ AI ช่วยจาก `25-50%` ของเวลาประมาณ
- `เวลาที่ใช้` เริ่มจาก `เวลาที่ใช้โดยประมาณ - AI Score` แล้วปรับแบบ proportional ถ้าวันเดียวกันรวมเกิน `8` ชั่วโมง

ค่าพวกนี้แก้ผ่าน `.env` ได้ทั้งหมด โดยแต่ละคนควรมี `.env` ของตัวเอง และไฟล์ `.env` ถูก ignore ไม่เข้า git

จำกัดจำนวน:

```bash
python3 main.py --repo /path/to/github/repo --limit 20 --post
```

## Docker

Build image:

```bash
docker build -t redmine-github .
```

Dry run โดย mount git repo เข้า `/repo`:

```bash
docker run --rm --env-file .env -v /path/to/github/repo:/repo redmine-github --repo /repo --since 2026-06-01
```

Post จริง:

```bash
docker run --rm --env-file .env -v /path/to/github/repo:/repo redmine-github --repo /repo --since 2026-06-01 --post
```

## โครงสร้าง

```text
Dockerfile                                   container image สำหรับ CLI
.env.example                                 template ENV สำหรับแต่ละคน
main.py                                      entrypoint
redmine_github/cli.py                        CLI arguments
redmine_github/config.py                     อ่าน .env และ environment variables
redmine_github/models.py                     dataclass กลาง
redmine_github/controllers/import_controller.py  flow import commits -> issues
redmine_github/services/git_service.py       อ่าน git log
redmine_github/services/redmine_service.py   POST /issues.json
redmine_github/views/cli_view.py             output ใน terminal
tests.py                                     self-check แบบ stdlib
```
