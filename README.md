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
> - **There is no sign-in. Don't put this on the public internet.** Anyone who can open the page can use it.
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

Your changes are saved in your browser only, so another device or browser starts fresh. The page loads nothing from other servers and sends nothing out.

## Make it yours

| To change | Do this |
| --- | --- |
| Names, colors, theme | Open Settings on the page |
| Which tabs and blocks show, list names, camera names | Edit `config.js` |
| Your own chat page | Put its address in `chatAddress` in `config.js`. The Chat tab then opens it |
| The made-up data | Edit `sample-data.js`, then use **Start over** in Settings |
| The logo | Edit `houseLeaf` in `app/drawings.js`, and `icon.svg` |
| Where data comes from | See below |

### Connect real data

Every page gets its data from `app/store.js`. It asks a "source" for things with two functions, `load(part)` and `save(part, value)`. The one included reads `sample-data.js` and saves in the browser. To use real data, write another object with the same two functions and pass it to `createStore` in `app/main.js`.

Two things to know first:

- `index.html` only lets the page talk to its own files. You need to add your server to the `Content-Security-Policy` line there.
- Real data needs a sign-in, which this project doesn't have.

## What's planned

These are plans, not promises:

- Extra blocks you can switch on, such as ad blocking and service checks
- A camera page for real cameras that works with [TwoKnock](https://github.com/LukaPetty/TwoKnock)
- An example of a real data source
- A Game Mode button, to share one graphics card between games and a local AI

## Tests

- `node --test tests/*.test.js` checks how typed text is read and how data is kept. It needs Node 22 or newer.
- `python3 tests/browser.py` uses every page in a real browser. It needs Playwright for Python.

I ran them with the Chromium and WebKit engines (the ones behind Chrome and Safari) at phone, small phone and computer sizes, in light and dark.

Not tested yet: a real iPhone or Android phone, Firefox, starting it on Windows or a Mac, and screen readers.

## License

The code and drawings are [MIT](LICENSE). The font is Gabarito, under the [SIL Open Font License](fonts/OFL.txt).

This is a personal project. It isn't affiliated with or endorsed by the makers of any product named here.
