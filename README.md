# Crypto Screener Bot

A Python bot that scans DexScreener + CoinGecko for candidate coins, checks
their market stats and contract safety, and sends you a Telegram alert when
one passes your thresholds. Built to run on Android via Pydroid 3, with no
coding experience assumed.

**This is not financial advice, and passing these screens does NOT mean a
coin is safe.** This bot filters out a lot of obvious junk automatically,
but it can't tell you whether a project is legit — that's on you, and every
alert includes a reminder list for exactly that reason.

---

## What it actually checks

**Stage 1 (automated, market data from DexScreener):**
- Market cap above your floor
- 24h volume / market cap ratio above your floor (a proxy for "is anyone
  actually trading this")
- Pair age above your floor
- Liquidity above your floor

**Stage 2 (automated, contract data from GoPlus Security):**
- Not a honeypot (a contract that lets you buy but not sell)
- Supply is not mintable (owner can't print more tokens out of thin air)
- No owner/authority control over balances (mint/freeze/hidden-owner type flags)
- Top 10 holders own less than your limit (concentration risk)
- (Informational, not a filter) Total holder count is included in every
  alert, so you can see at a glance whether "50% held by top 10" means
  "5 wallets total" or "thousands of wallets." GoPlus doesn't always
  return this number for every token — if it's missing, the alert says
  "unknown" instead of guessing.

**Stage 3 (manual — you do this, the bot just reminds you):**
- Is there a real product, not just a website and a whitepaper?
- Search "\<coin\> scam" / "\<coin\> rug" and skim recent results
- Does social engagement look genuine or bought/bot-driven?
- Is the team doxxed / audited / backed by anyone reputable?
- Is liquidity locked, and for how long?

Only coins that pass Stage 1 **and** Stage 2 get a Telegram alert, and every
alert includes the Stage 3 checklist as a reminder.

---

## Part 1 — Get a Telegram bot token and chat ID

You said you've already done this, but here's the full version in case you
need to redo it or share this with someone else:

1. In Telegram, message **@BotFather** → send `/newbot` → follow the
   prompts (pick a name, then a username ending in `bot`). BotFather will
   reply with a token that looks like `123456789:AAExampleTokenXXXXXXXXXXXXXXXXXXXXX`.
   Save that somewhere — this is your `TELEGRAM_BOT_TOKEN`.
2. Message **@userinfobot** → it replies with your numeric user ID, e.g.
   `987654321`. That's your `TELEGRAM_CHAT_ID`.
3. **Important:** open a chat with your new bot (search its username) and
   send it any message, e.g. "hi". Telegram bots can't message you until
   you've messaged them first.

---

## Part 2 — Set up Pydroid 3 on Android

1. Install **Pydroid 3** from the Play Store if you don't have it.
2. Open Pydroid 3 → tap the menu (☰) → **Pip** → install these two packages
   one at a time (search box, then "Install"):
   - `requests`
   - `python-dotenv`
3. Get the bot files onto your phone:
   - Download the zip you were given and extract it somewhere accessible,
     e.g. `Internal Storage/crypto_screener_bot/` (most file manager apps
     can unzip; if not, install a free file manager like "Files" or "ZArchiver").
   - You should end up with a folder containing `bot.py`, `config.py`,
     `data_sources.py`, `safety_checks.py`, `funnel.py`,
     `telegram_sender.py`, `requirements.txt`, `.env.example`, and this
     README.
4. In Pydroid 3, use the built-in file browser (folder icon, top left) to
   navigate to that folder and open `bot.py`. Keep it open — you'll run it
   from here.

---

## Part 3 — Configure your thresholds

1. In the same folder as `bot.py`, make a copy of `.env.example` and rename
   the copy to exactly `.env` (not `.env.example`, not `.env.txt` — just
   `.env`). Most Android file managers let you long-press → rename.
   - If your file manager insists on adding `.txt`, rename it again inside
     Pydroid 3's file browser instead, which doesn't add extensions.
2. Open `.env` in Pydroid 3 (or any text editor) and fill in:
   - `TELEGRAM_BOT_TOKEN` — the token from BotFather
   - `TELEGRAM_CHAT_ID` — your ID from @userinfobot
3. The other values are already set to sensible defaults matching a
   "medium risk" profile:

   | Setting | Default | Meaning |
   |---|---|---|
   | `MIN_MARKET_CAP` | 300000 | Minimum market cap in USD |
   | `MIN_VOLUME_MCAP_RATIO` | 0.10 | Minimum 24h volume ÷ market cap (10%) |
   | `MIN_AGE_DAYS` | 2 | Minimum pair age in days |
   | `MIN_LIQUIDITY` | 10000 | Minimum liquidity in USD |
   | `MAX_TOP10_HOLDER_PCT` | 50 | Max % of supply top 10 holders may own |
   | `CHAINS` | ethereum,bsc,base,solana | Chains to scan |
   | `POLL_INTERVAL_SECONDS` | 900 | Seconds between scans (900 = 15 min) |

   Change any of these directly in `.env` — no code editing needed. Lower
   thresholds = more (riskier) alerts; higher thresholds = fewer (safer) alerts.

4. Save the file.

---

## Part 4 — Run it

**First, always do a test run with `--once`** so you can see what's
happening without leaving it running:

1. In Pydroid 3, open `bot.py`.
2. Tap the "Run" (▶) button — by default this runs with no arguments,
   which starts the infinite loop. To pass `--once` instead:
   - Look for Pydroid 3's run-arguments option (usually the ▶ button has a
     dropdown or a settings/gear icon next to it, or you can run it once via
     the built-in terminal — see below).
   - **Easiest method:** open Pydroid 3's built-in **Terminal** (menu ☰ →
     Terminal) and run:
     ```
     cd /storage/emulated/0/crypto_screener_bot
     python bot.py --once
     ```
     (adjust the path to wherever you put the folder)
