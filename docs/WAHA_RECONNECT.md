# Re-linking WhatsApp (WAHA) on the production server

Plain-English guide for the owner. Use it when WhatsApp messages (OTP codes,
job alerts, digests) stop going out, or you get the email "ZedApply WAHA Alert".
You need a Windows PC with PowerShell, and the phone that owns the ZedApply
WhatsApp number.

## What is going on

WAHA is the program on the server that holds the WhatsApp login (the same as
"Linked Devices" on your phone). If WhatsApp logs it out, or the server
restarts and it does not wake up, WAHA stops sending. Nothing is lost:
ZedApply keeps unsent messages in a queue and sends them once WhatsApp is
linked again. Re-linking takes about 5 minutes.

Facts used below (taken from the code):

| Thing | Value |
|---|---|
| Server login | `ssh zedapply` (ubuntu@<OCI_SERVER_IP>) |
| Project folder on server | `~/n8n-docker` |
| Session name | `default` (env `WAHA_SESSION_NAME`, default in `apps/backend/app/core/config.py`) |
| API key header | `X-Api-Key: <your WAHA_API_KEY>` |
| WAHA address inside Docker | `http://waha:3000` |
| Saved login files | `/home/ubuntu/n8n-docker/waha_data/sessions` |

## Step 0: check what state it is in

Open PowerShell and connect:

```powershell
ssh zedapply
cd ~/n8n-docker
docker compose ps
```

`docker compose ps` lists every container and its service name. The service
names here may differ from the repo's `infra/production` files, so read the
NAME / SERVICE column: you want the WAHA one (usually `waha`) and the backend
one (usually `zedcv-backend`). Replace those names in the commands below if
yours differ. If WAHA is not "running", start it with `docker compose up -d waha`.

Ask the backend what WAHA says (no key needed to paste; it reads it from its own settings):

```bash
docker compose exec -T zedcv-backend python -c "import os,httpx;r=httpx.get('http://waha:3000/api/sessions',headers={'X-Api-Key':os.environ['WAHA_API_KEY']});print(r.status_code,r.text)"
```

Look for `"status"` in the reply:

- `WORKING`: all good, nothing to do.
- `STOPPED` or `STARTING`: try Step 1 (restart). No QR code needed.
- `SCAN_QR_CODE` or `FAILED`, or the list is empty: WhatsApp was logged out. Do Step 1, then Step 2 (scan a QR code).

If you have an admin key you can also open
`GET https://api.zedapply.com/api/v1/admin/whatsapp/session` (header
`X-INGEST-API-KEY`) to see the same status, and `/api/v1/health` shows `"waha": true/false`.

## Step 1: restart the session (always try this first)

Still on the server, inside `~/n8n-docker`:

```bash
docker compose exec -T zedcv-backend python -c "import os,httpx;r=httpx.post('http://waha:3000/api/sessions/default/restart',headers={'X-Api-Key':os.environ['WAHA_API_KEY']},timeout=60);print(r.status_code,r.text[:300])"
```

Wait 30 seconds and repeat the status command from Step 0. If it says
`WORKING`, you are done. If it says `SCAN_QR_CODE`, go to Step 2.

Alternative that does the same thing: `docker compose restart zedcv-backend`
(the backend starts the WhatsApp session again when it boots).

## Step 2: scan a new QR code

Choose Route A (click around in a browser) or Route B (commands only).

### Route A: tunnel and the WAHA dashboard

A tunnel makes the server's WAHA page appear on your own PC. It only works if
WAHA's port is published to the server. Check on the server:

```bash
docker compose ps waha
docker port $(docker compose ps -q waha)
```

If you see a line like `3000/tcp -> 0.0.0.0:3001`, the port is published; note
the number on the right (3001 here). If the output is empty, the port is not
published: use Route B.

On your Windows PC open a **new** PowerShell window and keep it open:

```powershell
ssh -L 3000:localhost:3001 zedapply
```

(Use the number you saw: `3000:localhost:<that number>`.) Then in your browser
open `http://localhost:3000/dashboard`. The Swagger API page is at
`http://localhost:3000`. If asked for an API key, paste your `WAHA_API_KEY`
(from `~/n8n-docker/.env` on the server: `grep WAHA_API_KEY ~/n8n-docker/.env`).
In the dashboard open session `default`; if it is not started, press Start. A QR
code appears. Go to "Scan the code" below.

### Route B: commands only

On the server, in `~/n8n-docker`, save the QR code as a picture file:

```bash
docker compose exec -T zedcv-backend python -c "import os,sys,httpx;r=httpx.get('http://waha:3000/api/default/auth/qr',headers={'X-Api-Key':os.environ['WAHA_API_KEY'],'Accept':'image/png'},timeout=30);sys.stdout.buffer.write(r.content) if r.headers.get('content-type','').startswith('image') else sys.exit('No QR yet: status '+str(r.status_code)+' '+r.text[:200])" > ~/qr.png
ls -l ~/qr.png
```

If it says "No QR yet", do Step 1 again, wait 20 seconds and retry. A good
`qr.png` is a few KB in size (not 0 bytes).

Copy it to your PC. Open a **second** PowerShell window on your PC (not on the server):

```powershell
scp zedapply:~/qr.png .
start qr.png
```

### Scan the code

QR codes expire after about 20 seconds, so be ready first.

1. On the phone with the ZedApply WhatsApp number: WhatsApp > Settings (or the
   three dots) > **Linked devices** > **Link a device**.
2. Point the camera at the QR code on your PC screen.
3. Wait for the phone to say it is linked.

If the code expired, fetch a fresh one (repeat the Route B command, then `scp` again).

## Step 3: check it worked

On the server:

```bash
docker compose exec -T zedcv-backend python -c "import os,httpx;r=httpx.get('http://waha:3000/api/sessions',headers={'X-Api-Key':os.environ['WAHA_API_KEY']});print(r.text)"
```

You want `"status":"WORKING"`. Then `curl -s https://api.zedapply.com/api/v1/health`
should show `"waha": true`. Queued messages are retried automatically within a
few minutes. To send them right now, call the queue drain
(`POST /api/v1/admin/whatsapp/queue/drain`) or just wait.

## If it still will not work

- Look at WAHA's own log: `docker compose logs waha --tail 80`.
- Last resort, clear the saved login so you start fresh, then redo Step 1 and Step 2:

  ```bash
  docker compose stop waha
  sudo mv /home/ubuntu/n8n-docker/waha_data/sessions /home/ubuntu/n8n-docker/waha_data/sessions.old
  docker compose up -d waha
  ```

  (The old folder is kept as a backup; delete it later once WhatsApp works.)
- Make sure the phone is online and WhatsApp on it is up to date. If WhatsApp
  banned or limited the number, linking will keep failing: contact WhatsApp support.
- Background reading: `AGENTS.md` section 3.3 and `DEPLOY.md` ("WAHA recovery").
