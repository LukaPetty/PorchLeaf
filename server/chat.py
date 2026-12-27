"""The optional link from the home server to your own AI: llama.cpp, Ollama, LM Studio, or another program that speaks the same
OpenAI-style language.

The server writes down an answer while it grows, so a locked phone or a reload loses nothing. It only connects to this computer or
to an address at home. The AI gets the messages of one chat and nothing else: no lists, calendar, cameras or reminders, and no way
to change anything. What it sends back is treated as text from a stranger."""
import contextlib, hashlib, http.client, json, re, secrets, socket, ssl, threading, time
import services
from services import Failed, Service, Trouble, WORDS, plain

MAX_CHATS, MAX_MESSAGES, MAX_WORDS, STORED_MOST = 100, 200, 8000, 5000000   # chats for one person, messages in one chat, letters in one message, letters one person can store
MAX_ANSWERS = 3                                                # answers being written at once, for the whole household. One person gets one
ANSWER_LASTS, SILENT_LASTS, ANSWER_MOST = 1200, 300, 60000     # seconds for one answer, seconds without a sign of life (a model may have to load first), letters in one answer
LINE_MOST, STREAM_MOST = 1048576, 33554432                     # bytes in one piece and in everything the program sends for one answer, thinking included
SAVE_EVERY = 2                                                 # seconds between two saves of an answer that is still growing
CONTEXT = 4096                                                 # tokens a model is expected to hold, if the settings file doesn't say
TELL = ('You are a helpful assistant on a private dashboard for one household. You can only talk. You can’t see or change the household’s lists, '
    'reminders, calendar, cameras or settings, and you can’t go online. Say so if someone asks for that.')
WORDS.update({'not-home': 'The address of %s isn’t at home. It can only be this computer or a private address.', 'key': '%s didn’t accept the key in the settings file.',
    'no-model': '%s doesn’t know the model in the settings file.', 'loading': '%s is busy or still loading its model. Try again in a moment.', 'context': 'This chat is too long for the model. Start a new chat, or ask the owner to set “context” in the settings file.',
    'too-long': 'That message is too long for this model. Make it shorter.', 'stopped': 'You stopped this answer.', 'cut': 'This answer was cut off.', 'long': 'This answer got too long and was stopped here.', 'length': 'The answer ends here because it reached the model’s limit.',
    'thought': 'The model used up its limit while thinking, so there is no answer. Try a simpler question.', 'empty': 'The AI sent no answer. The message may be too long for it.'})

def tokens(words): return len(words.encode('utf-8', 'replace')) // 3 + 8   # a careful guess: most models need fewer
def letters(words):
    """Text without hidden letters that can fool the reader. Two halves of one emoji that came in different pieces are one again."""
    words = words.encode('utf-16-le', 'surrogatepass').decode('utf-16-le', 'replace').replace('\r\n', '\n')
    return re.sub('[\x00-\x08\x0b-\x1f\x7f-\x9f‪-‮⁦-⁩]', '', words)
class Thinking:
    """Takes "<think>...</think>" at the start of an answer out of it. Some programs leave a model's thinking in the text."""
    def __init__(self): self.held, self.place, self.seen = '', 'start', False
    def take(self, words):
        if self.place == 'after': return words
        self.held += words
        if self.place == 'start':
            begun = self.held.lstrip()
            if '<think>'.startswith(begun[:7]) and len(begun) < 7: return ''   # can still become one
            if not begun.startswith('<think>'): self.place = 'after'; words, self.held = self.held, ''; return words
            self.place, self.held, self.seen = 'inside', begun[7:], True
        _, end, after = self.held.partition('</think>')
        if not end: self.held = self.held[-7:]; return ''
        self.place, self.held = 'after', ''; return after
    def rest(self):
        """What was held back when the answer ended."""
        return self.held if self.place == 'start' else ''