3. Check the output. You should see a startup banner showing your masked
   bot token and chat ID — if either says `(EMPTY - CHECK YOUR .env FILE)`,
   your `.env` isn't being read (see Troubleshooting below).
4. If any coins pass Stage 1 + 2, you'll get a Telegram message. If none do
   this run, that's normal — it depends on what's trending right now, and
   the thresholds are deliberately not trivial to pass.

**To run continuously**, run `bot.py` without `--once` (either via the ▶
button or `python bot.py` in the Terminal). It will scan immediately, then
every `POLL_INTERVAL_SECONDS` after that, forever, until you stop it.

**Keeping it running on Android:** phones aggressively kill background
apps to save battery. For anything beyond short test runs, keep Pydroid 3
in the foreground, or (better long-term) move this to a free VPS — see
Part 5. Android is genuinely not a great place to run a 24/7 background
loop.

---

## Part 4.5 — Running it on Termux + Acode instead of Pydroid 3

Termux (a real terminal/Linux environment for Android) plus Acode (a code
editor) is a solid alternative to Pydroid 3, and arguably a better one —
Termux is a genuine shell, not a sandboxed Python IDE, so it behaves more
predictably. **No code changes are needed** — the same files you already
have work as-is.

### Install Termux

Get Termux from **F-Droid**, not the Google Play Store — the Play Store
build is outdated and no longer maintained:
`https://f-droid.org/packages/com.termux/`

If you also want Acode as your editor, install it from the Play Store or
F-Droid as normal — it's a standalone text editor and needs no special
setup.

### Set up the bot

1. In Termux, install Python and git:
   ```
   pkg update && pkg upgrade
   pkg install python git
   ```
2. Give Termux access to your phone's shared storage (so Acode and Termux
   can both see the same folder):
   ```
   termux-setup-storage
   ```
   (Approve the permission prompt.) This creates a `~/storage/shared`
   folder linked to your phone's normal storage.
3. Put the bot folder somewhere under `~/storage/shared/` (e.g. extract
   the zip there with your file manager, or `unzip` it directly in
   Termux), then `cd` into it:
   ```
   cd ~/storage/shared/crypto_screener_bot
   ```
4. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
   If a package fails to build from source (rare for `requests` /
   `python-dotenv`, which are lightweight), run
   `pkg install build-essential python3-dev` first and retry.
5. Set up `.env` exactly as in Part 3. You can edit it directly in Acode
   (open the folder from Acode's file picker — since it's under
   `~/storage/shared/`, Acode can see it), or with a terminal editor:
   ```
   cp .env.example .env
   nano .env
   ```
6. Test it:
   ```
   python bot.py --once
   ```

### Keeping it running

Android aggressively kills background processes to save battery, and this
affects Termux too — even with the mitigations below, this is a known,
unresolved limitation (Android 15 in particular has gotten more
aggressive about it), not a sign you've misconfigured something. For
genuine 24/7 uptime, the VPS route in Part 5 is more reliable. That said,
for running while you're actively using your phone, or scheduled/periodic
checks, these help a lot:

- **Acquire a wake-lock** before starting the bot, so Termux asks Android
  not to sleep the CPU while it runs:
  ```
  termux-wake-lock
  python bot.py
  ```
  (Requires the Termux:API app + `pkg install termux-api` for the
  `termux-wake-lock` command to exist.)
