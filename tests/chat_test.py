"""Checks the chat with your own AI from the outside, with a pretend AI that also misbehaves, and with invented people. No model is needed.
   python3 tests/chat_test.py"""
import contextlib, io, json, os, shutil, socket, sqlite3, ssl, subprocess, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
from server_test import ALEX, OP, SAM, Base, Phone, ROOT, leaf
import chat, services
from fakes import Brain, line, said

class Chats(Base):
    settings = {}
    def setUp(self): self.brain = Brain(); self.addCleanup(self.brain.stop); super().setUp(); self.sam = self.owner()
    def program(self, **more):
        one = chat.Chat('your AI', None, {'address': 'http://127.0.0.1:%d' % self.brain.where[2], 'model': 'pretend-model', **self.settings, **more}); return {'chat': one}
    def start(self, **more):
        House = leaf.House
        with mock.patch.object(leaf, 'House', lambda data, port, address: House(data, port, address, self.program(**more))): super().start()
        self.ai = self.house.programs['chat']; self.ai.say = self.log.append
    def again(self, **more): self.stop(); self.stop = None; self.start(**more); self.sam.house = self.house
    def say(self, who, text='Hi', chat=None, op=None): return who.ask('/api/chat/ask', {'op': op or str(next(OP)), 'chat': chat, 'text': text})
    def see(self, who, chat, since=0, size=0): return who.ask('/api/chat?id=%s&since=%d&size=%d' % (chat, since, size))
    def wait(self, who, chat, until=lambda last: last['state'] != 'going', seconds=10):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            got = self.see(who, chat)[1]['messages'][-1]
            if until(got): return got
            time.sleep(.02)
        self.fail('it took too long: %s' % got)
    def talk(self, who=None, text='Hi', chat=None):
        status, got = self.say(who or self.sam, text, chat); self.assertEqual(status, 200, got); return got['id'], self.wait(who or self.sam, got['id'])
    def answers(self, plan, end=True): self.brain.plan, self.brain.end = plan, end; return self.talk()[1]