class Job:
    """One answer that is being written."""
    def __init__(self, person, chat, message): self.person, self.chat, self.message, self.text, self.thinking, self.why, self.wire, self.over = person, chat, message, '', False, '', None, threading.Event()
    def stop(self, why):
        """Ends the request itself, so the program stops working too."""
        self.why = self.why or why; wire = self.wire
        if wire:
            with contextlib.suppress(Exception): wire.shutdown(socket.SHUT_RDWR)
class Chat(Service):
    def __init__(self, name, _, values):
        where = services.address(re.sub(r'/v1/?$', '', values.get('address', '')))
        if not where: raise Trouble('[chat] needs an address like http://127.0.0.1:11434, with nothing after it.')
        super().__init__(name, where, values.get('key', '')); self.model, self.pin = values.get('model', ''), re.sub('[: ]', '', values.get('fingerprint', '')).lower()
        if not self.model or len(self.model) > 300 or not self.model.isprintable(): raise Trouble('[chat] needs model = the name of the model, as your program shows it.')
        if len(self.secret) > 500 or not all(' ' < letter <= '~' for letter in self.secret): raise Trouble('The key in [chat] has a space or a letter that can’t be used.')
        if self.pin and (where[0] != 'https' or not re.fullmatch('[0-9a-f]{64}', self.pin)): raise Trouble('The fingerprint in [chat] must be the SHA-256 fingerprint of an https certificate, 64 letters and digits.')
        def size(line, low, high, normal):
            value = values.get(line, '')
            if value and not (re.fullmatch('[0-9]{1,7}', value) and low <= int(value) <= high): raise Trouble('%s in [chat] must be a number of tokens from %d to %d.' % (line, low, high))
            return int(value) if value else normal
        self.context, self.answer = size('context', 1024, 2000000, CONTEXT), size('answer', 16, 100000, 0)
        if self.answer > self.context * 3 // 4: raise Trouble('answer in [chat] leaves too little room for the question. It can be at most three quarters of context, which is %d.' % self.context)
        tell = values.get('instructions', '').strip(); self.tell = '' if tell.lower() == 'none' else tell or TELL
        if len(self.tell) > 2000 or tokens(self.tell) > self.context // 4: raise Trouble('instructions in [chat] are too long. Use at most 2000 letters, and a quarter of context.')
        self.data, self.jobs, self.jobs_lock = None, {}, threading.Lock()   # jobs: {number of the message: Job}
    def cloud(self): return bool(re.search(r'[:-]cloud$', self.model.lower()))   # what Ollama calls the models that run on its own servers

    # ---------- Going there ----------
    def trust(self):
        context = ssl.create_default_context()
        if self.pin: context.check_hostname, context.verify_mode = False, ssl.CERT_NONE   # exactly one certificate is accepted instead, below
        return context
    def met(self, wire):
        if self.pin and hashlib.sha256(wire.getpeercert(binary_form=True) or b'').hexdigest() != self.pin: raise Failed('certificate')
    def line(self, left):
        scheme, host, port = self.where; end = time.monotonic() + left; wire, _ = services.reach(host, port, left, services.home, 'not-home'); wire.settimeout(max(.1, end - time.monotonic()))
        if scheme == 'https':
            wire = self.trust().wrap_socket(wire, server_hostname=host, do_handshake_on_connect=False)
            try: wire.do_handshake()
            except BaseException: wire.close(); raise
        line = (http.client.HTTPSConnection if scheme == 'https' else http.client.HTTPConnection)(host, port, timeout=left); line.sock = wire; return line
    def headers(self): return {'Authorization': 'Bearer ' + self.secret} if self.secret else {}

    # ---------- One answer ----------
    def fitting(self, before):
        """The newest messages that fit, and how many older ones don't. "before": [(who, text), ...], and the last one is the question."""
        room = self.context - (self.answer or self.context // 3) - (tokens(self.tell) if self.tell else 0); at = len(before)
        if tokens(before[-1][1]) * 3 // 4 > room: raise Failed('too-long')
        while at and (at == len(before) or room >= tokens(before[at - 1][1])): at -= 1; room -= tokens(before[at][1])
        while at < len(before) - 1 and before[at][0] != 'you': at += 1   # models want a question first
        return before[at:], at
    def begin(self, job, before):
        """Starts writing. "before" already went through fitting()."""
        with self.jobs_lock:
            if self.closed: raise Failed('no-answer')
            self.jobs[job.message] = job
        try: threading.Thread(target=self.write, args=(job, before), daemon=True).start()
        except RuntimeError:
            with self.jobs_lock: del self.jobs[job.message]
            raise Failed('loading') from None
    def write(self, job, before):
        state = 'cut'
        try: state = self.stream(job, before)
        except Failed as error: state = error.why
        except Exception as error: self.say('%s: a mistake while reading an answer: %s' % (self.name, type(error).__name__)); state = 'odd'
        state = job.why or state
        if state in ('no-answer', 'slow', 'odd') and job.text: state = 'cut'
        if state not in ('done', 'stopped', 'gone', 'length', 'long', 'thought', 'empty'): self.say('%s: %s' % (self.name, state))
        try: self.keep(job, state)
        except Exception as error: self.say('an answer could not be saved: ' + type(error).__name__)   # the next start marks it as cut off
        finally:
            with self.jobs_lock: self.jobs.pop(job.message, None)
            job.over.set()
    def keep(self, job, state='going'):
        with self.data.write() as c: kept = c.execute("UPDATE messages SET text=?, state=? WHERE id=? AND state='going'", (job.text, state, job.message)).rowcount
        if not kept: job.stop('gone')   # the chat or the person was removed
    def stream(self, job, before):
        """Reads the answer piece by piece and gives the state it ended in."""
        wants = {'model': self.model, 'messages': ([{'role': 'system', 'content': self.tell}] if self.tell else []) + [{'role': 'user' if who == 'you' else 'assistant', 'content': text} for who, text in before], 'stream': True, **({'max_tokens': self.answer} if self.answer else {})}
        end = time.monotonic() + ANSWER_LASTS; saved, size, finish, half, thinking = time.monotonic(), 0, '', '', Thinking()
        def add(words):
            nonlocal half
            words = half + words; half = words[-1:] if '\ud800' <= words[-1:] <= '\udbff' else ''; words = letters(words[:-1] if half else words)
            if words: job.thinking = False; job.text += words if job.text else words.lstrip()
        def connect(left):
            made = self.line(min(left, 15)); made.sock.settimeout(SILENT_LASTS); job.wire = made.sock   # from here on it can be stopped
            if job.why: made.close(); raise Failed('cut')
            return made
        with self.open('POST', '/v1/chat/completions', end, wants, self.headers(), lasts=ANSWER_LASTS, connect=connect) as answer:
            if answer.status != 200: raise Failed(self.refused(answer.status, answer.read(65536)))
            if 'text/event-stream' not in (answer.headers.get('Content-Type') or '').lower(): raise Failed('odd')
            while True:
                raw = answer.readline(LINE_MOST + 1); size += len(raw)
                if job.why: raise Failed('cut')
                if not raw: break
                if len(raw) > LINE_MOST or size > STREAM_MOST: raise Failed('odd')
                name, _, said = raw.decode('utf-8', 'replace').strip().partition(':')
                if name not in ('data', 'error') or not said.strip(): continue   # an empty line, or a sign of life
                if said.strip() == '[DONE]': finish = finish or 'stop'; break
                try: said = json.loads(said)
                except (ValueError, RecursionError): raise Failed('odd') from None
                if not isinstance(said, dict): raise Failed('odd')
                if name == 'error' or said.get('error'): raise Failed(self.refused(500, json.dumps(said).encode()))
                one = said.get('choices'); one = one[0] if isinstance(one, list) and one and isinstance(one[0], dict) else {}; delta = one.get('delta') if isinstance(one.get('delta'), dict) else {}
                if any(isinstance(delta.get(field), str) and delta[field] for field in ('reasoning_content', 'reasoning')) and not job.text: job.thinking = True   # llama.cpp and LM Studio, and Ollama. Only that it happens, not what it says
                if isinstance(delta.get('content'), str): add(thinking.take(delta['content'])); job.thinking = job.thinking or thinking.seen and not job.text
                if isinstance(one.get('finish_reason'), str): finish = finish or one['finish_reason']
                if len(job.text) > ANSWER_MOST: job.text = job.text[:ANSWER_MOST]; return 'long'
                if time.monotonic() - saved >= SAVE_EVERY: self.keep(job); saved = time.monotonic()
        add(thinking.rest()); thought, job.thinking = job.thinking, False
        if not finish: raise Failed('cut')
        if not job.text.strip(): job.text = ''; return 'thought' if finish == 'length' and thought else 'empty'
        return 'length' if finish == 'length' else 'done'
    @staticmethod
    def refused(status, raw):
        """What a refusal means. Its own words are never shown: they can hold paths and addresses."""
        try: error = json.loads(raw.decode('utf-8', 'replace'))
        except (ValueError, RecursionError): error = None
        error = error.get('error', error) if isinstance(error, dict) else error; kind = str(error.get('type')) if isinstance(error, dict) else ''; words = (str(error.get('message')) if isinstance(error, dict) else str(error)).lower()
        if kind == 'exceed_context_size_error' or 'context' in words and re.search('exceed|too long|too large|overflow|greater than|larger than|not enough|longer than', words): return 'context'
        if status in (401, 403): return 'key'
        if status == 404 or 'model' in words and 'not found' in words: return 'no-model'
        return 'loading' if status in (429, 503) else 'odd'
    # ---------- Stopping ----------
    def stop(self, why, wanted):
        """Stops the answers that are wanted(job), and waits a moment until they are saved."""
        with self.jobs_lock: jobs = [job for job in self.jobs.values() if wanted(job)]
        for job in jobs: job.stop(why)
        for job in jobs: job.over.wait(3)
    def close(self):
        super().close(); self.stop('cut', lambda job: True)
    def look(self): return {}
    def live(self):
        """{number of the message: (its text so far, is it thinking)}"""
        with self.jobs_lock: return {number: (job.text, job.thinking) for number, job in self.jobs.items()}
    # ---------- For the terminal ----------
    def models(self, until):
        status, raw = self.ask('GET', '/v1/models', until, headers=self.headers())
        if status != 200: raise Failed('key' if status in (401, 403) else 'loading' if status == 503 else 'odd')
        return [plain(one.get('id'), 200) for one in services.part(services.understood(raw), 'data', list) if isinstance(one, dict)]
    def check(self, say):
        """Asks which models there are. That makes no model write, and loads none."""
        scheme, host, _ = self.where; near = host == 'localhost' or host.startswith('127.') or host == '::1'
        if scheme == 'http' and not near: say('[chat] Note: over plain http, others on that network could read the chats%s.' % (' and your key' if self.secret else ''))
        if self.cloud(): say('[chat] Note: “%s” looks like a cloud model. What people here type would then leave your home.' % plain(self.model, 100))
        try: names = self.models(time.monotonic() + services.ONE_JOB)
        except Failed as error:
            say('[chat] Not working. %s' % self.words(error.why))
            if error.why == 'certificate' and not self.pin: self.offer(say)
            return False
        if self.model not in names and self.model + ':latest' not in names:
            say('[chat] Your AI answers, but doesn’t list the model “%s”. It lists: %s.' % (plain(self.model, 100), ', '.join(names[:20]) or 'none')); return False
        say('[chat] Works. The program lists the model “%s”. No question was asked.' % plain(self.model, 100)); return True
    def offer(self, say):
        met = []
        class Look(Service):
            line = Chat.line
            def trust(me): context = ssl.create_default_context(); context.check_hostname, context.verify_mode = False, ssl.CERT_NONE; return context
            def met(me, wire): met.append(hashlib.sha256(wire.getpeercert(binary_form=True)).hexdigest()); raise Failed('certificate')
        with contextlib.suppress(Failed):
            with Look(self.name, self.where, '').open('GET', '/', time.monotonic() + services.ONE_ASK): pass
        if met: say('[chat] The certificate that answered has this SHA-256 fingerprint: %s\n       If you are sure this is your own program, add the line: fingerprint = %s' % (met[0], met[0]))
    def words(self, why): said = WORDS[why]; said = said % self.name if '%s' in said else said; return said[0].upper() + said[1:]

# ---------- What is kept ----------
# Added when missing, so data from before the chat keeps working, also with an older PorchLeaf. Removing a person removes their chats.
TABLES = """
CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY, person TEXT NOT NULL REFERENCES people(id) ON DELETE CASCADE, title TEXT NOT NULL, changed INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, chat TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE, who TEXT NOT NULL, text TEXT NOT NULL, state TEXT NOT NULL, left_out INTEGER NOT NULL, op TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS chats_of ON chats(person); CREATE INDEX IF NOT EXISTS messages_of ON messages(chat);
"""
def wake(c): c.execute("UPDATE messages SET state='cut' WHERE state='going'")   # nothing is being written when the server starts
def own(c, person, chat):
    """This person's own chat, or None. Someone else's looks the same as one that never was."""
    return c.execute('SELECT * FROM chats WHERE id=? AND person=?', (chat, person)).fetchone()
def every(c, person):
    going = {r[0] for r in c.execute("SELECT m.chat FROM messages m JOIN chats c ON c.id=m.chat WHERE c.person=? AND m.state='going'", (person,))}
    return [{'id': r['id'], 'title': r['title'], 'changed': r['changed'] * 1000, 'going': r['id'] in going} for r in c.execute('SELECT * FROM chats WHERE person=? ORDER BY changed DESC, rowid DESC', (person,))]
def talk(c, chat):
    """What was said, as the model gets it: [(who, text), ...]. Questions without an answer are put together with the next one."""
    said = []
    for r in c.execute('SELECT who, text FROM messages WHERE chat=? ORDER BY id', (chat,)):
        if not r['text']: continue
        if said and said[-1][0] == r['who']: said[-1] = (r['who'], said[-1][1] + '\n\n' + r['text'])
        else: said.append((r['who'], r['text']))
    return said
def view(c, row, live, words, since=0, size=0):
    """One chat, or only what is new in it: messages after number "since", and of that one the letters after "size"."""
    ids, new = [r[0] for r in c.execute('SELECT id FROM messages WHERE chat=? ORDER BY id', (row['id'],))], []
    for r in c.execute('SELECT * FROM messages WHERE chat=? AND id>=? ORDER BY id', (row['id'], since)):
        job = live.get(r['id']) if r['state'] == 'going' else None; text = job[0] if job else r['text']; at = size if r['id'] == since else 0
        new.append({'id': r['id'], 'who': r['who'], 'text': text[at:], 'from': min(at, len(text)), 'size': len(text), 'state': r['state'], 'left_out': r['left_out'], **({'thinking': job[1]} if job else {}), **({'note': words(r['state'])} if r['state'] not in ('', 'done', 'going') else {})})
    return {'id': row['id'], 'title': row['title'], 'ids': ids, 'messages': new}
def add(c, chat, who, text, state='', left_out=0, op=''): return c.execute('INSERT INTO messages(chat, who, text, state, left_out, op) VALUES(?,?,?,?,?,?)', (chat, who, text, state, left_out, op)).lastrowid
def fresh(c, person, title, now): made = secrets.token_urlsafe(12); c.execute('INSERT INTO chats VALUES(?,?,?,?)', (made, person, title, now)); return made

services.KINDS['chat'] = ('your AI', {'address', 'model', 'key', 'instructions', 'answer', 'context', 'fingerprint'}); services.MAKE['chat'] = Chat