- **Disable battery optimization for Termux:** Android Settings → Apps →
  Termux → Battery → set to "Unrestricted." Some phone brands (Samsung,
  Xiaomi, etc.) have an additional "never sleeping apps" list under
  Battery/Device Care — add Termux there too if it exists.
- **Run inside `tmux`** so the bot survives you closing the Termux app
  window (though not necessarily Android fully killing the process):
  ```
  pkg install tmux
  tmux new -s screener
  # inside the tmux session:
  termux-wake-lock
  python bot.py
  # detach with Ctrl+B then D — the session keeps running
  ```
  Reopen Termux later and run `tmux attach -t screener` to check on it.
- **Auto-start on phone reboot** with the **Termux:Boot** add-on app
  (install from F-Droid, launch it once so Android allows it to run at
  boot), then create `~/.termux/boot/start-bot`:
  ```
  #!/data/data/com.termux/files/usr/bin/sh
  termux-wake-lock
  cd ~/storage/shared/crypto_screener_bot
  python bot.py
  ```
  and make it executable: `chmod +x ~/.termux/boot/start-bot`

If you find the bot keeps getting killed despite all of the above, that's
your sign to move it to the free VPS in Part 5 — it's a real fix for a
real Android limitation, not a bug in the bot.

---

## Part 5 — Moving to a free VPS

For a bot that needs to run 24/7, a phone is genuinely not a great fit —
Android kills background apps to save battery, and Pydroid 3 isn't
designed to survive that. A small always-on VPS is the right long-term
home. Here's the current best free option and exact setup steps.

### Which free VPS to use

**Oracle Cloud's "Always Free" tier** is the best genuinely-free-forever
option available right now — not a trial, not a 12-month countdown. As of
mid-2026 the Arm-based "Always Free" allowance is 2 OCPUs and 12GB of RAM
(this was reduced from a larger allowance in June 2026, so ignore older
guides quoting bigger numbers), plus 200GB of block storage and 10TB/month
of egress — vastly more than this bot needs. A tiny Python polling loop
like this one comfortably fits on a fraction of that.

Two caveats worth knowing up front:
- Sign-up requires a credit card for identity verification, but you are
  not charged for staying within the Always Free limits.
- Oracle can reclaim an Always Free instance if it sits completely idle —
  a bot that's actually running and making network calls every 15 minutes
  won't trigger this.

(Alternatives if Oracle's sign-up gives you trouble: Google Cloud's free
tier includes a small always-on `e2-micro` instance in limited regions;
AWS's free tier gives 12 months of a `t2.micro`/`t3.micro` instance free,
then starts charging. Oracle is the only one that's free indefinitely with
no expiry.)

### Setting it up