class Answers(Chats):
    def test_a_question_and_its_answer(self):
        status, got = self.say(self.sam, '  Hello\nyou  '); self.assertEqual((status, got['title'], [(m['who'], m['text']) for m in got['messages']][0]), (200, 'Hello you', ('you', 'Hello\nyou'))); last = self.wait(self.sam, got['id'])
        self.assertEqual((last['who'], last['text'], last['state'], last['left_out']), ('ai', 'Hello there.', 'done', 0)); self.assertNotIn('note', last)
        want = self.brain.wants[0]; self.assertEqual((want['model'], want['stream'], want['messages'][0]['role'], want['messages'][1]), ('pretend-model', True, 'system', {'role': 'user', 'content': 'Hello\nyou'})); self.assertEqual(set(want), {'model', 'stream', 'messages'})
        self.talk(text='And then?', chat=got['id']); self.assertEqual([m['role'] for m in self.brain.wants[1]['messages']], ['system', 'user', 'assistant', 'user'])
        self.assertEqual([c['title'] for c in self.sam.ask('/api/chats')[1]['chats']], ['Hello you'])
    def test_only_what_is_new(self):
        self.brain.plan = ['One ', .4, 'two ', .4, 'three']; got = self.say(self.sam)[1]; self.wait(self.sam, got['id'], lambda last: last['text']); number = got['messages'][-1]['id']; text = self.see(self.sam, got['id'])[1]['messages'][-1]['text']
        self.wait(self.sam, got['id']); part = self.see(self.sam, got['id'], number, len(text))[1]; self.assertEqual(len(part['messages']), 1); self.assertEqual(len(part['ids']), 2); self.assertEqual(text + part['messages'][0]['text'], 'One two three'); self.assertEqual(part['messages'][0]['from'], len(text))
        self.assertEqual(self.see(self.sam, got['id'], number, 9999)[1]['messages'][0]['text'], '')
    def test_odd_pieces(self):
        flag = json.dumps(said('🙂')); high, low = flag.replace('\\ude42', ''), flag.replace('\\ud83d', '')
        raw = b': sign of life\n\n' + b'data:' + json.dumps(said('caf')).encode() + b'\r\n\r\n' + b'event: x\nid: 3\ndata: ' + json.dumps(said('é '), ensure_ascii=False).encode()
        half = raw.index('é'.encode()) + 1; self.assertEqual(self.answers([raw[:half], .05, raw[half:half + 9], .05, raw[half + 9:] + b'\n\n', high.join(['data: ', '\n\n']).encode(), .05, low.join(['data: ', '\n\n']).encode()])['text'], 'café 🙂')
    def test_letters_that_fool_the_reader_go(self): self.assertEqual(self.answers(['a‮b\x00c\x1b[31m⁦d\ne\tf', {'choices': [{'delta': {'content': '\ud800'}}]}, 'g'])['text'].replace('�', ''), 'abc[31md\ne\tfg')
    def test_html_stays_text(self): self.assertEqual(self.answers(['<img src=x onerror=alert(1)>'])['text'], '<img src=x onerror=alert(1)>')
    def test_thinking_is_never_shown_or_kept(self):
        for plan in ([said(reasoning_content='secret plan'), .5, 'Yes'], [said(reasoning='secret plan'), .5, 'Yes'], ['<th', 'ink>secret', .5, ' plan</thi', 'nk>\n\nYes'], ['\n<think>secret plan</think>', .5, 'Yes']):
            self.brain.plan = plan; got = self.say(self.sam)[1]; now = self.wait(self.sam, got['id'], lambda last: last.get('thinking')); self.assertEqual(now['text'], ''); self.assertEqual(self.wait(self.sam, got['id'])['text'], 'Yes', plan); self.talk(chat=got['id']); self.assertNotIn('secret', json.dumps(self.brain.wants))
        self.assertNotIn('secret', str(self.rows('SELECT * FROM messages'))); self.assertEqual(self.answers(['<thi', 's> is a tag'])['text'], '<this> is a tag'); self.assertEqual(self.answers(['<th'])['text'], '<th'); self.assertEqual(self.answers(['Use <think>x</think>'])['text'], 'Use <think>x</think>')
    def test_how_it_can_end(self):
        for plan, end, state, text in ((['Half'], False, 'cut', 'Half'), ([], False, 'cut', ''), ([], True, 'empty', ''), (['  \n'], True, 'empty', ''), (['Some', said(finish='length')], True, 'length', 'Some'), ([said(reasoning='x'), said(finish='length')], True, 'thought', ''), (['<think>x', said(finish='length')], True, 'thought', ''),
            (['Half', b'data: {broken\n\n'], True, 'cut', 'Half'), ([b'data: {broken\n\n'], True, 'odd', ''), ([b'data: ["x"]\n\n'], True, 'odd', ''), ([b'data: ' + b'[' * 99999 + b'\n\n'], True, 'odd', ''), ([b'data: {"choices": {"a": 1}}\n\n', b'data: {"choices": [{"delta": []}]}\n\n', b'data: {"choices": [{"delta": {"content": 5}}]}\n\n', 'Fine'], True, 'done', 'Fine'),
            ([{'error': {'message': 'hidden /home/path', 'type': 'server_error'}}], True, 'odd', ''), ([b'error: {"code": 500, "message": "hidden"}\n\n'], True, 'odd', ''), (['Half', {'error': {'message': 'hidden'}}], True, 'cut', 'Half'), (['Done', said(finish='stop')], False, 'done', 'Done')):
            got = self.answers(plan, end); self.assertEqual((got['state'], got['text']), (state, text), str(plan)[:200]); self.assertEqual('note' in got, state != 'done'); self.assertEqual('may be too long' in got.get('note', ''), state == 'empty'); self.assertNotIn('hidden', str(got))
    def test_refusals(self):
        def status(code, body, kind='application/json'): self.brain.trick = lambda h: h.send(code, body, kind) or True; got = self.talk()[1]; self.assertNotIn('hidden', str(got)); return got['state']
        self.assertEqual(status(400, {'error': {'code': 400, 'message': 'request (9000 tokens) exceeds the available context size (4096 tokens), try increasing it', 'type': 'exceed_context_size_error', 'n_prompt_tokens': 9000, 'n_ctx': 4096}}), 'context')
        self.assertEqual(status(400, {'error': 'Trying to keep the first 5000 tokens when context the overflows. hidden'}), 'context'); self.assertEqual(status(404, {'error': {'message': 'model "hidden" not found, try pulling it first', 'type': 'not_found_error'}}), 'no-model')
        self.assertEqual([status(code, {'error': 'hidden'}) for code in (401, 403, 429, 503, 500, 400)], ['key', 'key', 'loading', 'loading', 'odd', 'odd']); self.assertEqual(status(500, b'<html>hidden'), 'odd'); self.assertEqual(status(200, {'choices': [{'message': {'content': 'hidden'}}]}), 'odd'); self.assertEqual(status(200, b'<html>hidden', 'text/html'), 'odd')
        self.brain.trick = lambda h: h.send(302, b'', Location='http://127.0.0.1:%d/v1/chat/completions' % self.brain.where[2]) or True; asked = len(self.brain.asked); self.assertEqual(self.talk()[1]['state'], 'moved'); self.assertEqual(len(self.brain.asked), asked + 1)
        self.assertNotIn('hidden', str(self.log)); self.brain.stop(); self.assertEqual(self.talk()[1]['state'], 'no-answer')
    def test_too_much(self):
        def forever(_):
            while True: yield 'word ' * 200
        def quiet(_):
            while True: yield said(reasoning='x' * 1000)
        with mock.patch.object(chat, 'ANSWER_MOST', 5000): self.brain.plan = forever; self.brain.hung_up.clear(); got = self.talk()[1]; self.assertEqual((got['state'], len(got['text'])), ('long', 5000)); self.assertTrue(self.brain.hung_up.wait(5))
        with mock.patch.object(chat, 'STREAM_MOST', 200000): self.brain.plan = quiet; self.assertEqual(self.talk()[1]['state'], 'odd')
        self.assertEqual(self.answers([{**said('Hi'), 'padding': 'x' * 1100000}])['state'], 'odd')
    def test_it_never_waits_forever(self):
        with mock.patch.object(chat, 'SILENT_LASTS', .4): self.assertEqual(self.answers([20])['state'], 'slow'); self.assertEqual(self.answers(['Half', 20])['state'], 'cut')
        def drip(_):
            while True: yield b':\n\n'; yield .05
        with mock.patch.object(chat, 'ANSWER_LASTS', .8): self.brain.plan = drip; began = time.monotonic(); self.assertEqual(self.talk()[1]['state'], 'slow'); self.assertLess(time.monotonic() - began, 4)
    def test_an_answer_grows_and_is_saved_as_it_does(self):
        with mock.patch.object(chat, 'SAVE_EVERY', .1): self.brain.plan = ['One ', .3, 'two ', .3, 'three', 20]; got = self.say(self.sam)[1]; self.wait(self.sam, got['id'], lambda last: 'three' in last['text']); self.assertTrue(self.rows("SELECT text FROM messages WHERE state='going'")[0][0].startswith('One '))
    def test_try_again(self):
        got = self.answers(['Half'], False); which = self.sam.ask('/api/chats')[1]['chats'][0]['id']; self.brain.plan, self.brain.end = ['Whole'], True
        self.assertEqual(self.sam.ask('/api/chat/again', {'chat': which, 'message': got['id'] - 1})[0], 409); status, now = self.sam.ask('/api/chat/again', {'chat': which, 'message': got['id']}); self.assertEqual(status, 200); self.assertGreater(now['ids'][-1], got['id']); self.assertEqual(self.wait(self.sam, which)['text'], 'Whole'); self.assertEqual(len(self.brain.wants[-1]['messages']), 2)
        self.assertEqual(self.sam.ask('/api/chat/again', {'chat': which, 'message': got['id']})[0], 409)
    def test_the_same_question_sent_twice_is_asked_once(self):
        first = self.say(self.sam, op='abcdefghijklmnop')[1]; second = self.say(self.sam, op='abcdefghijklmnop'); self.assertEqual((second[0], second[1]['id'], second[1]['ids']), (200, first['id'], first['ids'])); self.wait(self.sam, first['id']); self.assertEqual(len(self.brain.wants), 1)
        alex = self.member(self.sam); self.assertNotEqual(self.say(alex, op='abcdefghijklmnop')[1]['id'], first['id'])

