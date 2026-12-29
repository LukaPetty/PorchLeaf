# PorchLeaf

The open version of the dashboard from my home AI.

**A colorful home page for your household, made to be changed. Connect the AI you run at home if you have one.**

This is the look of [Myka](https://github.com/Myka-ai-dev/myka), the private AI I built for my household, as a small project you can run yourself. It has six pages: Home, Chat, Security, Lists, Reminders and Settings. It works on a phone and on a computer.

It's a starter. Until you connect something, everything it shows is made up.

> **Please read this first**
>
> - **It starts with sample data.** The calendar, the weather, the alerts and the events are invented until you connect real ones. Home says which parts are real.
> - **Security isn't a security system.** The cameras are drawings, until you [connect Frigate](#real-cameras). Even then it only shows what Frigate saw, and it can miss things.
> - **It doesn't come with an AI.** Chat is a demo with a few fixed answers, until you [connect a model you run yourself](#real-ai-chat) or link your own chat page.
> - **Keep it off the public internet**, with or without the home server below. This is a personal project, and no outside expert has checked its security.
> - **Without the home server there is no sign-in.** Anyone who can open the page can use it.
> - Reminders show up on the page. They don't send anything to your phone.

![Home, Lists and Security on a phone, with sample data](pictures/phone.png)

![Home on a computer, with sample data](pictures/computer.png)

## Start it in 3 steps

You need Python 3 and a current browser. There is nothing to install or build.

1. Download this project and open a terminal in its folder.
2. Run `python3 -m http.server --bind 127.0.0.1 8000`
3. Open <http://127.0.0.1:8000>

Only the computer it runs on can open that address, and that's on purpose. To use it on your phone, put it behind a private VPN that you trust.

Opening `index.html` directly doesn't work, because browsers block parts of pages opened that way.

## What works

- **Lists:** type "2 bags rice, foil" and it adds both. Tick, swipe, change the amount, add a note, and undo.
- **Reminders:** type "Call Alex tomorrow at 5pm" and check the time it understood. They can repeat every day or every week.
- **Home:** slide along the calendar and the weather, tick off a thing, find anything, and see what's new under the bell.
- **Security:** drawn scenes, a day you can slide through, and three modes that decide which sample events count as alerts.
- **Settings:** nine themes, colors for the bar and the logo, rounded or sharp corners, and names.

Without the home server below, your changes are saved in your browser only, so another device or browser starts fresh. The page loads nothing from other servers and sends nothing out. With the home server, it talks only to that server. The home server itself goes to the internet only if you connect a [calendar or the weather](#real-calendar-and-weather).

## Share lists with your household

An optional small server adds a sign-in, and lists and reminders that everyone in one household shares. It's a small Python program with nothing to install. I tested it on Linux with Python 3.9, 3.12 and 3.14.

1. Run `python3 server/porchleaf.py` in the project folder.
2. Open <http://127.0.0.1:8000> and enter the setup code from the terminal. You become the owner.
3. Go to **Settings → People and devices → Invite someone**. Each link works once, for 24 hours.

A change shows up on the other phones within about 5 seconds. If two people change the same thing, the second one is told and chooses which version to keep. Without a connection nothing is saved, and the page says so.

Shared: lists and reminders. Everything else is still sample data, except the [extra blocks](#extra-blocks), the [cameras](#real-cameras), the [calendar and weather](#real-calendar-and-weather) and the [AI chat](#real-ai-chat) you connect. Chats are private to each person. Looks and read alerts stay on each device.

### Use it on your phones

The server only listens on the computer it runs on, and phones need HTTPS. So you need a private VPN with an HTTPS proxy on that same computer, for example [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) or [Caddy](https://caddyserver.com) inside your VPN.

1. Let the proxy pass your private HTTPS address on to `http://127.0.0.1:8000`, with the original `Host` header.
2. Start the server with that address: `python3 server/porchleaf.py --address https://home.example.net`

It then answers only to that address. Don't use a feature that opens it to the internet, such as Tailscale Funnel or port forwarding. Browsers share cookies between all ports of one address, so don't run anything you don't trust on the same name.

I tried this once with Tailscale Serve and one iPhone, in Safari and as a Home Screen app. I haven't tried Caddy.

### Backups

- **Make one:** `python3 server/porchleaf.py backup ~/porchleaf-backup.db`. It works while the server runs, and never replaces an older file.
- **Put one back:** stop the server, copy the backup over the data file, and start it again. The terminal shows where the data file is. Everyone signs in again, and anyone you removed after the backup is back, so check People.

A backup holds your lists, names, scrambled passwords, and which cameras are muted or private. Keep it private. After you put one back, check the private cameras: they are as they were on the day of the backup. The settings file `services.ini` and the chats with your AI aren't in it.

### Forgotten password

- **The owner, or anyone:** on the server's computer, run `python3 server/porchleaf.py reset-password "Sam"`. That person is signed out everywhere.
- **Someone else, without the terminal:** the owner removes them and sends a new invite. The shared lists stay, but their chats with the AI are deleted.

### What protects it

Passwords need 12 characters and are stored with scrypt. Sign-in cookies can't be read by scripts, and only fingerprints of them are stored. Guessing gets slower and slower, for five minutes at most each time. Someone who keeps guessing can make a new device wait, but not one that has signed in before. Sign-ins end after 30 days without use, or after 180 days.

It uses Python's built-in web server, which isn't made for the open internet. Everyone you invite can see and change every shared list, but not each other's chats.

## Extra blocks

Home can show three more blocks: service checks, ad blocking and Game Mode. They are off until you add their names to `tiles` in `config.js`:

`tiles: ['calendar', 'weather', 'lists', 'checks', 'adblock', 'gamemode'],`

| Block | Works with | What it does | I tested it with |
| --- | --- | --- | --- |
| `checks` | [Uptime Kuma](https://github.com/louislam/uptime-kuma) 2 | Shows what is up, down, in maintenance or not checked lately | 2.5.13 |
| `adblock` | [Pi-hole](https://pi-hole.net) 6 | Shows if blocking is on and how much it blocks. Pauses it for 5 or 30 minutes | Docker 2026.12.0 (FTL 6.9.1) |
| `gamemode` | [llama-swap](https://github.com/mostlygeek/llama-swap) | Unloads its AI models so a game can have the graphics card, and lets them back | v286 |

Without the home server they show a sample, and say so. With it, everyone who is signed in sees all three, including the names of your checks. Only the owner can pause or switch something.

### Connect them

The programs' addresses and passwords go in one private file that the page never gets. Save it as `services.ini` next to your data file. The terminal shows that place when the server starts. Leave out the parts you don't use:

```ini
# The last part of a published status page's address, here /status/home
[checks]
address = http://127.0.0.1:3001
page = home

# An app password, not your own Pi-hole password
[adblock]
address = http://127.0.0.1:8080
password = paste-the-app-password-here

# The key is only needed if llama-swap asks for one
[gamemode]
address = http://127.0.0.1:8081
key =
```

1. Make the file private: `chmod 600 services.ini`. The server refuses a file that other people on the computer can open, or that is inside the project folder. On Windows it can't check who can open it.
2. Try it: `python3 server/porchleaf.py check`. It reads everything in the file once and changes nothing.
3. Restart the server. It reads the file only when it starts.

If a program runs on another computer, use an https address with a certificate this computer trusts. With plain http, others on that network could read the password.

### Good to know

- **Service checks:** make a status page in Uptime Kuma with only the checks everyone here may see. Such a page needs no password, so anyone who can reach your Uptime Kuma can read it too. The block can be a minute or two behind. A paused check looks the same as one that stopped, so it says "Not checked lately".
- **Ad blocking:** make the app password in Pi-hole under **Settings → Web interface / API**, in expert mode. Leave `webserver.api.app_sudo` off. In my test the app password could pause blocking without it. It can still do more than this block does, such as changing block lists, so keep it private. Pi-hole itself counts the time, so a pause ends even if this server is off. If you turned blocking off without a timer in Pi-hole, the block says so and offers only to turn it on.
- **Game Mode:** pausing cuts off an answer the AI is writing. It only controls the models llama-swap runs on that computer. Other programs keep the memory they use on the card, and it doesn't start or stop games. An ordinary llama-swap key can do everything llama-swap allows, so keep it private too.
- If a program doesn't answer, its block says "Unknown", never that all is well.

## Real cameras

The Security page can show the cameras of [Frigate](https://frigate.video), a program that records cameras and notices people, animals and packages. It is off until you set it up, and it needs the home server.

You get pictures that renew every few seconds, today's events with their clips, and buttons for the owner to pause phone alerts, mute a camera or make it private. There is no live video, and nothing here can delete a recording or move a camera.

**Use Frigate 0.18 or newer.** Older versions could show camera passwords to view-only accounts (CVE-2026-75608).

### Connect Frigate

1. In Frigate's settings, make a role that sees only the cameras you want here. Use Frigate's own camera names:

   ```yaml
   auth:
     roles:
       home_view:
         - front_gate
         - side_yard
   ```

2. In Frigate, under **Settings → Users**, make an account with that role and a long password that you use nowhere else.
3. Add this to `services.ini`, the same private file as for the [extra blocks](#connect-them). Each camera line has a short id, Frigate's name and the name to show:

   ```ini
   [cameras]
   address = https://127.0.0.1:8971
   user = porchleaf
   password = paste-the-password-here
   camera one = front_gate, Garden gate
   camera two = side_yard, Side yard
   ```

4. Run `python3 server/porchleaf.py check`. Frigate makes its own certificate, so the first time it says that it can't be trusted and shows its fingerprint. If you are sure that this is your Frigate, add the `fingerprint = ...` line it gives you and run it again.
5. Restart the server.

In Docker, Frigate makes a new certificate when its container is made again, for example after an update. Then the page shows no pictures until you check the new fingerprint and put it in. Giving Frigate your own certificate avoids that. The camera page shows the time at home: the time zone of the server's computer, also on a phone that is somewhere else. To use another one, add a line like `timezone = Europe/Paris`. The [calendar](#real-calendar-and-weather) then uses it too.

Frigate's port 5000 works too, without a user, a password or a fingerprint. But anyone who can reach that port can change everything in Frigate, so use it only if it's open to this computer alone.

### Connect TwoKnock

[TwoKnock](https://github.com/Myka-ai-dev/TwoKnock) sends the phone alerts. It can ask PorchLeaf what is paused, muted or private.

1. Add `feed = 8190` to the `[cameras]` part and restart the server. Any free port from 1024 up will do.
2. Give TwoKnock the address the terminal shows: `ALERT_CONTROL_URL=http://127.0.0.1:8190/alerts`

TwoKnock asks without a password, so every program on that computer can read this list. It holds the time a pause ends and the Frigate names of the muted and private cameras. It can't be read from other computers, and nothing can be changed there. For the same reason, TwoKnock has to run on the same computer. In a Docker container with its own network it can't reach the list.

A change takes up to about 10 seconds to reach TwoKnock. If PorchLeaf is off, TwoKnock goes by the last settings it read. When a pause or mute ends, TwoKnock still sends an alert for a visit that ended less than 5 minutes ago. A visit while a camera was private is never sent.

### What "private" does

- **It hides the camera from everyone in PorchLeaf**, the owner too: the picture, the events and the clips. A clip that is playing stops within about a second, except for the part the phone already has. Phones that have the page open catch up within about 5 seconds.
- What happened while a camera was private stays hidden here, also after you show the camera again.
- With TwoKnock connected, that camera sends no alerts.
- **Frigate keeps recording.** Anyone who can open Frigate itself still sees everything. To stop the recording, turn the camera off in Frigate or pull its plug.

### Good to know

- Everyone who is signed in sees all cameras in your settings file, unless one is private. A camera that isn't in the file is never shown.
- When a camera or Frigate doesn't answer, the picture goes away and the page says since when. An old picture is never shown as a new one.
- A clip is ready about 25 seconds after the event ends. Clips over 150 MB don't play here.
- If a clip doesn't play, look at how your camera records. Every browser plays H.264, but not every one plays H.265.
- While Frigate is connected, the bell and Find use its events.

## Real calendar and weather

Home can show your real calendars and the real weather. Both are off until you set them up, and both need the home server.

**This is the only part of PorchLeaf that goes to the internet.** Everything else stays between your devices, the home server and the programs you connect. Here the home server fetches something from outside:

| | Who it asks | What they see | How often |
| --- | --- | --- | --- |
| Calendar | The company that keeps your calendar | Your home's internet address, and that someone reads this link | About every 10 minutes |
| Weather | [Open-Meteo](https://open-meteo.com/) | Your home's internet address, and your location rounded to about 10 km. It says it deletes its logs after 90 days | About every 30 minutes |

It asks only while someone has Home open. Your phone never talks to these services, and the page never gets a calendar's link or your coordinates.

### Connect a calendar

PorchLeaf reads a private calendar link (ICS, also called iCal). It only reads, so it can't change anything in your calendar.

**The link works like a password.** Anyone who has it can read that calendar, so don't send it around. If it gets out, make a new one or turn it off.

- **Google:** open Google Calendar on a computer, then **Settings**. Under **Settings for my calendars**, choose the calendar, then **Integrate calendar**, and copy the **Secret address in iCal format**. Don't use the public address: for that one, the calendar has to be public. **Reset** there makes a new secret address. A work or school account may not offer it. ([Google's help](https://support.google.com/calendar/answer/37648?hl=en))
- **iCloud:** Apple offers a link only for a **Public Calendar**. Anyone with the link can read it, so I suggest a separate calendar with only what may be seen. In the Calendar app on an iPhone, tap the info button next to that calendar, turn on **Public Calendar**, then tap **Share Link**. Turning **Public Calendar** off ends it. ([Apple's help](https://support.apple.com/guide/iphone/share-icloud-calendars-iph7613c4fb/ios))
- **Outlook.com:** in **Settings → Calendar → Shared calendars**, under **Publish a calendar**, choose the calendar and how much to show, publish it, and copy the **ICS** link. You can unpublish it in the same place. A work account may not allow it. ([Microsoft's help](https://support.microsoft.com/en-us/office/share-your-calendar-in-outlook-com-0fc1cb48-569d-4d1e-ac20-5a9b3f5e6ff2))
- **Others:** any link to an ICS file should work, if it starts with `https://` or `webcal://` and needs no user name or password. `http://` works only for this computer or a private address at home.

Add this to `services.ini`, the same private file as for the [extra blocks](#connect-them). Each calendar line has a short id, the name to show, a comma and the link:

```ini
[calendar]
calendar one = Family, https://calendar.example.com/private-link/basic.ics
calendar two = Work, https://calendar.example.org/another-link.ics
```

Then run `python3 server/porchleaf.py check` and restart the server.

The page shows the times at home, also on a phone that is somewhere else. That is the time zone of the server's computer. To use another one, add a line like `timezone = Europe/Paris`.

### Connect the weather

You need no account and no key. Add this, with a place near you:

```ini
[weather]
latitude = 48.9
longitude = 2.4
place = Paris
unit = C
```

`unit` is `C` or `F`. One digit after the point is enough. The server rounds anything longer before it asks. Then run `check` and restart, as above.

The weather comes from [Open-Meteo.com](https://open-meteo.com/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The page says so, and that has to stay. The free service is [for non-commercial use](https://open-meteo.com/en/terms).

### Good to know

- **Everyone who is signed in sees every calendar you connect**, for the next 7 days: titles, times and the calendar's name. Places, notes, guests and links in an event are dropped when the file is read. An event marked private shows only as "Private event".
- **It never guesses a time.** If it can't read an event for sure, for example because nobody knows its time zone, it leaves the event out and says how many are missing. Look in your calendar app for those.
- If someone changed "this and all following events" in a series, it may show only the first changed one and say that something can't be read.
- If a calendar doesn't answer, the last reading stays for up to a day, with its age. How soon a change of yours reaches the link is up to the calendar's company.
- Weather that can't be renewed goes away after an hour. **Don't rely on this page for storm warnings.** A forecast can be wrong or late.
- At most 10 calendars of 10 MB each, and 300 events. The page says so if there are more.
- The links and the location are only in `services.ini`. They aren't in the page, the terminal's messages or a backup. The one exception is `check`, which shows you the rounded location it asked about.

## Real AI chat

The Chat page can talk to an AI model that runs on a computer in your home. It is off until you set it up, and it needs the home server.

You need a program that runs the model and speaks the OpenAI-style language. The steps below are for [llama.cpp](https://github.com/ggml-org/llama.cpp), [Ollama](https://ollama.com) and [LM Studio](https://lmstudio.ai). PorchLeaf doesn't come with a model and never downloads one.

### Connect your AI

1. Start the program and find the model's name:

   - **llama.cpp:** `llama-server -m your-model.gguf -c 8192 --alias my-model --port 8090`. The name is what you put after `--alias`, and the address is then `http://127.0.0.1:8090`.
   - **Ollama:** it usually runs in the background already, on port 11434. `ollama list` shows the names. How much a chat can hold depends on your graphics card. To set it, start Ollama with `OLLAMA_CONTEXT_LENGTH=8192`.
   - **LM Studio:** switch the server on in the **Developer** tab, or run `lms server start`. It uses port 1234. If you load a model yourself, you can choose its context length there.

2. Add this to `services.ini`, the same private file as for the [extra blocks](#connect-them):

   ```ini
   [chat]
   address = http://127.0.0.1:11434
   model = the-name-of-your-model
   context = 8192
   ```

3. Run `python3 server/porchleaf.py check`. It only asks which models there are, so no model has to load or write anything. It also catches a wrong name, which matters with llama.cpp: that one answers with the model it has loaded, whatever name you ask for.
4. Restart the server.

`context` is how much the model can hold, in tokens. Use the same number as in your program. Without the line, PorchLeaf goes by 4096. These lines are optional:

| Line | What it does |
| --- | --- |
| `key = ...` | The key, if your program asks for one |
| `answer = 1000` | The longest answer, in tokens. Without it, your program decides |
| `instructions = Keep it short.` | Replaces the short text the model gets before every chat. `none` sends nothing |
| `fingerprint = ...` | For https with a certificate the program made itself. `check` shows it |

The address can only be this computer or a private address at home, a private VPN such as Tailscale included. If the AI runs on another computer, others on that network could read the chats over plain http. Use https, a private VPN, or a key at least: without one, anyone on your network can use the model.

### Who can read the chats

- **On the page, only you see your chats.** The owner can't open them there either.
- **Whoever runs the home server could still read the file**, and so could someone who gets hold of that computer. The chats aren't scrambled in it.
- The program that runs the model sees every message, and may keep its own log.
- **Some programs can pass questions on to a cloud model.** Ollama can, if you signed in to it and use a model whose name ends in `cloud`. The page then warns you, but PorchLeaf can only go by the name. To rule it out, turn off the cloud in Ollama, as [its help](https://docs.ollama.com/faq) explains.
- Deleting a chat removes it from the data file. Removing a person deletes all their chats.
- **Chats aren't in a backup.** They are private, and a deleted chat shouldn't live on in one. So if the data file is lost, the chats are lost too.

### Good to know

- **The AI can be wrong, and sound sure.** Don't rely on it for health, money or safety.
- It gets the messages of the open chat and nothing else. It doesn't see your lists, reminders, calendar or cameras, can't go online through PorchLeaf, and can't change anything.
- The home server keeps the answer while it grows. You can lock your phone, reload, or look on another device. **Stop** also ends the work of the AI.
- When a chat gets long, the oldest messages are no longer sent, and the page says so. The count is a careful guess. If `context` here is higher than what your program really uses, llama.cpp refuses with an error, and Ollama leaves out older messages without a word. If a single message is longer than what Ollama really uses, its answer is empty.
- "Thinking" shows while a model thinks first. What it thinks isn't shown or kept. In LM Studio, turn on the setting that separates `reasoning_content` if thinking shows up in an answer.
- Links and pictures in an answer are shown as plain text. Nothing in it is loaded.
- One answer at a time for each person, and three for the household. An answer ends after 20 minutes or 60,000 letters. A message can have 8,000 letters, a chat 200 messages, and a person 100 chats.
- If the server stops in the middle, the half answer stays and is marked as cut off.

## Make it yours

| To change | Do this |
| --- | --- |
| Names, colors, theme | Open Settings on the page |
| Which tabs and blocks show, list names, camera names | Edit `config.js` |
| Service checks, ad blocking, Game Mode | See [Extra blocks](#extra-blocks) |
| Real cameras | See [Real cameras](#real-cameras) |
| Real calendar and weather | See [Real calendar and weather](#real-calendar-and-weather) |
| Real AI chat | See [Real AI chat](#real-ai-chat) |
| Your own chat page | Put its address in `chatAddress` in `config.js`. The Chat tab then opens it, also if you connected an AI |
| The made-up data | Edit `sample-data.js`, then use **Start over** in Settings |
| The logo | Edit `houseLeaf` in `app/drawings.js`, `icon.svg`, and `icon-phone.png` for the iPhone Home Screen |
| Where data comes from | See below |
| What the home server may send | Add new page files to `FILES` in `server/porchleaf.py` |

### Connect real data

Every page gets its data from `app/store.js`. It asks a "source" for things with two functions, `load(part)` and `save(part, value)`. The one included reads `sample-data.js` and saves in the browser. To use real data, write another object with the same two functions and pass it to `createStore` in `app/main.js`.

Two things to know first:

- `index.html` only lets the page talk to its own files. You need to add your server to the `Content-Security-Policy` line there.
- Real data needs a sign-in. The home server has one, and `app/home-server.js` shows how a source for shared data looks.

## What's planned

More extra blocks, if people ask for them. That's a plan, not a promise.

## Tests

- `node --test tests/*.test.js` checks how typed text is read, how data is kept, what the calendar and the weather say, and how an AI's answer is followed and drawn. It needs Node 22 or newer.
- `python3 tests/browser.py` uses every page in a real browser. It needs Playwright for Python.
- `python3 tests/server_test.py` checks the home server, also as a stranger and with broken requests.
- `python3 tests/home_browser.py` lets two invented people use the home server at once. It needs Playwright and `openssl`.
- `python3 tests/services_test.py` and `python3 tests/blocks_browser.py` check the extra blocks, with stand-ins for the three programs that also misbehave.
- `python3 tests/cameras_test.py` and `python3 tests/cameras_browser.py` do the same for the camera page, with a stand-in for Frigate and a drawn test picture.
- `python3 tests/ics_test.py` checks how calendar files are read, also broken and hostile ones. `python3 tests/days_test.py` and `python3 tests/days_browser.py` check the calendar and the weather, with stand-ins for both services that also misbehave.
- `python3 tests/chat_test.py` and `python3 tests/chat_browser.py` check the AI chat, with a pretend AI that also misbehaves and two invented people who try to reach each other's chats. No model is needed.

I ran the browser tests with the Chromium and WebKit engines (the ones behind Chrome and Safari) at phone, small phone and computer sizes, in light and dark.

I also tried it with the home server on one real iPhone, for one short test. That was before the extra blocks, the camera page, the real calendar and weather and the AI chat, so those haven't been on a real phone yet.

The extra blocks were tested against fresh copies of the real programs on Linux. Game Mode ran with a tiny stand-in program instead of an AI model, so I haven't seen it free a real graphics card yet.

The camera page was tested against a fresh copy of Frigate 0.18.4 that watched a public stock video, with both of its ports and a view-only account, and with the real TwoKnock and a pretend phone. **It hasn't run with a real camera yet**, and no real iPhone has played its clips.

I compared the calendar reader with two well-known Python libraries (icalendar and recurring-ical-events) on more than 50,000 made-up calendars. The start times were the same, except that the libraries skipped some extra dates on a day that also had a removed or moved event. End times differed only for some events across a clock change. The weather was tried with the real Open-Meteo, for one big city. **It hasn't read a real Google, iCloud or Outlook calendar yet.** The steps above come from their help pages.

The AI chat was tested with a pretend AI, built after the documentation of llama.cpp, Ollama and LM Studio. It was also tried briefly on Linux with the real llama.cpp (1.2.0-dev) and Ollama 0.40.26, and two very small models (SmolLM2 360M and Qwen3 0.6B). **It hasn't been tried with LM Studio, a bigger model or a real phone yet.** LM Studio's pages don't say what it does with a chat that is too long.

Not tested yet: LM Studio, bigger AI models, other versions of these programs, H.265 recordings, clips over a slow connection, Pi-hole over https, Android phones, Firefox, starting it or the home server on Windows or a Mac, Caddy, weeks of daily use, and screen readers.

## License

The code and drawings are [MIT](LICENSE). The font is Gabarito, under the [SIL Open Font License](fonts/OFL.txt).

This is a personal project. It isn't affiliated with or endorsed by the makers of any product named here.