1. **Create the instance.** Sign up at [oracle.com/cloud/free](https://www.oracle.com/cloud/free/).
   In the console, create a new Compute Instance:
   - Shape: choose an **Ampere (Arm) A1** shape (this is the "Always Free"
     eligible one) — 1 OCPU / 6GB RAM is more than enough for this bot.
   - Image: **Ubuntu** (22.04 or newer) is the simplest choice.
   - Under "Add SSH keys," either upload a public key you already have or
     let Oracle generate a key pair for you and download the private key
     (`.pem` file) — you'll need it to log in.
   - If your home region shows "out of host capacity" for Arm shapes, try
     a different region, or retry later — this is a known, temporary
     Oracle-side capacity limit, not something wrong on your end.

2. **Connect to it.** From a computer (this step is much easier on a
   laptop/desktop than a phone):
   ```
   ssh -i /path/to/your-key.pem ubuntu@<your-instance-public-ip>
   ```
   (The instance's public IP is shown on its details page in the Oracle
   console.)

3. **Install Python and dependencies:**
   ```
   sudo apt update
   sudo apt install -y python3 python3-pip python3-venv unzip
   ```

4. **Get the bot files onto the VPS.** Easiest is to re-download the zip
   directly on the VPS if you have a link, or upload it from your
   computer:
   ```
   scp -i /path/to/your-key.pem crypto_screener_bot.zip ubuntu@<your-instance-public-ip>:~/
   ```
   Then on the VPS:
   ```
   unzip crypto_screener_bot.zip
   cd crypto_screener_bot
   ```

5. **Install dependencies in a virtual environment** (keeps things clean):
   ```
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

6. **Create your `.env`** exactly as in Part 3 — copy `.env.example` to
   `.env` and fill in your real `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`:
   ```
   cp .env.example .env
   nano .env
   ```
   (`nano` is a simple terminal text editor — edit the values, then
   `Ctrl+O`, Enter, `Ctrl+X` to save and exit.)

7. **Test it with a single scan pass:**
   ```
   python3 bot.py --once
   ```
   Confirm the startup banner shows your real (masked) token/chat ID and
   that it completes without errors.

8. **Run it permanently with systemd**, so it survives reboots and
   restarts automatically if it ever crashes. Create a service file:
   ```
   sudo nano /etc/systemd/system/crypto-screener-bot.service
   ```
   Paste this in (adjust the paths if your username or folder differs):
   ```ini
   [Unit]
   Description=Crypto Screener Bot
   After=network-online.target
   Wants=network-online.target

   [Service]
   Type=simple
   User=ubuntu
   WorkingDirectory=/home/ubuntu/crypto_screener_bot
   ExecStart=/home/ubuntu/crypto_screener_bot/venv/bin/python3 /home/ubuntu/crypto_screener_bot/bot.py
   Restart=on-failure
   RestartSec=30

   [Install]
   WantedBy=multi-user.target
   ```
   Then enable and start it:
   ```
   sudo systemctl daemon-reload
   sudo systemctl enable crypto-screener-bot
   sudo systemctl start crypto-screener-bot
   ```

9. **Check it's running and see live logs:**
   ```
   sudo systemctl status crypto-screener-bot
   journalctl -u crypto-screener-bot -f
   ```
   (`Ctrl+C` to stop watching logs — the bot keeps running in the
   background either way.)

10. **To update the bot later** (new thresholds, code changes), edit the
    files, then:
    ```
    sudo systemctl restart crypto-screener-bot
    ```

From here it runs indefinitely, restarts itself on failure or reboot, and
you don't need to touch your phone or Pydroid 3 again unless you want to
change settings. Nothing about the bot's code or `.env` format changes
between Pydroid and a VPS — it's the exact same files.

---

## Troubleshooting

**Startup banner shows `(EMPTY - CHECK YOUR .env FILE)` for the token or chat ID**
- Your `.env` file either doesn't exist, is misnamed (check for a hidden
  `.txt` extension), or isn't in the same folder as `bot.py`. The startup
  banner prints the exact path it checked (`.env path checked:`) — go look
  at that folder and confirm the file is really there.

**Telegram send fails with a printed error body**
- The bot always prints Telegram's actual error response, not just a
  generic failure. Common ones:
  - `"chat not found"` → your `TELEGRAM_CHAT_ID` is wrong, or you haven't
    messaged your bot yet (Part 1, step 3).
  - `404` → your `TELEGRAM_BOT_TOKEN` is wrong or has extra whitespace.
  - `"can't parse entities"` → this shouldn't happen (all text is
    HTML-escaped before sending), but if it does, it means a source is
    returning something unexpected — worth reporting.

**No alerts ever come through**
- This is expected behavior a lot of the time, not a bug. The thresholds
  are intentionally selective. Check the console output — it prints how
  many candidates were found and how many passed Stage 1 / Stage 2 each
  scan. If Stage 1 pass count is consistently 0, consider loosening your
  thresholds in `.env`. If Stage 1 passes but Stage 2 doesn't, check the
  printed failure reasons — often it's holder concentration.

**CoinGecko errors / 429s**
- CoinGecko's free tier is strict. The bot already limits itself to ~5
  trending lookups per scan and backs off immediately on a 429 (skips
  CoinGecko for that scan rather than retrying). This is expected
  occasionally and not something to fix.

**Rerunning shows no new alerts even though you expect some**
- Once a coin is alerted (or fails Stage 2), it's recorded in
  `seen_tokens.json` (in the same folder) so you don't get repeat alerts.
  Coins that fail Stage 1 are *not* recorded, since market data changes
  over time — they'll be re-checked on future scans automatically. If you
  want to reset everything and re-check coins you've already seen, delete
  `seen_tokens.json` (the bot will recreate it).

---

## File overview

| File | Purpose |
|---|---|
| `bot.py` | Main entry point / scan loop (`--once` for a single pass) |
| `config.py` | Loads `.env`, exposes thresholds, prints masked startup banner |
| `data_sources.py` | DexScreener + CoinGecko API calls |
| `safety_checks.py` | GoPlus Security contract/holder checks |
| `funnel.py` | Stage 1 / Stage 2 pass-fail logic + Stage 3 reminder text |
| `telegram_sender.py` | Builds the HTML alert message and sends it |
| `requirements.txt` | Python dependencies |
| `.env.example` | Template for your `.env` config file |

---

## Data sources used (all free, no API key required)

- [DexScreener API](https://docs.dexscreener.com/api/reference) — token
  profiles, boosts, and market data
- [CoinGecko API](https://www.coingecko.com/en/api/documentation) —
  `/search/trending`
- [GoPlus Security API](https://docs.gopluslabs.io/) — contract and
  holder safety data