class Mistakes(Chats):
    def test_an_ended_answer_never_changes(self):
        got = self.talk()[1]; late = chat.Job('x', 'y', got['id']); late.text = 'late words'; self.ai.keep(late, 'cut'); self.assertEqual(self.rows('SELECT text, state FROM messages')[-1], ('Hello there.', 'done')); self.assertEqual(late.why, 'gone')
    def test_a_mistake_says_nothing_private(self):
        with mock.patch.object(chat.Chat, 'stream', side_effect=ValueError('hidden words')): self.assertEqual(self.talk()[1]['state'], 'odd')
        self.assertIn('ValueError', str(self.log)); self.assertNotIn('hidden', str(self.log))

class Long(Chats):
    settings = {'context': '1024', 'answer': '256', 'instructions': 'none'}
    def test_only_what_fits_is_sent(self):
        self.brain.plan = ['b' * 600]; which = self.talk(text='a' * 600)[0]; self.assertEqual(self.brain.wants[-1]['max_tokens'], 256)
        for n in range(4): last = self.talk(text=str(n) + 'a' * 600, chat=which)[1]
        sent = self.brain.wants[-1]['messages']; self.assertEqual((sent[0]['role'], sent[-1]['content'][0], len(sent)), ('user', '3', 3)); self.assertEqual(last['left_out'], 6); self.assertEqual(len(self.see(self.sam, which)[1]['messages']), 10)
        got = self.say(self.sam, 'x' * 6000, which); self.assertEqual((got[0], got[1]['code']), (413, 'too-long')); self.assertEqual(len(self.see(self.sam, which)[1]['messages']), 10)
    def test_it_starts_with_a_question(self):
        said_, left = self.ai.fitting([('you', 'a' * 900), ('ai', 'b' * 300), ('you', 'c' * 300)]); self.assertEqual((said_, left), ([('you', 'a' * 900), ('ai', 'b' * 300), ('you', 'c' * 300)], 0)); said_, left = self.ai.fitting([('you', 'a' * 2400), ('ai', 'b' * 300), ('you', 'c' * 300)]); self.assertEqual((said_, left), ([('you', 'c' * 300)], 2))
    def test_unanswered_questions_go_along(self):
        self.brain.end = False; self.brain.plan = []; which = self.talk(text='First')[0]; self.brain.end = True; self.brain.plan = ['Ok']; self.talk(text='Second', chat=which); self.assertEqual(self.brain.wants[-1]['messages'], [{'role': 'user', 'content': 'First\n\nSecond'}])

