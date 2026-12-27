# PorchLeaf

The open version of the dashboard from my home AI.

**A colorful home page for your own home AI, made to be changed.**

This is the look of [Myka](https://github.com/LukaPetty/myka), the private AI I built for my household, as a small project you can run yourself. It has six pages: Home, Chat, Security, Lists, Reminders and Settings. It works on a phone and on a computer.

It's a starter. Everything it shows is made up, and you decide what to connect.

> **Please read this first**
>
> - **It's sample data.** The calendar, the weather, the alerts and the events are invented.
> - **Security isn't a security system.** The cameras are drawings. It watches nothing and warns nobody.
> - **There is no AI in it.** Chat is a demo with a few fixed answers, unless you link your own chat page.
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

Without the home server below, your changes are saved in your browser only, so another device or browser starts fresh. The page loads nothing from other servers and sends nothing out. With the home server, it talks only to that server.

## Share lists with your household

An optional small server adds a sign-in, and lists and reminders that everyone in one household shares. It's a small Python program with nothing to install. I tested it on Linux with Python 3.9, 3.12 and 3.14.

1. Run `python3 server/porchleaf.py` in the project folder.
2. Open <http://127.0.0.1:8000> and enter the setup code from the terminal. You become the owner.
3. Go to **Settings → People and devices → Invite someone**. Each link works once, for 24 hours.

A change shows up on the other phones within about 5 seconds. If two people change the same thing, the second one is told and chooses which version to keep. Without a connection nothing is saved, and the page says so.

Shared: lists and reminders. Everything else is still sample data, except the [extra blocks](#extra-blocks) you connect. Looks and read alerts stay on each device.

### Use it on your phones

The server only listens on the computer it runs on, and phones need HTTPS. So you need a private VPN with an HTTPS proxy on that same computer, for example [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) or [Caddy](https://caddyserver.com) inside your VPN.

1. Let the proxy pass your private HTTPS address on to `http://127.0.0.1:8000`, with the original `Host` header.
2. Start the server with that address: `python3 server/porchleaf.py --address https://home.example.net`

It then answers only to that address. Don't use a feature that opens it to the internet, such as Tailscale Funnel or port forwarding. Browsers share cookies between all ports of one address, so don't run anything you don't trust on the same name.

I tried this once with Tailscale Serve and one iPhone, in Safari and as a Home Screen app. I haven't tried Caddy.

### Backups

- **Make one:** `python3 server/porchleaf.py backup ~/porchleaf-backup.db`. It works while the server runs, and never replaces an older file.
- **Put one back:** stop the server, copy the backup over the data file, and start it again. The terminal shows where the data file is. Everyone signs in again, and anyone you removed after the backup is back, so check People.

A backup holds your lists, names and scrambled passwords. Keep it private. The settings file for the extra blocks isn't in it.

### Forgotten password

- **The owner, or anyone:** on the server's computer, run `python3 server/porchleaf.py reset-password "Sam"`. That person is signed out everywhere.
- **Someone else, without the terminal:** the owner removes them and sends a new invite. The shared lists stay.

### What protects it

Passwords need 12 characters and are stored with scrypt. Sign-in cookies can't be read by scripts, and only fingerprints of them are stored. Guessing gets slower and slower, for five minutes at most each time. Someone who keeps guessing can make a new device wait, but not one that has signed in before. Sign-ins end after 30 days without use, or after 180 days.

It uses Python's built-in web server, which isn't made for the open internet. Everyone you invite can see and change every shared list.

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
2. Try it: `python3 server/porchleaf.py check`. It reads each program once and changes nothing.
3. Restart the server. It reads the file only when it starts.

If a program runs on another computer, use an https address with a certificate this computer trusts. With plain http, others on that network could read the password.

### Good to know

- **Service checks:** make a status page in Uptime Kuma with only the checks everyone here may see. Such a page needs no password, so anyone who can reach your Uptime Kuma can read it too. The block can be a minute or two behind. A paused check looks the same as one that stopped, so it says "Not checked lately".
- **Ad blocking:** make the app password in Pi-hole under **Settings → Web interface / API**, in expert mode. Leave `webserver.api.app_sudo` off. In my test the app password could pause blocking without it. It can still do more than this block does, such as changing block lists, so keep it private. Pi-hole itself counts the time, so a pause ends even if this server is off. If you turned blocking off without a timer in Pi-hole, the block says so and offers only to turn it on.
- **Game Mode:** pausing cuts off an answer the AI is writing. It only controls the models llama-swap runs on that computer. Other programs keep the memory they use on the card, and it doesn't start or stop games. An ordinary llama-swap key can do everything llama-swap allows, so keep it private too.
- If a program doesn't answer, its block says "Unknown", never that all is well.

## Make it yours

| To change | Do this |
| --- | --- |
| Names, colors, theme | Open Settings on the page |
| Which tabs and blocks show, list names, camera names | Edit `config.js` |
| Service checks, ad blocking, Game Mode | See [Extra blocks](#extra-blocks) |
| Your own chat page | Put its address in `chatAddress` in `config.js`. The Chat tab then opens it |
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

These are plans, not promises:

- A camera page for real cameras that works with [TwoKnock](https://github.com/LukaPetty/TwoKnock)
- More extra blocks, if people ask for them

## Tests

- `node --test tests/*.test.js` checks how typed text is read and how data is kept. It needs Node 22 or newer.
- `python3 tests/browser.py` uses every page in a real browser. It needs Playwright for Python.
- `python3 tests/server_test.py` checks the home server, also as a stranger and with broken requests.
- `python3 tests/home_browser.py` lets two invented people use the home server at once. It needs Playwright and `openssl`.
- `python3 tests/services_test.py` and `python3 tests/blocks_browser.py` check the extra blocks, with stand-ins for the three programs that also misbehave.

I ran the browser tests with the Chromium and WebKit engines (the ones behind Chrome and Safari) at phone, small phone and computer sizes, in light and dark.

I also tried it with the home server on one real iPhone, for one short test. That was before the extra blocks, so those haven't been on a real phone yet.

The extra blocks were tested against fresh copies of the real programs on Linux. Game Mode ran with a tiny stand-in program instead of an AI model, so I haven't seen it free a real graphics card yet.

Not tested yet: other versions of the three programs, Pi-hole over https, Android phones, Firefox, starting it or the home server on Windows or a Mac, Caddy, weeks of daily use, and screen readers.

## License

The code and drawings are [MIT](LICENSE). The font is Gabarito, under the [SIL Open Font License](fonts/OFL.txt).

This is a personal project. It isn't affiliated with or endorsed by the makers of any product named here.
