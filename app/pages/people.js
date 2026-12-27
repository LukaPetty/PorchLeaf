/* Who lives here, the devices you are signed in on, invites and your password. */
import {h, icon, toast} from '../controls.js';
import {head, sheet, count, when, field, secretField, newSecretField, sure, refusal, refuse, working} from '../parts.js';

export default function (main, {household, person}) {
  const top = head('People'), people = h('div', {class: 'results'}), devices = h('div', {class: 'results'}), invites = h('div', {class: 'results'});
  let alive = true;
  const run = async (work, words) => { try { const got = await work(); if (words) toast(words); await load(); return got; } catch (error) { toast(error.message); return null; } };
  const row = (title, small, ...end) => h('div', {class: 'result person'}, h('span', {}, h('strong', {}, title), h('small', {}, small)), ...end);

  function about(p) {
    const box = sheet(p.name, h('p', {class: 'lead'}, 'Removing ' + p.name + ' ends the sign-in on all their devices right away. The shared lists and reminders stay.' + (person.chat ? ' Removing also deletes their chats with the AI.' : '')),
      h('div', {class: 'row start'}, sure('Sign out their devices', 'Sign out everywhere?', '', async () => { box.close(); await run(() => household.signOutPerson(p.id), p.name + ' is signed out everywhere'); }),
        sure('Remove ' + p.name, 'Remove for good?', 'danger', async () => { box.close(); await run(() => household.removePerson(p.id), p.name + ' was removed'); })));
  }
  async function invite() {
    const link = await run(() => household.invite()); if (!link) return;
    const line = h('input', {class: 'line', type: 'text', readonly: true, 'aria-label': 'Invite link', value: link}), words = h('p', {class: 'fine', role: 'status'});
    line.addEventListener('focus', () => line.select());
    sheet('Your invite', h('p', {class: 'lead'}, 'It works once, for 24 hours. Send it only to the person it’s for, because whoever opens it first can join. You won’t see this link again.'), line,
      h('div', {class: 'row start'}, h('button', {class: 'b c', onclick: async () => { try { await navigator.clipboard.writeText(link); words.textContent = 'Copied'; } catch { line.focus(); words.textContent = 'Select the link and copy it.'; } }}, 'Copy link'),
        navigator.share ? h('button', {class: 'b', onclick: () => navigator.share({url: link}).catch(() => {})}, 'Share') : null), words);
  }
  const owner = person.owner ? [h('button', {class: 'b plain', onclick: invite}, icon('plus'), 'Invite someone'), invites] : [];

  const old = secretField('Current password', 'current-password'), next = newSecretField('New password'), says = refusal();
  const save = h('button', {class: 'b', type: 'submit'}, 'Change password'); save.type = 'submit';
  const form = h('form', {class: 'card names'}, old.el, next.el, h('p', {class: 'fine'}, 'Your other devices are signed out.'), says, save);
  form.addEventListener('submit', async e => {
    e.preventDefault(); if (save.disabled) return; const missing = [old, next].find(f => !f.input.value); if (missing) { refuse(missing, 'Fill this in first.'); return; }
    if (next.short()) { refuse(next, 'This password is too short. Use at least 12 characters.'); return; }
    await working(save, says, {wrong: old, password: next}, async () => { await household.changePassword(old.input.value, next.input.value); old.input.value = ''; next.clear(); toast('Password changed'); await load(); });
  });

  const over = words => h('h2', {class: 'over'}, words);
  main.append(top.el, people, ...owner, over('Your devices'), devices, over('Your password'), form, h('p', {class: 'lead'}, person.owner ? 'Everyone here sees and changes the same lists and reminders. Only you can invite and remove people.' : 'Everyone here sees and changes the same lists and reminders. The owner invites and removes people.'));
  top.say('Looking…');
  async function load() {
    let now; try { now = await household.people(); } catch (error) { if (alive) top.say(error.message); return; }
    if (!alive) return;
    top.say(count(now.people.length, 'person', 'people') + ' here');
    people.replaceChildren(...now.people.map(p => row(p.name, [p.id === now.you ? 'You' : '', p.owner ? 'Owner' : ''].filter(Boolean).join(', ') || 'Member', now.owner && p.id !== now.you ? h('button', {class: 'b', 'aria-label': 'Change ' + p.name, onclick: () => about(p)}, 'Change') : null)));
    devices.replaceChildren(...now.devices.map(d => row(d.name, d.here ? 'This device' : 'Last used ' + when(d.seen).replace(/^T/, 't'), d.here ? null : sure('Sign out', 'Sure?', '', () => run(() => household.signOutDevice(d.id), d.name + ' is signed out')))));
    invites.replaceChildren(...(now.invites || []).map(i => row('Open invite', 'Works until ' + when(i.expires).replace(/^T/, 't'), sure('Cancel', 'Sure?', '', () => run(() => household.cancelInvite(i.id), 'Invite canceled')))));
  }
  load();
  return () => { alive = false; };
}