class Private(Chats):
    def test_only_the_person_itself(self):
        alex = self.member(self.sam); mine = self.talk(alex, 'My secret')[0]; number = self.see(alex, mine)[1]['ids'][-1]; before = self.rows('SELECT * FROM messages')
        for who in (self.sam, Phone(self.house)):
            want = 404 if who is self.sam else 401
            for path, body in (('/api/chat?id=%s&since=0&size=0' % mine, None), ('/api/chat/ask', {'op': 'a' * 20, 'chat': mine, 'text': 'x'}), ('/api/chat/again', {'chat': mine, 'message': number}), ('/api/chat/stop', {'chat': mine}), ('/api/chat/remove', {'chat': mine})):
                got = who.ask(path, body); self.assertEqual(got[0], want, path); self.assertNotIn('secret', str(got))
            got = who.ask('/api/chats'); self.assertEqual(got if want == 401 else got[1]['chats'], got if want == 401 else []); self.assertEqual(got[0], 401 if want == 401 else 200)
        self.assertEqual(self.sam.ask('/api/chat/clear', {}), (200, {})); self.assertEqual(self.rows('SELECT * FROM messages'), before); self.assertEqual(self.sam.ask('/api/chat?id=nothing&since=0&size=0')[1], self.sam.ask('/api/chat?id=%s&since=0&size=0' % mine)[1])
    def test_someone_elses_answer_goes_on(self):
        alex = self.member(self.sam); self.brain.plan = ['Slow', 20]; mine = self.say(alex)[1]['id']; self.wait(alex, mine, lambda last: last['text']); self.sam.ask('/api/chat/stop', {'chat': mine}); self.sam.ask('/api/chat/clear', {}); self.assertEqual(self.see(alex, mine)[1]['messages'][-1]['state'], 'going')
        own = self.say(self.sam)[1]['id']; self.wait(self.sam, own, lambda last: last['text']); self.sam.ask('/api/chat/stop', {'chat': own}); self.assertEqual(self.see(alex, mine)[1]['messages'][-1]['state'], 'going')
    def test_deleting(self):
        first, second = self.talk(text='One')[0], self.talk(text='Two')[0]; self.assertEqual(self.sam.ask('/api/chat/remove', {'chat': first}), (200, {})); self.assertEqual(self.see(self.sam, first)[0], 404); self.assertEqual([c['id'] for c in self.sam.ask('/api/chats')[1]['chats']], [second])
        self.sam.ask('/api/chat/clear', {}); self.assertEqual(self.rows('SELECT * FROM messages') + self.rows('SELECT * FROM chats'), []); self.assertNotIn(b'Two', Path(self.house.data.path).read_bytes())
    def test_removing_a_person_removes_their_chats_and_stops_the_answer(self):
        alex = self.member(self.sam); self.brain.plan = ['Slow', 20]; mine = self.say(alex)[1]['id']; self.wait(alex, mine, lambda last: last['text']); who = alex.ask('/api/me')[1]['person']['id']
        self.assertEqual(self.sam.ask('/api/person/remove', {'id': who})[0], 200); self.assertTrue(self.brain.hung_up.wait(3)); self.assertEqual(self.rows('SELECT * FROM messages') + self.rows('SELECT * FROM chats'), []); self.assertEqual(self.see(alex, mine)[0], 401); self.assertEqual(self.ai.jobs, {})
    def test_deleting_a_chat_stops_its_answer(self):
        self.brain.plan = ['Slow', 20]; mine = self.say(self.sam)[1]['id']; self.wait(self.sam, mine, lambda last: last['text']); self.sam.ask('/api/chat/remove', {'chat': mine}); self.assertTrue(self.brain.hung_up.wait(3)); self.assertEqual(self.rows('SELECT * FROM messages'), [])
        self.brain.hung_up.clear(); mine = self.say(self.sam)[1]['id']; self.wait(self.sam, mine, lambda last: last['text']); self.sam.ask('/api/chat/clear', {}); self.assertEqual(self.ai.jobs, {}); self.assertTrue(self.brain.hung_up.wait(3))
    def test_signing_out_keeps_the_answer(self):
        self.brain.plan = ['Slow', .6, ' end']; mine = self.say(self.sam)[1]['id']; self.sam.ask('/api/signout', {}); self.assertEqual(self.see(self.sam, mine)[0], 401); time.sleep(1); self.sign_in('Sam', SAM, self.sam); self.assertEqual(self.see(self.sam, mine)[1]['messages'][-1]['text'], 'Slow end')
    def test_a_backup_has_no_chats(self):
        self.brain.plan = ['Private answer']; self.talk(text='Private question'); target = self.dir / 'copy.db'
        with contextlib.redirect_stdout(io.StringIO()) as out: leaf.backup(self.house.data, target)
        self.assertIn('Chats with the AI aren’t in it', out.getvalue()); self.assertNotIn(b'Private', target.read_bytes()); self.assertEqual(len(self.rows('SELECT * FROM messages')), 2)
    def test_other_websites_and_big_bodies(self):
        self.assertEqual(self.sam.ask('/api/chat/ask', {'op': 'a' * 20, 'chat': None, 'text': 'x'}, headers={'Origin': 'https://evil.example'})[0], 403); self.assertEqual(self.sam.ask('/api/chats', headers={'Sec-Fetch-Site': 'cross-site'})[0], 403); self.assertEqual(self.sam.ask('/api/chat/ask', raw=b'x' * 70000)[0], 413); self.assertEqual(Phone(self.house).ask('/api/chat/ask', raw=b'{' * 60000)[0], 401)
        for body in ({}, {'op': 'a' * 20, 'chat': None}, {'op': 'short', 'chat': None, 'text': 'x'}, {'op': 'a' * 20, 'chat': 5, 'text': 'x'}, {'op': 'a' * 20, 'chat': None, 'text': ' '}, {'op': 'a' * 20, 'chat': None, 'text': 'x' * 8001}, {'op': 'a' * 20, 'chat': None, 'text': ['x']}, {'op': 'a' * 20, 'chat': None, 'text': 'x', 'model': 'y'}): self.assertEqual(self.sam.ask('/api/chat/ask', body)[0], 400, body)
        for query in ('', '?id=a', '?id=a&since=0&size=-1', '?id=a&since=x&size=0', '?id=a&id=b&since=0&size=0', "?id='&since=0&size=0"): self.assertEqual(self.sam.ask('/api/chat' + query)[0], 400, query)

class Limits(Chats):
    def test_one_answer_each_and_a_few_for_the_house(self):
        people = [self.sam] + [self.member(self.sam, 'Guest %d' % n) for n in range(chat.MAX_ANSWERS)]; self.brain.plan = ['Slow', 20]; ids = [self.say(who)[1].get('id') for who in people[:-1]]; got = self.say(self.sam); self.assertEqual((got[0], got[1]['code']), (409, 'writing')); got = self.say(people[-1]); self.assertEqual((got[0], got[1]['code']), (429, 'busy')); self.assertEqual(people[-1].ask('/api/chats')[1]['chats'], [])
        self.sam.ask('/api/chat/stop', {'chat': ids[0]}); self.assertEqual(self.say(people[-1])[0], 200)
    def test_many_at_the_same_moment(self):
        self.brain.plan = ['Slow', 20]; got = []; crowd = [threading.Thread(target=lambda: got.append(self.say(self.sam)[0])) for _ in range(8)]; [t.start() for t in crowd]; [t.join() for t in crowd]; self.assertEqual(sorted(got), [200] + [409] * 7); self.assertEqual(len(self.brain.wants), 1)
    def test_stop_ends_the_request(self):
        for plan in (['Some text', 20], [20], [said(reasoning='x'), 20]):
            self.brain.hung_up.clear(); self.brain.plan = plan; mine = self.say(self.sam)[1]['id']; time.sleep(.3); status, got = self.sam.ask('/api/chat/stop', {'chat': mine}); self.assertEqual((status, got['messages'][-1]['state'], got['messages'][-1]['text']), (200, 'stopped', plan[0] if isinstance(plan[0], str) else '')); self.assertTrue(self.brain.hung_up.wait(3)); self.assertEqual(self.sam.ask('/api/chat/stop', {'chat': mine})[0], 200)
    def test_stop_while_it_still_connects(self):
        real, go = services.reach, threading.Event()
        def late(*a): go.wait(5); return real(*a)
        with mock.patch.object(services, 'reach', late): mine = self.say(self.sam)[1]['id']; self.ai.jobs[max(self.ai.jobs)].stop('stopped'); go.set(); self.assertEqual(self.wait(self.sam, mine)['state'], 'stopped')
        self.assertEqual(self.brain.wants, [])
    def test_how_much_is_kept(self):
        with mock.patch.object(chat, 'MAX_CHATS', 2): self.talk(); which = self.talk()[0]; got = self.say(self.sam); self.assertEqual((got[0], got[1]['code']), (409, 'full')); self.assertEqual(self.say(self.sam, chat=which)[0], 200); self.wait(self.sam, which)
        with mock.patch.object(chat, 'MAX_MESSAGES', 4): self.assertEqual(self.say(self.sam, chat=which)[0], 409)
        with mock.patch.object(chat, 'STORED_MOST', 10): self.assertEqual(self.say(self.sam)[1]['code'], 'full')
    def test_a_restart_cuts_it_off(self):
        self.brain.plan = ['Half', 20]; mine = self.say(self.sam)[1]['id']; self.wait(self.sam, mine, lambda last: last['text']); self.again(); got = self.see(self.sam, mine)[1]['messages'][-1]; self.assertEqual((got['state'], got['text']), ('cut', 'Half')); self.assertTrue(self.brain.hung_up.wait(3))
    def test_a_crash_leaves_nothing_running(self):
        self.brain.plan = ['Half', 20]; mine = self.say(self.sam)[1]['id']; self.wait(self.sam, mine, lambda last: last['text'])
        with mock.patch.object(chat.Chat, 'keep', lambda *a, **k: None): self.again()
        self.assertEqual(self.see(self.sam, mine)[1]['messages'][-1]['state'], 'cut'); self.brain.plan = ['Fine']; self.assertEqual(self.talk()[1]['state'], 'done')
    def test_an_end_that_could_not_be_saved(self):
        with mock.patch.object(chat.Chat, 'keep', side_effect=sqlite3.OperationalError('hidden')): mine = self.say(self.sam)[1]['id']; time.sleep(.4)
        self.assertNotIn('hidden', str(self.log)); self.assertEqual(self.rows("SELECT count(*) FROM messages WHERE state='going'"), [(1,)]); self.assertEqual(self.say(self.sam, chat=mine)[0], 200); self.wait(self.sam, mine); self.assertEqual([m['state'] for m in self.see(self.sam, mine)[1]['messages']], ['', 'cut', '', 'done'])
    def test_not_set_up(self):
        self.assertIs(self.sam.ask('/api/me')[1]['chat'], True); del self.house.programs['chat']; self.assertIs(self.sam.ask('/api/me')[1]['chat'], False)
        for path, body in (('/api/chats', None), ('/api/chat?id=a&since=0&size=0', None), ('/api/chat/ask', {'op': 'a' * 20, 'chat': None, 'text': 'x'}), ('/api/chat/clear', {})): self.assertEqual(self.sam.ask(path, body)[1]['code'], 'unset')

class Address(unittest.TestCase):
    def test_what_counts_as_home(self):
        for one in ('127.0.0.1', '10.1.2.3', '172.16.0.1', '172.31.255.255', '192.168.1.5', '100.64.0.1', '100.127.255.255', '::1', 'fd00::1', 'fe80::1%eth0', '::ffff:192.168.1.5'): self.assertTrue(services.home(one), one)
        for one in ('8.8.8.8', '172.32.0.1', '100.128.0.1', '100.63.0.1', '169.254.169.254', '0.0.0.0', '224.0.0.1', '2606:4700::1', '::', '::ffff:8.8.8.8', '64:ff9b::7f00:1', '2002:7f00:1::'): self.assertFalse(services.home(one), one)
    def test_a_name_that_points_outside(self):
        one = chat.Chat('your AI', None, {'address': 'http://ai.example:80', 'model': 'x'}); asked = []
        def names(host, port, **more): asked.append(host); return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('192.0.2.1' if len(asked) > 1 else '8.8.8.8', port))]
        with mock.patch.object(services.socket, 'getaddrinfo', names), mock.patch.object(services.socket.socket, 'connect', side_effect=AssertionError):
            with self.assertRaises(services.Failed) as got: one.line(1)
        self.assertEqual((got.exception.why, len(asked)), ('not-home', 1))
    def test_only_the_checked_address_is_used(self):
        brain = Brain(); self.addCleanup(brain.stop); asked = []; real = socket.getaddrinfo
        def names(host, port, **more): asked.append(host); return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (where, port)) for where in ('8.8.8.8', '127.0.0.1')] if len(asked) == 1 else real('192.0.2.1', port, **more)
        one = chat.Chat('your AI', None, {'address': 'http://ai.example:%d' % brain.where[2], 'model': 'x'})
        with mock.patch.object(services.socket, 'getaddrinfo', names): self.assertEqual(one.models(time.monotonic() + 3), brain.models)
        self.assertEqual(asked, ['ai.example'])

class Settings(unittest.TestCase):
    def setUp(self): self.dir = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.dir); self.brain = Brain(); self.addCleanup(self.brain.stop); self.path = self.dir / 'services.ini'
    def read(self, *lines): self.path.write_text('[chat]\n' + '\n'.join(lines), encoding='utf-8'); self.path.chmod(0o600); return services.read_settings(self.path, ROOT)['chat']
    def test_reading_the_file(self):
        one = self.read('address = http://127.0.0.1:11434/v1', 'model = Some-Model:8B', 'instructions = Be short.', '  Be kind.'); self.assertEqual((one.where, one.model, one.tell, one.context, one.answer), (('http', '127.0.0.1', 11434), 'Some-Model:8B', 'Be short.\nBe kind.', 4096, 0)); self.assertIn('can’t see or change', self.read('address = http://localhost:8080', 'model = x').tell); self.assertEqual(self.read('address = http://localhost:8080', 'model = x', 'instructions = none').tell, '')
    def test_mistakes(self):
        good = ['address = http://127.0.0.1:1', 'model = x']
        for lines, words in ((good[:1], 'needs model'), (good[1:], 'needs an address'), (['address = http://user:hunter2@127.0.0.1:1', 'model = x'], 'needs an address'), (['address = http://127.0.0.1:1/other', 'model = x'], 'needs an address'), (good + ['context = many'], 'number of tokens'), (good + ['answer = 4000'], 'too little room'), (good + ['key = hunter2 x'], 'can’t be used'), (good + ['instructions = ' + 'x' * 2001], 'too long'), (good + ['fingerprint = ab'], 'fingerprint'), (good + ['fingerprint = ' + '0' * 64], 'https'), (['address = http://127.0.0.1:1', 'model = a\u200bb'], 'needs model'), (good + ['temperature = 1'], 'doesn’t know')):
            with self.assertRaises(services.Trouble) as got: self.read(*lines)
            self.assertIn(words, str(got.exception)); self.assertNotIn('hunter2', str(got.exception))
    def check(self, *lines): out = []; one = self.read(*lines); return services.check({'chat': one}, out.append), '\n'.join(out)
    def test_the_check_command(self):
        where = 'address = http://127.0.0.1:%d' % self.brain.where[2]; self.brain.key = 'lab-key'
        self.assertEqual(self.check(where, 'model = pretend-model', 'key = lab-key'), (True, '[chat] Works. The program lists the model “pretend-model”. No question was asked.')); fine, words = self.check(where, 'model = gone', 'key = lab-key'); self.assertFalse(fine); self.assertIn('pretend-model:latest, other-model', words)
        fine, words = self.check(where, 'model = x', 'key = wrong-key'); self.assertFalse(fine); self.assertIn('didn’t accept the key', words); self.assertNotIn('wrong-key', words); self.assertNotIn('hidden', words); self.assertIn('leave your home', self.check(where, 'model = big:120b-cloud', 'key = lab-key')[1]); self.assertEqual({path for _, path in self.brain.asked}, {'/v1/models'}); self.assertIn('isn’t at home', self.check('address = http://8.8.8.8:80', 'model = x')[1])
    @unittest.skipUnless(shutil.which('openssl'), 'needs openssl')
    def test_a_certificate(self):
        key, cert = self.dir / 'k', self.dir / 'c'; subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', str(key), '-out', str(cert), '-days', '2', '-subj', '/CN=ai'], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); context.load_cert_chain(str(cert), str(key)); self.brain.server.socket = context.wrap_socket(self.brain.server.socket, server_side=True); self.brain.server.handle_error = lambda *a: None; where = 'address = https://127.0.0.1:%d' % self.brain.where[2]
        fine, words = self.check(where, 'model = other-model', 'key = lab-key'); self.assertFalse(fine); pin = words.rpartition(' = ')[2]; self.assertEqual(len(pin), 64); self.assertEqual(self.brain.asked, []); self.assertTrue(self.check(where, 'model = other-model', 'fingerprint = ' + pin)[0]); asked = len(self.brain.asked); fine, words = self.check(where, 'model = other-model', 'key = lab-key', 'fingerprint = ' + '0' * 64); self.assertFalse(fine); self.assertIn('can’t be trusted', words); self.assertEqual(len(self.brain.asked), asked)

class OlderData(unittest.TestCase):
    """A data file made by the public version before the chat: tests/media/before-chat.db.sql, with invented people."""
    def test_it_keeps_everything(self):
        folder = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, folder); path = folder / 'home.db'
        with contextlib.closing(sqlite3.connect(str(path))) as c: c.executescript((ROOT / 'tests/media/before-chat.db.sql').read_text(encoding='utf-8')); before = {t: c.execute('SELECT * FROM ' + t).fetchall() for t in ('people', 'sessions', 'items', 'reminders', 'controls')}; self.assertFalse(c.execute("SELECT 1 FROM sqlite_master WHERE name='chats'").fetchall())
        path.chmod(0o600)
        with contextlib.redirect_stdout(io.StringIO()): leaf.backup(leaf.Data(path, create=False), folder / 'copy.db')   # a backup before the first start
        house = leaf.House(leaf.Data(path), 0)
        try:
            with house.data.read() as c: self.assertEqual({t: [tuple(r) for r in c.execute('SELECT * FROM ' + t)] for t in before}, before); self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], 1); self.assertEqual(c.execute('SELECT count(*) FROM chats').fetchone()[0], 0)
        finally: house.server_close()
        self.assertTrue(before['people'] and before['items'] and before['reminders'])

if __name__ == '__main__': unittest.main()
